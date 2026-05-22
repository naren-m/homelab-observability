# Log Fields

Every log record emitted via `homelab_observability.log` (Python) or `obs.Log()` (Go) carries this contract.

## Auto-injected fields (the lib sets these; user code does not)

| Field | Type | Example |
|---|---|---|
| `timestamp` | RFC3339 string | `2026-05-21T09:32:14.123Z` |
| `level` | string enum | `info`, `warn`, `error`, `debug` |
| `service.name` | string | `ramayanam` |
| `service.version` | string | `041014-23Apr26-0348151` |
| `deployment.environment` | string | `prod` |
| `trace_id` | hex string (W3C) | `abcd1234...` (32 hex chars) |
| `span_id` | hex string (W3C) | `ef567890...` (16 hex chars) |
| `logger` | string | Python module path or Go file path |

## User-supplied fields

Pass as keyword args (Python) or key-value pairs (Go). Naming rules:

- Snake_case (`user_id`, `sloka_id`, `request_path`).
- Never use a name that collides with auto-injected fields.
- Avoid high-cardinality fields as log keys (use them as values, not keys).

## Logging convention

- Use `info` for normal request handling; `debug` is dropped in prod.
- Use `warn` for recoverable degradation (cache miss, retry succeeded after first failure).
- Use `error` only for unrecoverable failure of the request or task at hand.
- Never log full HTTP bodies, full SQL statements, or PII.
