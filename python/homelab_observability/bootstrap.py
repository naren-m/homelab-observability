"""Bootstrap entry point: setup() and shutdown().

Encodes the homelab-specific design choices that callers should not have to know:
  - SimpleSpanProcessor (not BatchSpanProcessor) so spans survive gunicorn pre-fork.
  - PrometheusMetricReader exposed at /metrics on HOMELAB_METRICS_PORT.
  - Loki handler attached to root logger when HOMELAB_LOKI_ENDPOINT is set.
  - Resource attributes derived from Config + extra_resource_attrs.
"""

import atexit
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from opentelemetry import metrics as otel_metrics
from opentelemetry import trace
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased

from . import metrics as homelab_metrics
from .config import Config, from_env

logger = logging.getLogger(__name__)

_state: Optional["Telemetry"] = None


@dataclass
class Telemetry:
    """Handle returned by setup(). Holds providers and loki handler for shutdown()."""

    config: Config
    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    loki_handler: Optional[logging.Handler] = None


def setup(
    service_name: str,
    service_version: str = "unknown",
    flask_app: Any = None,
    extra_resource_attrs: Optional[Dict[str, str]] = None,
) -> Telemetry:
    """Initialize OpenTelemetry tracing, metrics, and Loki logging.

    Idempotent — repeat calls return the existing handle.
    Fork-safe — SimpleSpanProcessor survives gunicorn pre-fork.
    """
    global _state
    if _state is not None:
        logger.warning("setup() already called; returning existing handle")
        return _state

    config = from_env(service_name=service_name, service_version=service_version)
    config.validate()

    resource = _build_resource(config, extra_resource_attrs or {})
    tracer_provider = _setup_tracing(config, resource)
    meter_provider = _setup_metrics(config, resource)
    loki_handler = _setup_loki(config) if config.loki_endpoint else None

    homelab_metrics._bind_meter(otel_metrics.get_meter(config.service_name))

    if flask_app is not None:
        _setup_flask(flask_app, config)

    _state = Telemetry(
        config=config,
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        loki_handler=loki_handler,
    )
    atexit.register(lambda: shutdown(_state) if _state else None)
    logger.info(
        "homelab_observability ready: service=%s env=%s otlp=%s loki=%s",
        config.service_name,
        config.environment,
        config.otlp_endpoint,
        bool(config.loki_endpoint),
    )
    return _state


def shutdown(handle: Optional[Telemetry]) -> None:
    """Flush exporters and detach handlers. Safe to call multiple times."""
    global _state
    if handle is None:
        return
    try:
        handle.tracer_provider.shutdown()
    except Exception as e:
        logger.warning("tracer shutdown failed: %s", e)
    try:
        handle.meter_provider.shutdown()
    except Exception as e:
        logger.warning("meter shutdown failed: %s", e)
    if handle.loki_handler is not None:
        try:
            handle.loki_handler.close()
            logging.getLogger().removeHandler(handle.loki_handler)
        except Exception as e:
            logger.warning("loki handler shutdown failed: %s", e)
    _state = None


def _build_resource(config: Config, extra: Dict[str, str]) -> Resource:
    attrs: Dict[str, Any] = {
        "service.name": config.service_name,
        "service.version": config.service_version,
        "deployment.environment": config.environment,
        "application.type": "homelab-app",
    }
    attrs.update(extra)
    return Resource.create(attrs)


def _setup_tracing(config: Config, resource: Resource) -> TracerProvider:
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

    from .nonblocking_exporter import NonBlockingSpanExporter

    provider = TracerProvider(
        resource=resource,
        sampler=TraceIdRatioBased(config.sample_rate),
    )
    # SimpleSpanProcessor (not Batch) — survives gunicorn pre-fork; Batch's
    # background flush thread does not, silently dropping spans (guarded by
    # tests/integration/test_setup_survives_fork.py). But SimpleSpanProcessor
    # exports synchronously on span end, so the OTLP exporter must be wrapped
    # NON-BLOCKING (issue #1: a stalled collector was blocking request threads
    # ~10s and taking ramayanam.naren.me down). NonBlockingSpanExporter hands
    # export to a per-process daemon sender (re-created after fork) so the
    # request thread never waits on the network; otlp_timeout bounds the
    # background call. See: docs/superpowers/specs/2026-07-26-nonblocking-span-export-design.md
    exporter = OTLPSpanExporter(
        endpoint=config.otlp_endpoint, insecure=True, timeout=config.otlp_timeout
    )
    provider.add_span_processor(SimpleSpanProcessor(NonBlockingSpanExporter(exporter)))
    trace.set_tracer_provider(provider)
    return provider


def _setup_metrics(config: Config, resource: Resource) -> MeterProvider:
    provider = MeterProvider(
        resource=resource,
        metric_readers=[PrometheusMetricReader()],
    )
    otel_metrics.set_meter_provider(provider)
    return provider


def _setup_loki(config: Config) -> logging.Handler:
    from .log import _LokiHandler  # local import to avoid cycle at module load

    handler = _LokiHandler(
        endpoint=config.loki_endpoint,
        service_name=config.service_name,
        environment=config.environment,
    )
    logging.getLogger().addHandler(handler)
    return handler


def _setup_flask(app: Any, config: Config) -> None:
    from opentelemetry.instrumentation.flask import FlaskInstrumentor
    from opentelemetry.instrumentation.logging import LoggingInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor

    FlaskInstrumentor().instrument_app(app)
    RequestsInstrumentor().instrument()
    LoggingInstrumentor().instrument(set_logging_format=True)

    @app.route("/metrics")
    def _metrics_endpoint():
        from flask import Response
        from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
