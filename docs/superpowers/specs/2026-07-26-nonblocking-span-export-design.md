# Non-blocking span export — design

Date: 2026-07-26
Repo: `homelab-observability` (shared lib) — consumed by `ramayanam` and other homelab apps.

## Problem

`ramayanam.naren.me` went publicly unreachable (requests timing out at Cloudflare)
while the app pod was `1/1 Ready`, `0` restarts, CPU idle, and healthy in-cluster.

Root cause, confirmed by measurement:

- `homelab_observability.bootstrap._setup_tracing` installs a
  **`SimpleSpanProcessor`** wrapping an OTLP gRPC exporter
  (`bootstrap.py:131`). `SimpleSpanProcessor` exports **every sampled span
  synchronously, in the request-handling thread**, with **no export timeout**
  (OTLP gRPC default ~10 s).
- When span export stalls — a wedged long-lived gRPC channel, tempo backpressure,
  a cross-node blip (ramayanam runs on `k3s-mac-ultra`, tempo on `k3s-control`) —
  **the user's request stalls with it**, up to ~10 s.
- Sampling is `HOMELAB_SAMPLE_RATE=0.1` (10%), so only ~1 in 10 requests emits a
  span and hits the stall — which is why homepage latency was *intermittent*
  (measured: mostly ~1 ms, occasional 10 s).
- `ramayanam` runs a **single** gunicorn worker (deliberate — see Non-goals), so
  stalled requests serialize and push past Cloudflare/client timeouts → the site
  reads as down.

### Why it looked healthy

The OTEL Flask instrumentation excludes health/probe URLs, so `/health/live`
never emits a span, never exports, and stays ~3 ms. Liveness/readiness passed
continuously while real traffic died. The excluded-vs-traced latency split
(3 ms vs 10 s, same worker, same instant) is the decisive evidence that the
fault is *synchronous span export*, not the node or tempo.

### Confirmation

A `kubectl rollout restart` of ramayanam restored the site immediately
(public `/` 0.12–0.22 s), proving the fault lived in **process-local state**
(a wedged exporter channel), not in tempo (up 23 d, reachable from the pod in
43 ms) or the node. The restart is an ephemeral mitigation; the coupling recurs
on the next channel break.

## Goal

Telemetry export must **never** sit on the request's critical path, regardless of
collector state (down, slow, flapping, or a wedged channel). The fix must remain
safe under gunicorn pre-fork.

## Non-goals

- **Not** bumping ramayanam worker count. `--workers 1` is a deliberate
  correctness constraint: the Guru conversation store is in-memory *per process*,
  so >1 sync worker makes follow-ups 404 on the worker that didn't create the
  conversation (the bug tracked by `tasks-os1`, Redis-backed shared store). The
  async-export fix resolves the outage without touching workers.
- **Not** fixing tempo — tempo is healthy. This fix makes the app indifferent to
  tempo's availability.

## Design

The two OTel span processors force a bad trade: `SimpleSpanProcessor` captures
reliably under fork but exports synchronously (this outage); `BatchSpanProcessor`
exports async but its background thread dies on fork, silently dropping spans (a
prior "ramayanam trace-gap incident", guarded by an AST ban in
`test_setup_survives_fork.py`). These are orthogonal concerns the processors
conflate — **when** export happens vs. **whether the caller waits**. We keep
`SimpleSpanProcessor` and make only the *exporter* non-blocking.

### Change

1. **New `NonBlockingSpanExporter` decorator**
   (`python/homelab_observability/nonblocking_exporter.py`). Wraps a real
   `SpanExporter`. `export()` puts the batch on a bounded in-process
   `queue.Queue` (drops on full — never blocks) and returns `SUCCESS`
   immediately; a **per-process daemon sender thread** drains the queue and does
   the real OTLP call off the request thread. `force_flush()` waits on
   `unfinished_tasks` (real delivery, not just dequeue); `shutdown()` drains
   bounded by `drain_timeout`.

