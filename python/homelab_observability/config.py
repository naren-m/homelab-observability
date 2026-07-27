"""Env-var resolution for homelab_observability.

The HOMELAB_* contract is set by the Kustomize component. Apps do not configure
the lib by hand — they pass service_name to setup() and rely on env for the rest.
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Config:
    service_name: str
    service_version: str
    environment: str
    otlp_endpoint: str
    loki_endpoint: Optional[str]
    metrics_port: int
    sample_rate: float
    # Max seconds any single OTLP export may block the background sender (and the
    # shutdown flush). Bounds the blast radius of a stalled collector; the
    # NonBlockingSpanExporter keeps it off the request thread entirely.
    otlp_timeout: float = 3.0

    def validate(self) -> None:
        if not self.service_name:
            raise ValueError("service_name is required")
        if not (0.0 <= self.sample_rate <= 1.0):
            raise ValueError(f"sample_rate must be in [0.0, 1.0], got {self.sample_rate}")
        if not (1 <= self.metrics_port <= 65535):
            raise ValueError(f"metrics_port out of range: {self.metrics_port}")


def from_env(
    service_name: str,
    service_version: str = "unknown",
) -> Config:
    """Build a Config from env vars, with caller-supplied defaults for name/version.

    OTEL_SERVICE_NAME env var (if set) wins over the service_name argument —
    matches OpenTelemetry semantic convention precedence.
    """
    return Config(
        service_name=os.getenv("OTEL_SERVICE_NAME", service_name),
        service_version=os.getenv("OTEL_SERVICE_VERSION", service_version),
        environment=os.getenv("HOMELAB_ENV", "prod"),
        otlp_endpoint=os.getenv(
            "HOMELAB_OTLP_ENDPOINT",
            "http://tempo.monitoring.svc.cluster.local:4317",
        ),
        loki_endpoint=os.getenv("HOMELAB_LOKI_ENDPOINT") or None,
        metrics_port=_parse_int(os.getenv("HOMELAB_METRICS_PORT"), 5000),
        sample_rate=_parse_float(os.getenv("HOMELAB_SAMPLE_RATE"), 0.1),
        otlp_timeout=_parse_float(os.getenv("HOMELAB_OTLP_TIMEOUT"), 3.0),
    )


def _parse_int(value: Optional[str], default: int) -> int:
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        logger.warning("invalid int %r, using default %d", value, default)
        return default


def _parse_float(value: Optional[str], default: float) -> float:
    if not value:
        return default
    try:
        return float(value)
    except ValueError:
        logger.warning("invalid float %r, using default %f", value, default)
        return default
