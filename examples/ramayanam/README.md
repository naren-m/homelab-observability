# Example: ramayanam consuming homelab-observability

This is a **reference example** of what `naren-m/homelab/base/applications/ramayanam/` will look like once Phase 1 of the migration plan completes. It is NOT used by the live cluster — the actual ramayanam deployment still consumes `api/observability/` inside its own repo.

## What changes for ramayanam

### Inside the ramayanam app repo

**Before** (`api/observability/` — 6 modules, ~1200 LOC):
```python
from api.observability import setup_telemetry
obs = setup_telemetry(app=app, config=ObservabilityConfig.from_environment())
```

**After** (delete `api/observability/` entirely):
```python
from homelab_observability import setup, metrics, log

obs = setup(service_name="ramayanam", flask_app=app)

# Custom metrics — names now validated against conventions/metrics.md:
metrics.counter("ramayanam_slokas_searched_total", tags={"kanda": "balakanda"})
metrics.histogram("ramayanam_embed_latency_seconds", value=0.042)
log.info("user requested sloka", sloka_id="1.1.1")
```

### Inside `homelab/base/applications/ramayanam/`

The current `deployment.yaml` has the `install-otlp-exporter` initContainer hack and a long list of `OTEL_*` env vars. After migration:

1. Drop the entire initContainer block.
2. Drop the `PYTHONPATH=/otelpkgs:/app` env var.
3. Keep just `env: []` (or whatever app-specific env vars remain — the component appends HOMELAB_* automatically).
4. In `kustomization.yaml`, reference the component (see `kustomization.yaml` in this directory).

### Image-side change

`requirements.txt` adds:
```
homelab-observability[flask]==0.1.0 @ git+https://github.com/naren-m/homelab-observability.git@v0.1.0#subdirectory=python
```

(Once we have a real Python package registry, this becomes plain `homelab-observability[flask]==0.1.0`.)
