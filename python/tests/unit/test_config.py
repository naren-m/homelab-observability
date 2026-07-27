"""Config resolution from env vars."""

import pytest

from homelab_observability.config import Config, from_env


def test_defaults(monkeypatch):
    for var in ("HOMELAB_ENV", "HOMELAB_OTLP_ENDPOINT", "HOMELAB_LOKI_ENDPOINT",
                "HOMELAB_METRICS_PORT", "HOMELAB_SAMPLE_RATE", "HOMELAB_OTLP_TIMEOUT",
                "OTEL_SERVICE_NAME", "OTEL_SERVICE_VERSION"):
        monkeypatch.delenv(var, raising=False)
    cfg = from_env(service_name="myapp")
    assert cfg.service_name == "myapp"
    assert cfg.environment == "prod"
    assert cfg.sample_rate == 0.1
    assert cfg.metrics_port == 5000
    assert cfg.loki_endpoint is None
    assert "tempo.monitoring.svc.cluster.local:4317" in cfg.otlp_endpoint
    assert cfg.otlp_timeout == 3.0


def test_otlp_timeout_from_env(monkeypatch):
    monkeypatch.setenv("HOMELAB_OTLP_TIMEOUT", "1.5")
    cfg = from_env(service_name="myapp")
    assert cfg.otlp_timeout == 1.5


def test_otel_service_name_wins(monkeypatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "overridden")
    cfg = from_env(service_name="ignored")
    assert cfg.service_name == "overridden"


def test_validate_rejects_bad_sample_rate():
    with pytest.raises(ValueError, match="sample_rate"):
        Config(
            service_name="x", service_version="1", environment="prod",
            otlp_endpoint="http://x:4317", loki_endpoint=None,
            metrics_port=5000, sample_rate=1.5,
        ).validate()


def test_validate_requires_service_name():
    with pytest.raises(ValueError, match="service_name"):
        Config(
            service_name="", service_version="1", environment="prod",
            otlp_endpoint="http://x:4317", loki_endpoint=None,
            metrics_port=5000, sample_rate=0.1,
        ).validate()
