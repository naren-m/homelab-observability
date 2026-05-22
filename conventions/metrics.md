# Metric Names

Every metric emitted by a homelab app must be listed here. CI fails PRs that add a metric not on this list, or list a metric that no library registers.

## Naming rules (enforced by `metrics.counter()` / `metrics.histogram()`)

- Regex: `^[a-z][a-z0-9_]*_(total|seconds|bytes|count)$`
- Suffix conveys unit/kind:
  - `_total` for counters (monotonically increasing)
  - `_seconds` for time histograms
  - `_bytes` for byte size histograms or gauges
  - `_count` for general gauges
- Prefix with the service name when the metric is app-specific (`ramayanam_*`, `panchangam_*`).
- Standard HTTP/DB metrics use OpenTelemetry semantic-convention names without a service prefix.

## Standard metrics (every HTTP-serving app exposes these)

| Metric | Type | Labels | Source |
|---|---|---|---|
| `http_requests_total` | counter | `method`, `route`, `status_code` | Flask/HTTP instrumentation |
| `http_request_duration_seconds` | histogram | `method`, `route` | Flask/HTTP instrumentation |
| `http_request_size_bytes` | histogram | `method`, `route` | Flask/HTTP instrumentation |
| `http_response_size_bytes` | histogram | `method`, `route` | Flask/HTTP instrumentation |

## Standard metrics (every DB-using app exposes these)

| Metric | Type | Labels |
|---|---|---|
| `db_client_operation_duration_seconds` | histogram | `db_system`, `db_operation` |
| `db_client_connections_count` | gauge | `db_system`, `state` (`active`, `idle`) |

## App-specific metrics

### ramayanam

| Metric | Type | Labels | Purpose |
|---|---|---|---|
| `ramayanam_slokas_searched_total` | counter | `kanda` | User-initiated sloka searches |
| `ramayanam_embed_latency_seconds` | histogram | `model` | Embedding generation latency |
| `ramayanam_graphrag_query_duration_seconds` | histogram | `query_type` | Knowledge graph RAG query latency |

### panchangam

| Metric | Type | Labels | Purpose |
|---|---|---|---|
| `panchangam_events_calculated_total` | counter | `event_type` | Astronomical events calculated |
| `panchangam_astro_calc_seconds` | histogram | `algorithm` | Astronomy calculation latency |

### sanskrit_analyzer

(none yet — to be added when Phase 3 migration begins)

### yoga_sutras

(none yet — to be added when Phase 4 migration begins)

### katamaster

(none yet — to be added when Phase 5 migration begins; will absorb metrics currently in `KataMaster/prometheus.yml`)
