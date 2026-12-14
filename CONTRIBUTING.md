# Development

Install `uv`, then run:

```sh
uv sync --locked
uv run pytest --cov=src --cov-report=term-missing
```

Pack the charm with Charmcraft and LXD:

```sh
charmcraft pack --platform amd64
```

Changes to lifecycle behavior need unit tests. Changes to paths, command arguments, configuration delivery or storage update the workload contract and its version if incompatible. Test each workload image against the contract before deployment.

Keep credentials and application-specific source out of this public repository. Use synthetic values in tests. Report the checks performed and distinguish unit tests and package builds from live Juju deployment.

## Publishing

Run the unit suite and package each architecture before publishing. Build the
placeholder image from `placeholder/Dockerfile` for each architecture and
verify that its normal invocation, `--check` and `--ready` all exit with status
1 and explain how to supply an image. This image contains no gateway runtime.

Upload each charm with `charmcraft upload`. Upload its matching placeholder
with `charmcraft upload-resource hermes-k8s hermes-image --image IMAGE_ID`, then
release the charm revision to `latest/edge` with that resource revision:

```sh
charmcraft release hermes-k8s --revision CHARM_REVISION \
  --channel latest/edge --resource hermes-image:RESOURCE_REVISION
```

Release each architecture separately with its corresponding resource. Check
both entries with `charmcraft status hermes-k8s`.

Tests and packaging require no repository secrets. Automated publication would
require a `CHARMCRAFT_AUTH` repository secret containing exported Charmhub
credentials restricted to `hermes-k8s` and the intended release channel. The
existing workflow does not publish releases.
