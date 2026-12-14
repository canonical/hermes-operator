# Configuration reference

The charm uses the common option names of the [machine Hermes charm](https://charmhub.io/hermes/configurations). Workload images define which providers and execution backends they support. Unsupported selections must fail validation before startup.

| Option | Default | Meaning |
| --- | --- | --- |
| `ai-provider` | Empty | Provider name, or the image default |
| `ai-model` | Empty | Primary model identifier, or the image default |
| `ai-base-url` | Empty | API endpoint, or the image default |
| `ai-api-key` | Unset | Granted secret URI with the API key in `value` |
| `ai-fallback-models` | Empty | Ordered comma-separated `provider/model` identifiers |
| `mattermost-url` | Empty | Server address, overriding image-specific configuration when set |
| `mattermost-token` | Unset | Granted secret URI with the bot token in `value` |
| `allowed-users` | Empty | Comma-separated Mattermost user IDs, overriding image configuration when set |
| `max-turns` | `90` | Positive iteration limit for answering one request |
| `log-level` | `info` | `debug`, `info`, `warn`, `warning` or `error` |
| `compression-enabled` | `true` | Summarize older context to stay within the context window |
| `personality` | Empty | Image-supported personality preset |
| `soul-md` | Empty | Custom prompt, or the image's supplied prompt |
| `terminal-backend` | `local` | `local`, `docker` or `ssh`, subject to image support |
| `configuration` | Unset | Granted secret with image-specific fields |

Ordinary options use their declared defaults even when the image-specific secret contains similarly named settings. Nonempty Mattermost options override matching fields in that secret. Removing a Mattermost override restores the image-specific value. Images must document their provider defaults and must not send a primary provider's key to a different fallback provider implicitly.

Secrets are read independently. An unreadable or malformed reference blocks the gateway and stops its service. The secret values are written only to a mode-0600 workload file and are absent from the Pebble plan and process arguments. `soul-md` is ordinary configuration, so keep credentials out of prompts.

## Differences from machine charm

Provider keys and bot tokens use secret references here. The machine charm accepts raw string values. `ai-model` holds one primary model, while `ai-fallback-models` declares its ordered fallback chain. The image must support and authorize every entry.

Installation method, packages, Node.js version, Hermes version and automatic updates belong to the OCI image. Select the image with `hermes-image` and update it using `juju attach-resource`. Manual unmanaged configuration is not offered because the operator reconciles its settings.

Dashboard ports and authentication, inbound gateway ports, other chat channels and open or pairing-based access policies are not exposed by this operator. They require corresponding workload and deployment support. The workload image documents its supported channels and access policy. Additional channels are not enabled merely by supplying their credentials.

Storage is selected through `state`, with a minimum size of 5G. Registry credentials belong in the OCI resource file. Neither is gateway configuration. See the [deployment instructions](../README.md#deployment).