2. **Fork-safety without abandoning `SimpleSpanProcessor`.** The sender thread is
   created lazily and rebound on any **pid change**; on fork the exporter also
   **discards the inherited `queue.Queue`** (its `Condition` carries a poisoned
   waiter from the parent's dead sender) and starts a clean one. Each gunicorn
   worker thus gets its own sender + queue. `SimpleSpanProcessor` stays in place,
   so the AST ban on `BatchSpanProcessor` remains green — no `reinit_after_fork()`
   hook and no ramayanam `gunicorn.conf.py` needed.

3. **Wire it in `bootstrap._setup_tracing`:**
   `SimpleSpanProcessor(NonBlockingSpanExporter(OTLPSpanExporter(..., timeout=config.otlp_timeout)))`.
   New config field `Config.otlp_timeout` (seconds, `HOMELAB_OTLP_TIMEOUT`,
   default `3.0`) bounds the *background* export + shutdown flush. Update the
   stale `SimpleSpanProcessor` comment to explain the non-blocking wrap.

### Tests (TDD — written first, watched fail)

- `test_nonblocking_exporter.py`: `export()` returns in <0.5 s even when the
  delegate blocks 30 s; enqueued spans are delivered to the delegate in the
  background.
- `test_nonblocking_fork.py`: after `os.fork()` (parent sender already running), a
  span emitted in the child is still delivered — proving the child re-creates its
  own sender + queue. (Caught a real bug: recreating only the thread left the
  poisoned inherited queue; the fix recreates the queue too.)
- `test_tracing_wiring.py`: AST guard that `bootstrap` imports + instantiates
  `NonBlockingSpanExporter` (companion to the existing SimpleSpanProcessor-in /
  BatchSpanProcessor-out guards, which stay green).
- `test_config.py`: `otlp_timeout` env parse + `3.0` default.
- Functional smoke: 50 spans to an unreachable collector emit in ~0.001 s.

## Rollout

Cross-repo, following the documented pinning contract
(`ramayanam/requirements.txt` comment + `homelab/.../ramayanam/kustomization.yaml`
comment):

1. `homelab-observability`: implement + test, bump `python/pyproject.toml`
   `version` `0.1.0` → **`0.2.0`**, PR to `main`, tag `v0.2.0`.
2. `ramayanam`: bump the `requirements.txt` pin
   `homelab-observability[flask] @ ...@v0.1.0` → `@v0.2.0`. Issue-first + worktree
   per ramayanam CLAUDE.md.
3. `homelab` (GitOps): bump the kustomize component ref
   `.../homelab-observability//kustomize/component?ref=v0.1.0` → `?ref=v0.2.0`
   in `base/applications/ramayanam/kustomization.yaml`. Small cleanup in
   `deployment.yaml`: keep `OTEL_BSP_SCHEDULE_DELAY=500` (now meaningful under
   Batch — it is the flush interval) but fix the stale "while we debug the
   gunicorn pre-fork trace export / SimpleSpanProcessor" comment (lines 191–195).
4. Overlay CI build → ArgoCD reconcile.

## Verification

- Lib: new + existing tests green (`cd python && pytest`).
- Staging behavior: temporarily `kubectl scale deploy/tempo -n monitoring --replicas=0`,
  drive traffic at ramayanam `/`, confirm p99 stays fast (no ~10 s stalls),
  then restore tempo. A green ArgoCD sync ≠ healthy — confirm the new pod is
  `1/1`, `0` restarts, `/health/live` 200, and `/` fast under a dead-collector.
- Confirm spans still reach tempo when it *is* up (traces visible in Grafana).

## Related

- `tasks-os1` — Redis-backed shared Guru conversation store (unblocks >1 worker later).
- ramayanam deploy discipline: issue-first, worktree, ≥85% coverage, GitOps deploy.
