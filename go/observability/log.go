package observability

import (
	"context"
	"log/slog"
	"os"

	"go.opentelemetry.io/otel/trace"
)

// Log returns a *slog.Logger with the current span's trace_id and span_id
// auto-attached as structured fields. If ctx carries no active span, fields
// are omitted (rather than emitting zero IDs).
//
// Mirrors the Python lib's log.info("...", **fields) shape via slog's
// key-value variadic.
func Log(ctx context.Context) *slog.Logger {
	l := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
		Level: slog.LevelInfo,
	}))
	span := trace.SpanFromContext(ctx)
	if !span.SpanContext().IsValid() {
		return l
	}
	return l.With(
		"trace_id", span.SpanContext().TraceID().String(),
		"span_id", span.SpanContext().SpanID().String(),
	)
}
