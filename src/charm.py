#!/usr/bin/env python3
"""Operate a supplied Hermes gateway image on Kubernetes."""

from __future__ import annotations

import json

import ops

CONTAINER = "hermes"
CONFIG = "/run/hermes-operator/config.json"
COMMAND = "/opt/hermes-operator/gateway"


class HermesOperator(ops.CharmBase):
    def __init__(self, framework):
        super().__init__(framework)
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

    def _settings(self, refresh=False):
        secret_id = self.config.get("configuration")
        if not secret_id:
            raise ValueError("configuration secret is required")
        try:
            settings = self.model.get_secret(id=str(secret_id)).get_content(refresh=refresh)
        except (ops.SecretNotFoundError, ops.ModelError):
            raise ValueError("configuration secret cannot be read") from None
        if not settings or any(not isinstance(value, str) for value in settings.values()):
            raise ValueError("configuration secret must contain workload settings")
        return settings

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
                [*COMMAND.split(), "--check"], timeout=30, user_id=1000, group_id=1000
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
                [*COMMAND.split(), "--ready"], timeout=30, user_id=1000, group_id=1000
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
