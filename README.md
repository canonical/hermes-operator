# Hermes Operator

The `hermes-k8s` Kubernetes Juju charm for operating a supplied [Hermes Agent](https://github.com/NousResearch/hermes-agent) gateway image. It manages persistent state, configuration secrets, process startup, readiness and restarts.

The workload image implements the [gateway contract](docs/workload-contract.md). Application-specific tools, prompts, model routing and chat authorization belong in that image. The upstream Hermes image needs a contract adapter before it can be used with this charm.

## Charmhub release

The charm is published on `latest/edge` for AMD64 and ARM64. Charmhub requires
an image resource on each release. The default is a public placeholder that
fails validation and directs the operator to supply a compatible gateway image.
Select your workload image at deployment with `--resource hermes-image=...`.
Private workload images and registry credentials remain deployment inputs.

## Deployment

Use a Kubernetes Juju model with persistent storage and Juju 3.4 or newer:

```sh
juju deploy hermes-k8s my-agent --channel latest/edge \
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

Run one unit per gateway. Each application needs its own persistent storage and chat identity. The charm blocks when a referenced secret is unavailable, validation fails or more than one unit is planned. It waits until the gateway reports ready.

## Configuration

Configure the provider and model through ordinary Juju options:

```sh
juju config my-agent ai-provider=openai ai-model=YOUR_MODEL \
  ai-base-url=https://api.openai.com/v1 \
  max-turns=90 log-level=info compression-enabled=true
```

`ai-api-key` and `mattermost-token` take **Juju secret URIs**, not raw tokens.
Prepare a private file with a `value` field, then grant the resulting secret:

```sh
juju add-secret provider-key --file /private/provider-key.yaml
juju grant-secret secret:PROVIDER_SECRET_ID my-agent
juju config my-agent ai-api-key=secret:PROVIDER_SECRET_ID
```

Use the same sequence with a separate bot secret for `mattermost-token`.
`juju update-secret` rotates either credential and restarts the gateway after
validation. Image-specific settings remain in the optional `configuration`
secret. See the [configuration reference](docs/configuration.md) for all
options, defaults, precedence and differences from the machine charm.

The image must implement [workload contract version 2](docs/workload-contract.md).
The operator delivers settings and the image validates and applies them.
Supported providers and terminal backends depend on that image. Set the image
resource when upgrading from a version 1 operator, or upgrade the image first
if it supports both versions.

Image upgrades use `juju attach-resource`. The charm does not install packages
or update Hermes inside a running container. The container and Pebble service
are named `hermes`. The OCI resource is `hermes-image`.

The gateway and its access probes inherit Juju model proxy settings. Configure
`juju-http-proxy`, `juju-https-proxy` and `juju-no-proxy` as needed for service
access. HTTP and HTTPS proxy settings also supply `WS_PROXY` and `WSS_PROXY`
for WebSocket connections. Kubernetes image pulls use the nodes' registry
access configuration.

## Observability

Connect to COS applications in the model, or their consumed offers:

```sh
juju integrate my-agent:metrics-endpoint prometheus:metrics-endpoint
juju integrate my-agent:grafana-dashboard grafana:grafana-dashboard
juju integrate my-agent:logging loki:logging
juju integrate my-agent:tracing tempo:tracing
```

COS Lite needs a Tempo deployment for tracing. Metrics include gateway readiness,
uptime and readiness check latency. The charm supplies a Grafana dashboard and
alerts for an unavailable gateway or metrics endpoint. Pebble forwards workload
stdout and stderr to Loki. Operational spans go to Tempo over OTLP HTTP.
Model traces remain configured by the supplied application's model routing.
Use an image implementing the [observability extension](docs/workload-contract.md#optional-observability-extension).
These integrations are optional and preserve the gateway's persistent state.

## Operations

```sh
juju status my-agent
juju debug-log --include my-agent/0
juju ssh --container hermes my-agent/0 /charm/bin/pebble logs hermes
juju run my-agent/0 restart
```

Use `juju update-secret` to rotate configuration. The charm reads the new revision, validates it and restarts the gateway. Invalid configuration stops the service. State remains on the volume. Refreshing the charm or resource preserves that volume.

The CI workflow runs unit tests, packs AMD64 and ARM64 charms and tests the
matching placeholder images on native runners. Download its
`hermes-k8s-charm-amd64` or `hermes-k8s-charm-arm64` artifact from the
[Actions page](https://github.com/canonical/hermes-operator/actions). Successful
builds on `main` publish to `latest/edge`. Pull requests validate both architectures.
See [publishing](CONTRIBUTING.md#publishing) for the credential and release rules.
Live cluster deployment requires the workload image, credentials and persistent
storage for the intended environment.

See [development](CONTRIBUTING.md) and [requirements](requirements/requirements.md). This project is licensed under Apache 2.0.
