# homelab-observability (Python)

Python package of the [homelab-observability](https://github.com/naren-m/homelab-observability)
project — reusable observability primitives (metrics, tracing, logging) for services
running in the homelab Kubernetes cluster.

See the [repository README](https://github.com/naren-m/homelab-observability#readme)
for the full description, the semantic conventions shared across languages, and the
Grafana/Prometheus wiring.

## Install

```
pip install "homelab-observability[flask] @ git+https://github.com/naren-m/homelab-observability.git@v0.2.1#subdirectory=python"
```

## Why this file exists

`pyproject.toml` used to set `readme = "../README.md"`. A path outside the project
directory is rejected by PEP 517 build backends, so building a wheel or installing
from git failed with:

```
ValueError: Readme path must be within the project directory: ../README.md
```

Sdists and wheels only carry files from within the package directory, so the README
has to live here.
