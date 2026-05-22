# homelab-observability

Reusable observability primitives for the homelab Kubernetes cluster.

One repo, three artifacts, one set of semantic conventions:

- **`python/`** — `homelab_observability` Python package. `pip install` from this repo.
- **`go/`** — `github.com/naren-m/homelab-observability/go` Go module.
- **`kustomize/component/`** — A Kustomize `kind: Component` that wires any Deployment with consistent env vars, scrape annotations, and dashboard ConfigMaps.

All three artifacts release lockstep under a single `vX.Y.Z` tag. See [the design spec](https://github.com/naren-m/homelab/blob/main/docs/superpowers/specs/2026-05-21-homelab-observability-monorepo-design.md) for the why.

## Five-line opt-in for a new app

```python
# Python
from homelab_observability import setup, metrics, log
obs = setup(service_name="myapp", flask_app=app)
metrics.counter("myapp.requests_total", tags={"endpoint": "/foo"})
log.info("served request", endpoint="/foo")
```

```yaml
# kustomization.yaml
components:
  - https://github.com/naren-m/homelab-observability//kustomize/component?ref=v0.1.0
commonLabels:
  homelab.observability/service: myapp
  homelab.observability/metrics-port: "5000"
```

That's it. OTLP endpoint, Loki endpoint, sampler ratio, dashboard ConfigMap — all derived from the component + your labels.

## Semantic conventions

All metric names, log fields, and resource attributes are listed in [`conventions/`](./conventions/). CI fails any PR that adds a name not in the conventions doc, or removes one that's still referenced.

## Repo layout

```
conventions/                Single source of truth (markdown)
python/                     pip-installable Python lib
go/                         go-get-able Go module
kustomize/component/        Kustomize component for K8s wiring
dashboards/                 Parameterized Grafana templates (${APP} substitution)
examples/                   Sample app wiring (ramayanam, panchangam)
scripts/render-dashboard.sh Render a per-app dashboard ConfigMap
.github/workflows/          CI: lint conventions, test libs, validate kustomize
```
