# Workload contract

Contract version: **1**.

The charm accepts a gateway image through the `hermes-image` OCI resource. It runs one `hermes` container. The image provides:

- An executable `/opt/hermes-operator/gateway`.
- A `chown` executable for preparing the volume.
- A non-root user and group with numeric ID 1000.
- A writable `/run/hermes-operator` directory and a `/var/lib/hermes` mount point.

The charm writes the granted configuration secret as a JSON object at `/run/hermes-operator/config.json`, owned by UID/GID 1000 with mode 0600. It preserves secret field names and string values. The workload defines and validates those fields. They are never inserted into Pebble command arguments or environment entries by the charm.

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
