# Hermes Operator

Read README.md and docs/workload-contract.md before changing the charm. This is a public, reusable lifecycle operator for supplied Hermes gateway images. Keep application-specific source, internal service details and real credentials out of the repository.

The charm must preserve the workload contract. Keep configuration out of the Pebble plan and command arguments, run the gateway as UID/GID 1000, and retain state across restarts. Validate lifecycle changes with the unit suite and Charmcraft pack. Do not claim a live deployment was tested when only the harness or pack ran.

Use plain American English in documentation, commits and reviews. Keep docs and requirements current. Never commit generated charm files, environments or credentials.
