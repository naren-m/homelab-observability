"""Fork-safety guard for NonBlockingSpanExporter (issue #1).

The whole reason we keep SimpleSpanProcessor (and wrap only the exporter) is that
background threads do NOT survive gunicorn's fork(). This test forks after the
parent has already started its sender thread, then emits a span in the child and
asserts it is still delivered — proving the child re-creates its own sender.

Cross-process delivery is verified through a plain file (not multiprocessing.Queue,
whose feeder thread + locks deadlock when inherited across fork()).
"""

import os
import time

import pytest
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from homelab_observability.nonblocking_exporter import NonBlockingSpanExporter


class _FileExporter(SpanExporter):
    """Delegate that appends received spans to a file, durably."""

    def __init__(self, path: str) -> None:
        self._path = path

    def export(self, spans) -> SpanExportResult:
        with open(self._path, "a") as f:
            for s in spans:
                f.write(str(s) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        pass


@pytest.mark.skipif(not hasattr(os, "fork"), reason="platform has no fork()")
@pytest.mark.filterwarnings("ignore:This process.*is multi-threaded:DeprecationWarning")
def test_span_emitted_after_fork_is_delivered(tmp_path):
    path = str(tmp_path / "spans.log")
    exporter = NonBlockingSpanExporter(_FileExporter(path))

    # Start the parent's sender thread first, so the child must make its own.
    exporter.export(["parent-span"])
    exporter.force_flush(2000)

    pid = os.fork()
    if pid == 0:  # child: the parent's sender thread does NOT exist here
        code = 1
        try:
            exporter.export(["child-span"])
            code = 0 if exporter.force_flush(5000) else 1
        finally:
            os._exit(code)

    _, status = os.waitpid(pid, 0)
    exporter.shutdown()

    content = ""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if os.path.exists(path):
            content = open(path).read()
            if "child-span" in content:
                break
        time.sleep(0.05)

    assert os.waitstatus_to_exitcode(status) == 0, "child force_flush() timed out"
    assert "child-span" in content, (
        f"child span not delivered — the child did not re-create its sender; file={content!r}"
    )
