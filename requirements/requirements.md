# Requirements: Hermes gateway operator

## Stories

- **US-1 (P1)**: An operator with a Hermes gateway image needs Juju to manage its lifecycle and persistent state. Motivates FR-001, FR-002 and FR-005.
- **US-2 (P1)**: An operator needs configuration secrets to rotate without losing conversations. Motivates FR-003 and FR-004.
- **US-3 (P1)**: An image maintainer needs a stable contract independent of application-specific tools and model routing. Motivates FR-006 and FR-007.

- **US-4 (P1)**: An operator needs familiar provider and gateway settings through Juju, so changing a model or runtime limit does not require rebuilding an image. Motivates FR-008 through FR-011.

- **US-5 (P1)**: An operator needs gateway health, logs and operational traces in COS without sending model conversations there. Motivates FR-013 and FR-014.

## Requirements

- **FR-001**: THE SYSTEM SHALL use the charm name `hermes-k8s`, deploy the supplied gateway OCI image on Kubernetes and retain state under `/var/lib/hermes` on persistent storage.
- **FR-002**: WHEN more than one unit is planned or the unit is not leader THE SYSTEM SHALL stop its gateway and report blocked status.
- **FR-003**: THE SYSTEM SHALL read configuration from a granted Juju secret and write it as JSON with mode 0600 for UID/GID 1000, without placing its contents in the Pebble plan.
- **FR-004**: WHEN configuration changes THE SYSTEM SHALL validate it before starting or restarting the gateway. IF validation fails THEN THE SYSTEM SHALL stop the gateway and report a safe diagnostic.
- **FR-005**: THE SYSTEM SHALL run the gateway as UID/GID 1000 and report ready only when its service runs and its readiness command succeeds.
- **FR-006**: THE SYSTEM SHALL document and test the executable, configuration and storage contract for supplied images.
- **FR-007**: THE SYSTEM SHALL keep application-specific configuration interpretation, tools, authentication and identity binding in the supplied image.

- **FR-008**: THE SYSTEM SHALL expose provider, model, base URL, fallback models, Mattermost address, allowed senders, turn limit, log level, compression, personality, prompt and terminal backend through named charm options.
- **FR-009**: THE SYSTEM SHALL accept API keys and Mattermost tokens through granted Juju secret references and SHALL reread them on rotation. IF a referenced secret is unavailable or malformed THEN THE SYSTEM SHALL stop the gateway without reporting its contents.
- **FR-010**: THE SYSTEM SHALL deliver standard options separately from image-specific configuration in a versioned JSON envelope. The workload SHALL validate the options it supports and refuse unsupported values before startup.
- **FR-011**: THE SYSTEM SHALL document configuration precedence, defaults, unsupported machine installation settings and image upgrade requirements.
- **FR-012**: WHEN main passes unit tests, native image checks and charm packaging for AMD64 and ARM64 THE SYSTEM SHALL publish both charms with matching placeholder resources to latest/edge. THE SYSTEM SHALL refuse automatic publication from pull requests and superseded main commits.

- **FR-013**: THE SYSTEM SHALL provide Prometheus scrape and Grafana dashboard relations and consume Loki logging and OTLP HTTP tracing relations. Relation changes SHALL update the workload without losing persistent state.
- **FR-014**: THE SYSTEM SHALL document metrics and operational trace emission required from a compatible image, ship health alerts and a dashboard, and keep model trace routing under the workload application’s control.

- **FR-015**: THE SYSTEM SHALL map Juju model proxy settings into the gateway service and access probes, including removal when the settings are cleared.

## Success criteria

- **SC-001**: Unit tests prove secret creation, rotation, invalid configuration, multiple units, missing leadership, failed readiness and restart behavior.
- **SC-002**: Charmcraft produces a Kubernetes charm with the documented resource, configuration and storage definitions.
- **SC-003**: Tests verify the configuration file's owner and permissions and prove secret values do not occur in the Pebble plan.

- **SC-004**: Unit tests verify direct options, independent credential rotation, invalid option refusal and absence of resolved credentials from Pebble plans and status.
- **SC-005**: Publication tests verify current commit checks, refusal of pull request publication, matching architecture resources and retention of existing releases when an upload fails.

- **SC-006**: Relation tests verify scrape targets, dashboard and alert delivery, Pebble log forwarding, tracing endpoint changes and removal, and absence of credentials from telemetry settings.

- **SC-007**: Tests verify the foreground service, configuration check, readiness check and scheduled probe receive and remove the same proxy settings.
