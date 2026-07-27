"""Wiring guard: the OTLP exporter must be wrapped non-blocking (issue #1).

SimpleSpanProcessor exports synchronously on span end, so the exporter it drives
must be the NonBlockingSpanExporter — otherwise a stalled collector blocks the
request thread. This is the companion to test_setup_survives_fork.py, which keeps
SimpleSpanProcessor in and BatchSpanProcessor out.
"""

import ast


def _used_names(node: ast.AST) -> set:
    used = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.ImportFrom):
            for alias in sub.names:
                used.add(alias.name)
        elif isinstance(sub, ast.Import):
            for alias in sub.names:
                used.add(alias.name.split(".")[-1])
        elif isinstance(sub, ast.Call):
            target = sub.func
            if isinstance(target, ast.Name):
                used.add(target.id)
            elif isinstance(target, ast.Attribute):
                used.add(target.attr)
    return used


def test_nonblocking_exporter_is_wired():
    from homelab_observability import bootstrap

    used = _used_names(ast.parse(open(bootstrap.__file__).read()))
    assert "NonBlockingSpanExporter" in used, (
        "bootstrap must import and instantiate NonBlockingSpanExporter so the "
        "synchronous SimpleSpanProcessor never blocks the request thread on export"
    )
