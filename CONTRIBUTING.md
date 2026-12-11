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
