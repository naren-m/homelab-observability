# Resource & Span Attributes

Attributes that must appear on every emitted span, log record, and metric exemplar from every homelab app. The libraries set these automatically from `Setup()` arguments and env vars; do not set them by hand.

## Required resource attributes (set by `Setup()`)

| Attribute | Source | Example |
|---|---|---|
| `service.name` | `Setup(service_name=...)` argument | `ramayanam` |
| `service.version` | `Setup(service_version=...)` argument | `041014-23Apr26-0348151` |
| `deployment.environment` | `HOMELAB_ENV` env var | `prod` |
| `application.type` | constant in lib | `homelab-app` |

## Optional resource attributes (set by `extra_resource_attrs`)

| Attribute | Purpose |
|---|---|
| `app.locale` | Primary content language code (`sa`, `en`, `te`) |
| `app.category` | Coarse grouping (`text-corpus`, `astronomy`, `learning`) |
| `app.owner` | Slack handle or team name responsible for the service |

## Span attributes (set by instrumentation, not user code)

| Attribute | Where it comes from |
|---|---|
| `http.request.method` | Flask/HTTP auto-instrumentation |
| `http.response.status_code` | Flask/HTTP auto-instrumentation |
| `http.route` | Flask/HTTP auto-instrumentation |
| `db.system` | DB driver auto-instrumentation |
| `db.statement` | DB driver auto-instrumentation (sampled, sanitized) |

## Naming rules

- Use OpenTelemetry semantic conventions where they exist (`http.*`, `db.*`, `messaging.*`).
- For homelab-specific attributes, prefix with `app.` (`app.locale`, `app.category`).
- Never use dotted attribute names that collide with OTel semantic conventions.
- Snake_case is forbidden for attributes; use dotted notation.
