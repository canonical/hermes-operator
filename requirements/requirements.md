# Requirements: Hermes gateway operator

## Stories

- **US-1 (P1)**: An operator with a Hermes gateway image needs Juju to manage its lifecycle and persistent state. Motivates FR-001, FR-002 and FR-005.
- **US-2 (P1)**: An operator needs configuration secrets to rotate without losing conversations. Motivates FR-003 and FR-004.
- **US-3 (P1)**: An image maintainer needs a stable contract independent of application-specific tools and model routing. Motivates FR-006 and FR-007.

## Requirements

- **FR-001**: THE SYSTEM SHALL use the charm name `hermes-k8s`, deploy the supplied gateway OCI image on Kubernetes and retain state under `/var/lib/hermes` on persistent storage.
- **FR-002**: WHEN more than one unit is planned or the unit is not leader THE SYSTEM SHALL stop its gateway and report blocked status.
- **FR-003**: THE SYSTEM SHALL read configuration from a granted Juju secret and write it as JSON with mode 0600 for UID/GID 1000, without placing its contents in the Pebble plan.
- **FR-004**: WHEN configuration changes THE SYSTEM SHALL validate it before starting or restarting the gateway. IF validation fails THEN THE SYSTEM SHALL stop the gateway and report a safe diagnostic.
- **FR-005**: THE SYSTEM SHALL run the gateway as UID/GID 1000 and report ready only when its service runs and its readiness command succeeds.
- **FR-006**: THE SYSTEM SHALL document and test the executable, configuration and storage contract for supplied images.
- **FR-007**: THE SYSTEM SHALL keep application-specific configuration interpretation, tools, authentication and identity binding in the supplied image.

## Success criteria

- **SC-001**: Unit tests prove secret creation, rotation, invalid configuration, multiple units, missing leadership, failed readiness and restart behavior.
- **SC-002**: Charmcraft produces a Kubernetes charm with the documented resource, configuration and storage definitions.
- **SC-003**: Tests verify the configuration file's owner and permissions and prove secret values do not occur in the Pebble plan.
