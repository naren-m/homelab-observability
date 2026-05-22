"""Structured logging with auto trace-id injection and Loki shipping.

Public API:
    log.info("message", key=value, ...)
    log.warn(...)
    log.error(...)
    log.debug(...)

Internals:
    _LokiHandler — batched, threaded log shipper to Loki HTTP API.
"""

import json
import logging
import threading
import time
from queue import Empty, Queue
from typing import Any, Dict, List, Optional

import requests
from opentelemetry import trace

logger = logging.getLogger("homelab_observability")


def _emit(level: int, message: str, **fields: Any) -> None:
    record = logger.makeRecord(
        name=logger.name,
        level=level,
        fn="",
        lno=0,
        msg=message,
        args=(),
        exc_info=None,
    )
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        fields["trace_id"] = format(ctx.trace_id, "032x")
        fields["span_id"] = format(ctx.span_id, "016x")
    record.__dict__["homelab_fields"] = fields
    logger.handle(record)


def info(message: str, **fields: Any) -> None:
    _emit(logging.INFO, message, **fields)


def warn(message: str, **fields: Any) -> None:
    _emit(logging.WARNING, message, **fields)


def error(message: str, **fields: Any) -> None:
    _emit(logging.ERROR, message, **fields)


def debug(message: str, **fields: Any) -> None:
    _emit(logging.DEBUG, message, **fields)


class _LokiHandler(logging.Handler):
    """Background-batched Loki shipper. Set on root logger by bootstrap.setup()."""

    _BATCH_SIZE = 100
    _BATCH_TIMEOUT_S = 5.0
    _QUEUE_MAX = 10_000

    def __init__(self, endpoint: str, service_name: str, environment: str):
        super().__init__()
        self._endpoint = endpoint
        self._service = service_name
        self._environment = environment
        self._queue: "Queue[Dict[str, Any]]" = Queue(maxsize=self._QUEUE_MAX)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = self._build_entry(record)
            try:
                self._queue.put_nowait(entry)
            except Exception:
                pass
        except Exception as e:
            logging.getLogger(__name__).debug("loki emit failed: %s", e)

    def _build_entry(self, record: logging.LogRecord) -> Dict[str, Any]:
        # Stream labels: low-cardinality only (service, level, environment).
        labels = {
            "service": self._service,
            "environment": self._environment,
            "level": record.levelname.lower(),
        }
        # Line payload: everything else as JSON.
        payload = {
            "msg": record.getMessage(),
            "logger": record.name,
        }
        homelab_fields = record.__dict__.get("homelab_fields") or {}
        payload.update(homelab_fields)
        if record.exc_info:
            payload["exception"] = self.format(record)
        return {
            "ts_ns": int(record.created * 1_000_000_000),
            "labels": labels,
            "line": json.dumps(payload, default=str),
        }

    def _worker(self) -> None:
        batch: List[Dict[str, Any]] = []
        last_send = time.time()
        while not self._stop.is_set():
            try:
                try:
                    batch.append(self._queue.get(timeout=1.0))
                except Empty:
                    pass
                now = time.time()
                full = len(batch) >= self._BATCH_SIZE
                timed_out = batch and (now - last_send) >= self._BATCH_TIMEOUT_S
                if (full or timed_out) and batch:
                    self._send(batch)
                    batch = []
                    last_send = now
            except Exception as e:
                logging.getLogger(__name__).debug("loki worker tick failed: %s", e)
        if batch:
            self._send(batch)

    def _send(self, batch: List[Dict[str, Any]]) -> None:
        streams: Dict[str, Dict[str, Any]] = {}
        for entry in batch:
            key = json.dumps(entry["labels"], sort_keys=True)
            stream = streams.setdefault(
                key, {"stream": entry["labels"], "values": []}
            )
            stream["values"].append([str(entry["ts_ns"]), entry["line"]])
        try:
            resp = requests.post(
                self._endpoint,
                json={"streams": list(streams.values())},
                headers={"Content-Type": "application/json"},
                timeout=10,
            )
            if resp.status_code != 204:
                logging.getLogger(__name__).warning(
                    "loki push %d: %s", resp.status_code, resp.text[:200]
                )
        except Exception as e:
            logging.getLogger(__name__).debug("loki push exception: %s", e)

    def close(self) -> None:
        self._stop.set()
        try:
            self._thread.join(timeout=5.0)
        except Exception:
            pass
        super().close()
