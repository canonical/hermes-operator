# Workload contract

Contract version: **2**.

The charm accepts a gateway image through the `hermes-image` OCI resource. It runs one `hermes` container. The image provides:

- An executable `/opt/hermes-operator/gateway`.
- A `chown` executable for preparing the volume.
- A non-root user and group with numeric ID 1000.
- A writable `/run/hermes-operator` directory and a `/var/lib/hermes` mount point.

The charm writes `/run/hermes-operator/config.json`, owned by UID/GID 1000
with mode 0600. Its JSON envelope has three fields:

```json
{
  "version": 2,
  "configuration": {"image-specific-setting": "example"},
  "options": {
    "ai-provider": "openai",
    "ai-model": "example-model",
    "ai-base-url": "https://api.example/v1",
    "max-turns": 90,
    "log-level": "info",
    "compression-enabled": true
  }
}
```

`configuration` holds the optional image-specific secret's unchanged string
fields. `options` contains every ordinary setting declared in `charmcraft.yaml`,
including empty strings and defaults, plus resolved `ai-api-key` and
`mattermost-token` values when their secret references are set. Secret references
themselves are not delivered. The example omits options for brevity. Native
booleans and integers retain their JSON types.

The workload must reject unknown envelope versions. It must validate and apply
each standard option, or reject unsupported nonempty values before startup.
Empty provider and model fields select the image's documented defaults. Empty
Mattermost fields retain image-specific settings where present. Nonempty
Mattermost options take precedence over the same image-specific fields.
The ordinary options' defaults take precedence for runtime limits, logging,
compression and terminal backend. Unset credential options are omitted, so
removing a secret reference restores the image-specific credential or default.
The workload must define how provider credentials and fallbacks are selected,
and must never forward a key to another provider implicitly.

The workload owns model routing and authentication policy. The operator does
not install channel adapters, select provider endpoints or bypass application
access controls. An image must document unsupported options. Credentials and
configuration never enter Pebble command arguments or environment entries.

Version 2 replaces the flat version 1 document. Upgrade the charm and workload
image together. A version 1 image must fail its configuration check rather
than ignore the envelope. A version 2 image may also accept the old flat
format to allow updating the image before refreshing the charm.

The gateway executable supports:

| Invocation | Behavior |
| --- | --- |
| No arguments | Validate configuration, then run Hermes in the foreground. Exit when Hermes exits. |
| `--check` | Validate configuration and required access. Return zero on success and nonzero on failure. Finish within 30 seconds. |
| `--ready` | Check the running gateway, required connections and recent heartbeat. Return zero only when ready. Finish within 30 seconds. |

Checks run as UID/GID 1000. Their diagnostics must omit credentials, user messages and upstream response bodies. The charm reports fixed status messages and does not copy check output into status.

The process starts in `/var/lib/hermes` with `HOME=/var/lib/hermes` and `HERMES_HOME=/var/lib/hermes/hermes`. Both foreground execution and checks must work with these paths. The image may set additional environment defaults. Store conversations, memories and generated runtime state under this volume. Application source should be read-only.

Secret changes restart the process after successful validation. Configuration must be reloadable, and startup must be idempotent. A workload that binds state to a tenant, server or bot must enforce that binding and reject incompatible reuse of the volume. The operator treats configuration as opaque and cannot enforce application identity.

Only the leader runs a gateway, and planned unit counts other than one block every unit. This prevents concurrent writers to a session store. Scaling requires separate applications with separate identities and volumes.

Readiness runs each minute. Juju status also checks the foreground service and the workload's readiness command during reconciliation. Workload validation and connection checks are part of the image contract, not implemented by the charm.

## Optional observability extension

The operator supplies `HERMES_METRICS_PORT=9464`, `OTEL_SERVICE_NAME` and
`OTEL_RESOURCE_ATTRIBUTES` with Juju topology. A telemetry-capable image serves
Prometheus text at `/metrics` on that port. It exports `hermes_gateway_ready`
(0 or 1), `hermes_gateway_started_seconds`, `hermes_gateway_checks_total`
with a `result` label, and the histogram `hermes_gateway_check_duration_seconds`.
Readiness must include the running gateway and its required connections.

When related to a tracing provider, the operator supplies
`OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, including `/v1/traces`. The image sends
OTLP HTTP operational spans for lifecycle and readiness, without prompts,
responses, credentials or user identifiers. Removing the relation removes this
setting and restarts the workload. Model tracing remains the image's separate
application concern. Relation settings contain no model provider credentials.

Pebble forwards the service's stdout and stderr through the logging relation.
The image must keep credentials and conversation content out of these streams.
Older contract 2 images can still run, but must implement this extension before
the metrics dashboard, health alerts and operational tracing will work.

The operator maps Juju's `JUJU_CHARM_HTTP_PROXY`, `JUJU_CHARM_HTTPS_PROXY`
and `JUJU_CHARM_NO_PROXY` into uppercase and lowercase standard proxy variables
for the foreground service and all access probes. Removing these model settings
removes the corresponding workload values. HTTP and HTTPS proxies also map to
`WS_PROXY` and `WSS_PROXY`, including their lowercase forms, for WebSocket
clients. `NO_PROXY` applies to these connections as well. Container image pulls use the
Kubernetes node's registry access configuration separately.
