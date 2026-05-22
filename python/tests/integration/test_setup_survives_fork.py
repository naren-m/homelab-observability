"""The regression guard for the gunicorn pre-fork bug.

This test encodes the lesson from the ramayanam trace-gap incident:
BatchSpanProcessor's background thread does NOT inherit through fork(),
so spans emitted in the child are silently dropped. The lib must use
SimpleSpanProcessor; any future "performance" PR that switches back to
BatchSpanProcessor must fail this test loudly.

We walk the bootstrap module's AST looking for:
  - import statements
  - constructor calls (Name() or Attribute().())
referencing the BatchSpanProcessor class. Docstrings and comments
mentioning the deprecated class are fine — they document the rule.
"""

import ast


def _used_names(node: ast.AST) -> set[str]:
    """Collect all imported-from names and call-target identifiers."""
    used: set[str] = set()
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


def test_simple_span_processor_in_use():
    from homelab_observability import bootstrap

    tree = ast.parse(open(bootstrap.__file__).read())
    used = _used_names(tree)
    assert "SimpleSpanProcessor" in used, (
        "regression: bootstrap must IMPORT and INSTANTIATE SimpleSpanProcessor"
    )


def test_batch_span_processor_not_in_use():
    from homelab_observability import bootstrap

    tree = ast.parse(open(bootstrap.__file__).read())
    used = _used_names(tree)
    assert "BatchSpanProcessor" not in used, (
        "regression: bootstrap must NOT import or instantiate BatchSpanProcessor "
        "(gunicorn pre-fork drops its background thread; spans are silently lost)"
    )
