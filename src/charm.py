#!/usr/bin/env python3
"""Operate a supplied Hermes gateway image on Kubernetes."""

from __future__ import annotations

import json
import os

import ops
from charms.prometheus_k8s.v0.prometheus_scrape import MetricsEndpointProvider
from charms.grafana_k8s.v0.grafana_dashboard import GrafanaDashboardProvider
from charms.loki_k8s.v1.loki_push_api import LogForwarder
from charms.tempo_coordinator_k8s.v0.tracing import TracingEndpointRequirer

CONTAINER = "hermes"
CONFIG = "/run/hermes-operator/config.json"
COMMAND = "/opt/hermes-operator/gateway"


class HermesOperator(ops.CharmBase):
    def __init__(self, framework):
        super().__init__(framework)
        self.metrics = MetricsEndpointProvider(self, jobs=[{
            "metrics_path": "/metrics", "static_configs": [{"targets": ["*:9464"]}],
        }], forward_alert_rules=True, refresh_event=[self.on[CONTAINER].pebble_ready, self.on.upgrade_charm])
        self.dashboards = GrafanaDashboardProvider(self)
        self.logs = LogForwarder(self)
        self._tracing_removed = False
        self.tracing = TracingEndpointRequirer(self, protocols=["otlp_http"])
        self.framework.observe(self.tracing.on.endpoint_changed, self._enable_tracing)
        self.framework.observe(self.tracing.on.endpoint_removed, self._disable_tracing)
        for event in (
            self.on[CONTAINER].pebble_ready,
            self.on.config_changed,
            self.on.secret_changed,
            self.on.secret_remove,
            self.on.leader_elected,
            self.on.upgrade_charm,
            self.on.update_status,
            self.on["hermes-peers"].relation_changed,
        ):
            self.framework.observe(event, self._reconcile)
        self.framework.observe(self.on.restart_action, self._restart)

    def _enable_tracing(self, event):
        self._tracing_removed = False
        self._reconcile(event)

    def _disable_tracing(self, event):
        self._tracing_removed = True
        self._reconcile(event)

    def _proxy_environment(self):
        environment = {}
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"):
            value = os.environ.get("JUJU_CHARM_" + name)
            if value:
                environment[name] = value
                environment[name.lower()] = value
        for protocol, source in (("WS_PROXY", "HTTP_PROXY"), ("WSS_PROXY", "HTTPS_PROXY")):
            if source in environment:
                environment[protocol] = environment[protocol.lower()] = environment[source]
        return environment

    def _telemetry_environment(self):
        environment = {
            "HERMES_METRICS_PORT": "9464",
            "OTEL_SERVICE_NAME": self.app.name,
            "OTEL_RESOURCE_ATTRIBUTES": ",".join((
                f"juju.application={self.app.name}", f"juju.unit={self.unit.name}",
                f"juju.model={self.model.name}", f"juju.model_uuid={self.model.uuid}",
            )),
        }
        if not self._tracing_removed and self.tracing.is_ready():
            endpoint = self.tracing.get_endpoint("otlp_http")
            if endpoint:
                environment["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = endpoint.rstrip("/") + "/v1/traces"
        return environment

    def _secret(self, option, refresh=False):
        secret_id = self.config.get(option)
        if not secret_id:
            return {}
        try:
            content = self.model.get_secret(id=str(secret_id)).get_content(refresh=refresh)
        except (ops.SecretNotFoundError, ops.ModelError):
            raise ValueError(f"{option} secret cannot be read") from None
        if not content or any(not isinstance(value, str) for value in content.values()):
            raise ValueError(f"{option} secret must contain string values")
        return content

    def _settings(self, refresh=False):
        workload = self._secret("configuration", refresh)
        options = {
            name: self.config[name]
            for name in (
                "ai-provider", "ai-model", "ai-base-url", "ai-fallback-models",
                "mattermost-url", "allowed-users", "max-turns", "log-level",
                "compression-enabled", "personality", "soul-md", "terminal-backend",
            )
        }
        if options["max-turns"] < 1:
            raise ValueError("max-turns must be positive")
        if options["log-level"] not in {"debug", "info", "warn", "warning", "error"}:
            raise ValueError("log-level must be debug, info, warn, warning or error")
        if options["terminal-backend"] not in {"local", "docker", "ssh"}:
            raise ValueError("terminal-backend must be local, docker or ssh")
        for name in ("ai-api-key", "mattermost-token"):
            content = self._secret(name, refresh)
            if content:
                value = content.get("value")
                if not value or any(char.isspace() for char in value):
                    raise ValueError(f"{name} secret requires a nonempty value without whitespace")
                options[name] = value
        return {"version": 2, "configuration": workload, "options": options}

    def _stop(self, container):
        if container.can_connect() and CONTAINER in container.get_plan().services:
            container.stop(CONTAINER)

    def _reconcile(self, event):
        container = self.unit.get_container(CONTAINER)
        if not container.can_connect():
            self.unit.status = ops.WaitingStatus("waiting for workload")
            return
        if self.app.planned_units() != 1 or not self.unit.is_leader():
            self._stop(container)
            self.unit.status = ops.BlockedStatus("run exactly one unit per gateway")
            return
        try:
            settings = self._settings(isinstance(event, ops.SecretChangedEvent))
        except ValueError as exc:
            self._stop(container)
            self.unit.status = ops.BlockedStatus(str(exc))
            return
        container.exec(
            ["chown", "1000:1000", "/var/lib/hermes"], user_id=0
        ).wait_output()
        rendered = json.dumps(settings, sort_keys=True)
        try:
            previous = container.pull(CONFIG).read()
        except (ops.pebble.PathError, ops.pebble.ProtocolError):
            previous = None
        container.push(
            CONFIG,
            rendered,
            make_dirs=True,
            permissions=0o600,
            user_id=1000,
            group_id=1000,
        )
        try:
            container.exec(
                [*COMMAND.split(), "--check"], timeout=30, user_id=1000, group_id=1000,
                environment=self._proxy_environment(),
            ).wait_output()
        except ops.pebble.ExecError:
            self._stop(container)
            self.unit.status = ops.BlockedStatus(
                "gateway configuration check failed, check workload settings"
            )
            return
        except (ops.pebble.APIError, ops.pebble.ConnectionError):
            self.unit.status = ops.WaitingStatus("waiting for gateway access check")
            return
        container.add_layer(
            CONTAINER,
            {
                "summary": "Hermes gateway",
                "services": {
                    CONTAINER: {
                        "override": "replace",
                        "command": COMMAND,
                        "startup": "enabled",
                        "user-id": 1000,
                        "group-id": 1000,
                        "environment": {
                            "HERMES_HOME": "/var/lib/hermes/hermes",
                            "HOME": "/var/lib/hermes",
                            **self._proxy_environment(),
                            **self._telemetry_environment(),
                        },
                        "working-dir": "/var/lib/hermes",
                    }
                },
                "checks": {
                    "gateway-ready": {
                        "override": "replace",
                        "level": "ready",
                        "period": "60s",
                        "timeout": "30s",
                        "threshold": 1,
                        "exec": {
                            "command": COMMAND + " --ready",
                            "environment": self._proxy_environment(),
                            "user-id": 1000,
                            "group-id": 1000,
                        },
                    }
                },
            },
            combine=True,
        )
        container.replan()
        if previous is not None and previous != rendered:
            container.restart(CONTAINER)
        if not container.get_service(CONTAINER).is_running():
            self.unit.status = ops.WaitingStatus("waiting for gateway process")
            return
        try:
            container.exec(
                [*COMMAND.split(), "--ready"], timeout=30, user_id=1000, group_id=1000,
                environment=self._proxy_environment(),
            ).wait_output()
        except ops.pebble.ExecError:
            self.unit.status = ops.WaitingStatus("waiting for gateway connections and heartbeat")
            return
        except (ops.pebble.APIError, ops.pebble.ConnectionError):
            self.unit.status = ops.WaitingStatus("waiting for gateway readiness check")
            return
        self.unit.status = ops.ActiveStatus()

    def _restart(self, event):
        self._reconcile(event)
        if not isinstance(self.unit.status, ops.ActiveStatus):
            event.fail(self.unit.status.message)
            return
        self.unit.get_container(CONTAINER).restart(CONTAINER)
        event.set_results({"result": "gateway restarted"})


if __name__ == "__main__":
    ops.main(HermesOperator)
