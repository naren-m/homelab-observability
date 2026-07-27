"""Behavioral guard for the ramayanam outage (issue #1).

The invariant: emitting a span must never block the caller on the OTLP
network round-trip. SimpleSpanProcessor calls exporter.export() synchronously
on span end, so the exporter itself must hand off to a background sender and
return immediately. These tests assert that behavior directly, and that spans
still reach the underlying exporter.
"""

import threading
import time

from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from homelab_observability.nonblocking_exporter import NonBlockingSpanExporter


class _BlockingExporter(SpanExporter):
    """A delegate whose export() blocks until explicitly released."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.exported: list = []

    def export(self, spans) -> SpanExportResult:
        self.release.wait(30)
        self.exported.extend(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        self.release.set()


class _RecordingExporter(SpanExporter):
    """A delegate that records everything it receives, without blocking."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.exported: list = []

    def export(self, spans) -> SpanExportResult:
        with self._lock:
            self.exported.extend(spans)
        return SpanExportResult.SUCCESS

    def count(self) -> int:
        with self._lock:
            return len(self.exported)

    def shutdown(self) -> None:
        pass


def test_export_does_not_block_caller_when_delegate_stalls():
    delegate = _BlockingExporter()
    exporter = NonBlockingSpanExporter(delegate)
    try:
        start = time.monotonic()
        result = exporter.export(["span-a"])
        elapsed = time.monotonic() - start

        assert result == SpanExportResult.SUCCESS
        assert elapsed < 0.5, f"export() blocked the caller for {elapsed:.3f}s"
    finally:
        delegate.shutdown()
        exporter.shutdown()


def test_spans_are_delivered_to_delegate_in_background():
    delegate = _RecordingExporter()
    exporter = NonBlockingSpanExporter(delegate)
    try:
        exporter.export(["s1", "s2", "s3"])

        deadline = time.monotonic() + 5
        while delegate.count() < 3 and time.monotonic() < deadline:
            time.sleep(0.01)

        assert delegate.exported == ["s1", "s2", "s3"]
    finally:
        exporter.shutdown()
