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

The workflow publishes both architectures to `latest/edge` after unit tests,
packaging and native placeholder checks pass. Pushes to `main` publish
automatically. To validate publication before merging, a maintainer adds
`publish-edge` to a same-repository pull request. This updates the shared edge
channel. Remove the label when validation is complete. Fork pull requests only
run checks. Publication skips superseded commits and rechecks the pull request's
head and label before releasing. An upload failure preserves existing releases.
Charmhub releases each architecture separately, so a failed release command can
leave the architectures on different commits. Check the workflow's reported
revisions and `charmcraft status hermes-k8s` before retrying.

Tests and packaging require no repository secrets. Publication uses the
`CHARMCRAFT_AUTH` repository secret, restricted to `hermes-k8s` and
`latest/edge`. Create it through an interactive Ubuntu One login:

```sh
umask 077
mkdir -p "$HOME/.config/hermes-operator"
env -u CHARMCRAFT_AUTH PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring \
  charmcraft login --export "$HOME/.config/hermes-operator/charmcraft-ci.auth" \
  --charm hermes-k8s --channel latest/edge \
  --permission package-manage-revisions --permission package-manage-releases \
  --permission package-view --ttl 7776000
gh secret set CHARMCRAFT_AUTH -R canonical/hermes-operator \
  < "$HOME/.config/hermes-operator/charmcraft-ci.auth"
```

The credential expires after 90 days. Repeat the export and secret update before
expiry. Store it outside the checkout and never include it in logs. The
workflow sets `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring` and reads
the exported credential from `CHARMCRAFT_AUTH`.
