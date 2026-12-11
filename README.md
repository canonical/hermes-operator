# Hermes Operator

A Kubernetes Juju charm for operating a supplied [Hermes Agent](https://github.com/NousResearch/hermes-agent) gateway image. It manages persistent state, configuration secrets, process startup, readiness and restarts.

The workload image implements the [gateway contract](docs/workload-contract.md). Application-specific tools, prompts, model routing and chat authorization belong in that image. The upstream Hermes image needs a contract adapter before it can be used with this charm.

## Deployment

Use a Kubernetes Juju model with persistent storage and Juju 3.4 or newer. Pack the charm for the cluster's architecture:

```sh
charmcraft pack --platform amd64
juju deploy ./hermes_amd64.charm my-agent \
  --resource hermes-image=YOUR_REGISTRY/YOUR_GATEWAY_IMAGE:IMMUTABLE_TAG \
  --storage state=5G
```

For a private registry, supply a local OCI resource file instead of the image URL. Store it outside the checkout with mode 0600:

```yaml
registrypath: ghcr.io/YOUR_ORGANIZATION/YOUR_GATEWAY_IMAGE@sha256:IMAGE_DIGEST
username: YOUR_REGISTRY_USER
password: YOUR_READ_ONLY_REGISTRY_TOKEN
```

Pass its path as `--resource hermes-image=/private/image.secret.yaml`. For GHCR, use a classic personal access token with `read:packages` and access to the package, authorized for the organization’s SSO where required. Keep pull credentials separate from the gateway configuration secret. See [Juju OCI resources](https://canonical.com/juju/docs/juju-cli/latest/reference/resource-charm/) and [GHCR authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

To change the image or rotate its pull credentials, update the local resource file and run:

```sh
juju attach-resource my-agent hermes-image=/private/image.secret.yaml
```

Prepare a private YAML file outside the repository containing the configuration fields your workload image documents. Add it as a Juju secret, grant the secret to the application, and use the returned secret URI:

```sh
juju add-secret gateway --file /private/gateway.secret.yaml
juju grant-secret secret:SECRET_ID my-agent
juju config my-agent configuration=secret:SECRET_ID
```

Run one unit per gateway. Each application needs its own persistent storage and chat identity. The charm blocks when the secret is missing, validation fails or more than one unit is planned. It waits until the gateway reports ready.

## Operations

```sh
juju status my-agent
juju debug-log --include my-agent/0
juju ssh --container hermes my-agent/0 /charm/bin/pebble logs hermes
juju run my-agent/0 restart
```

Use `juju update-secret` to rotate configuration. The charm reads the new revision, validates it and restarts the gateway. Invalid configuration stops the service. State remains on the volume. Refreshing the charm or resource preserves that volume.

The CI workflow runs unit tests and packs an AMD64 charm. Download its `hermes-charm` artifact from the [Actions page](https://github.com/canonical/hermes-operator/actions). Live cluster deployment requires the workload image, credentials and persistent storage for the intended environment.

See [development](CONTRIBUTING.md) and [requirements](requirements/requirements.md). This project is licensed under Apache 2.0.
