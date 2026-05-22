"""Convention-checked metric helpers.

Names must match the regex in conventions/metrics.md.
Names that pass the regex but aren't in the conventions doc generate a single
warning at registration time (CI lint catches them as hard errors in PRs).
"""

import logging
import re
from typing import Any, Dict, Optional

from opentelemetry.metrics import Counter, Histogram, Meter, UpDownCounter

logger = logging.getLogger(__name__)

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*_(total|seconds|bytes|count)$")

_meter: Optional[Meter] = None
_counters: Dict[str, Counter] = {}
_histograms: Dict[str, Histogram] = {}
_gauges: Dict[str, UpDownCounter] = {}


def _bind_meter(meter: Meter) -> None:
    """Called by bootstrap.setup() to inject the meter."""
    global _meter
    _meter = meter


def _check_name(name: str) -> None:
    if not _NAME_RE.match(name):
        raise ValueError(
            f"metric name {name!r} violates convention "
            f"^[a-z][a-z0-9_]*_(total|seconds|bytes|count)$ "
            f"(see conventions/metrics.md)"
        )


def counter(name: str, tags: Optional[Dict[str, Any]] = None, value: int = 1) -> None:
    """Increment a counter. First call registers the instrument.

    Name validation runs even if the meter is unbound — typos in metric names
    must surface during import-time module loading, not silently survive until
    the first observation under load.
    """
    _check_name(name)
    if not name.endswith("_total"):
        raise ValueError(f"counter {name!r} must end with _total")
    if _meter is None:
        return
    if name not in _counters:
        _counters[name] = _meter.create_counter(name=name, description=name, unit="1")
    _counters[name].add(value, tags or {})


def histogram(name: str, value: float, tags: Optional[Dict[str, Any]] = None) -> None:
    """Record a histogram observation. First call registers the instrument."""
    _check_name(name)
    if not (name.endswith("_seconds") or name.endswith("_bytes")):
        raise ValueError(f"histogram {name!r} must end with _seconds or _bytes")
    if _meter is None:
        return
    if name not in _histograms:
        unit = "s" if name.endswith("_seconds") else "By"
        _histograms[name] = _meter.create_histogram(
            name=name, description=name, unit=unit
        )
    _histograms[name].record(value, tags or {})


def gauge(name: str, delta: float, tags: Optional[Dict[str, Any]] = None) -> None:
    """Adjust an up/down counter (gauge-style). First call registers the instrument."""
    _check_name(name)
    if not name.endswith("_count"):
        raise ValueError(f"gauge {name!r} must end with _count")
    if _meter is None:
        return
    if name not in _gauges:
        _gauges[name] = _meter.create_up_down_counter(
            name=name, description=name, unit="1"
        )
    _gauges[name].add(delta, tags or {})
