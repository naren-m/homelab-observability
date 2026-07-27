"""A non-blocking SpanExporter decorator (issue #1).

`SimpleSpanProcessor` calls `exporter.export()` synchronously on span end, so a
slow or stalled OTLP collector blocks the request-handling thread — the cause of
the ramayanam outage. This decorator wraps the real exporter: `export()` hands
the batch to a per-process background sender thread and returns immediately,
keeping `SimpleSpanProcessor`'s fork-safe capture while moving the network wait
off the request's critical path.

Fork-safety: the sender thread is created lazily and rebound whenever the pid
changes, so each gunicorn worker gets its own sender (threads do not survive
`fork()`). This is what lets us keep `SimpleSpanProcessor` instead of the banned
`BatchSpanProcessor` (see tests/integration/test_setup_survives_fork.py).
"""

import logging
import os
import queue
import threading
import time

from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

logger = logging.getLogger(__name__)

_SHUTDOWN = object()  # sentinel enqueued to stop the sender thread


class NonBlockingSpanExporter(SpanExporter):
    """Wrap a SpanExporter so export() never blocks the caller."""

    def __init__(self, delegate: SpanExporter, max_queue_size: int = 2048, drain_timeout: float = 3.0) -> None:
        self._delegate = delegate
        self._max_queue_size = max_queue_size
        self._queue: "queue.Queue" = queue.Queue(maxsize=max_queue_size)
        self._drain_timeout = drain_timeout
        self._lock = threading.Lock()
        self._worker: "threading.Thread | None" = None
        self._worker_pid: "int | None" = None
        self._dropped = 0

    def _ensure_worker(self) -> None:
        pid = os.getpid()
        with self._lock:
            if self._worker is not None and self._worker.is_alive() and self._worker_pid == pid:
                return
            # First use, or the process forked. A fork-inherited queue.Queue
            # carries a poisoned Condition (stale waiters from the parent's dead
            # sender thread), so on a pid change we discard the whole queue and
            # start clean before spawning THIS process's sender.
            if self._worker_pid != pid:
                self._queue = queue.Queue(maxsize=self._max_queue_size)
            self._worker_pid = pid
            self._worker = threading.Thread(
                target=self._run, name="otel-nonblocking-export", daemon=True
            )
            self._worker.start()

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _SHUTDOWN:
                    return
                self._delegate.export(item)
            except Exception:  # never let export errors kill the sender
                logger.debug("background span export failed", exc_info=True)
            finally:
                self._queue.task_done()

    def export(self, spans) -> SpanExportResult:
        self._ensure_worker()
        try:
            self._queue.put_nowait(list(spans))
        except queue.Full:
            self._dropped += 1
            logger.debug(
                "span export queue full; dropped a batch (batches dropped=%d)", self._dropped
            )
        return SpanExportResult.SUCCESS

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        # unfinished_tasks reaches 0 only after the sender has actually returned
        # from delegate.export() (task_done), not merely dequeued — so this waits
        # for real delivery, not just for the queue to look empty.
        deadline = time.monotonic() + timeout_millis / 1000.0
        while self._queue.unfinished_tasks > 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        return self._queue.unfinished_tasks == 0

    def shutdown(self) -> None:
        with self._lock:
            worker = self._worker
        if worker is not None and worker.is_alive():
            self._queue.put(_SHUTDOWN)
            worker.join(self._drain_timeout)
        try:
            self._delegate.shutdown()
        except Exception:
            logger.debug("delegate shutdown failed", exc_info=True)
