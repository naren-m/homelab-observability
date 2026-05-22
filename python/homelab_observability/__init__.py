"""homelab_observability — reusable observability primitives for homelab apps.

Public API:
    setup(service_name, ...) -> Telemetry handle
    shutdown(handle)
    metrics.counter / histogram / gauge — convention-checked instruments
    log.info / warn / error / debug — structured logs with trace-id injection

Env-var contract (set by the homelab Kustomize component):
    HOMELAB_OTLP_ENDPOINT       (default: Tempo svc URL)
    HOMELAB_LOKI_ENDPOINT       (default: Loki svc URL)
    HOMELAB_METRICS_PORT        (default: 5000)
    HOMELAB_SAMPLE_RATE         (default: 0.1)
    HOMELAB_ENV                 (default: "prod")
    OTEL_SERVICE_NAME           (standard OTel; overrides setup() arg if set)
"""

from .bootstrap import Telemetry, setup, shutdown
from . import metrics, log

__all__ = ["setup", "shutdown", "Telemetry", "metrics", "log"]
__version__ = "0.1.0"
