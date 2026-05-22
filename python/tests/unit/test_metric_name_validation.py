"""Convention enforcement: metric names must match the regex from conventions/metrics.md."""

import pytest

from homelab_observability import metrics


def test_counter_must_end_with_total():
    with pytest.raises(ValueError, match="must end with _total"):
        metrics.counter("ramayanam_requests_seconds")


def test_histogram_must_end_with_seconds_or_bytes():
    with pytest.raises(ValueError, match="must end with _seconds or _bytes"):
        metrics.histogram("ramayanam_requests_total", 0.1)


def test_gauge_must_end_with_count():
    with pytest.raises(ValueError, match="must end with _count"):
        metrics.gauge("ramayanam_connections_total", 1)


def test_invalid_chars_rejected():
    with pytest.raises(ValueError, match="violates convention"):
        metrics.counter("Ramayanam-Requests-Total")  # uppercase + hyphens


def test_no_meter_bound_is_silent_noop():
    # Before bootstrap.setup(), calls must not raise — apps may emit metrics
    # during import-time module loading before setup() has been called.
    metrics._meter = None
    metrics.counter("foo_total")
    metrics.histogram("foo_seconds", 1.0)
    metrics.gauge("foo_count", 1)
