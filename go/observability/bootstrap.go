// Package observability provides reusable observability primitives for
// homelab Go applications.
//
// Public API mirrors the Python homelab_observability package:
//
//	o, err := observability.Setup(ctx, observability.Config{
//	    ServiceName:    "panchangam",
//	    ServiceVersion: "1.0.0",
//	})
//	if err != nil { log.Fatal(err) }
//	defer observability.Shutdown(ctx, o)
//
// Env-var contract (set by the homelab Kustomize component):
//
//	HOMELAB_OTLP_ENDPOINT       (default: Tempo svc URL)
//	HOMELAB_LOKI_ENDPOINT       (optional; logging via slog if unset)
//	HOMELAB_METRICS_PORT        (default: 9090)
//	HOMELAB_SAMPLE_RATE         (default: 0.1)
//	HOMELAB_ENV                 (default: "prod")
//	OTEL_SERVICE_NAME           (overrides Config.ServiceName if set)
package observability

import (
	"context"
	"errors"
	"fmt"
	"sync"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetricgrpc"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracegrpc"
	"go.opentelemetry.io/otel/propagation"
	sdkmetric "go.opentelemetry.io/otel/sdk/metric"
	sdkresource "go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
)

// Config controls Setup. All fields except ServiceName have working defaults.
type Config struct {
	ServiceName        string
	ServiceVersion     string
	ExtraResourceAttrs map[string]string
}

// Telemetry is the handle returned by Setup. Pass to Shutdown to flush.
type Telemetry struct {
	tracerProvider *sdktrace.TracerProvider
	meterProvider  *sdkmetric.MeterProvider
	resolved       resolvedConfig
}

var (
	setupOnce sync.Once
	state     *Telemetry
	setupErr  error
)

// Setup initializes OpenTelemetry tracing and metrics. Idempotent.
//
// Unlike the Python sibling, this uses BatchSpanProcessor — Go has no fork
// problem, so batching is the better default. The fork-survival rule from the
// design spec applies only to Python.
func Setup(ctx context.Context, cfg Config) (*Telemetry, error) {
	setupOnce.Do(func() {
		state, setupErr = doSetup(ctx, cfg)
	})
	return state, setupErr
}

// Shutdown flushes exporters and tears down providers. Safe to call once;
// subsequent calls are no-ops.
func Shutdown(ctx context.Context, t *Telemetry) error {
	if t == nil {
		return nil
	}
	var errs []error
	if err := t.tracerProvider.Shutdown(ctx); err != nil {
		errs = append(errs, fmt.Errorf("tracer shutdown: %w", err))
	}
	if err := t.meterProvider.Shutdown(ctx); err != nil {
		errs = append(errs, fmt.Errorf("meter shutdown: %w", err))
	}
	return errors.Join(errs...)
}

func doSetup(ctx context.Context, cfg Config) (*Telemetry, error) {
	rc, err := resolveConfig(cfg)
	if err != nil {
		return nil, fmt.Errorf("resolve config: %w", err)
	}

	res, err := buildResource(ctx, rc, cfg.ExtraResourceAttrs)
	if err != nil {
		return nil, fmt.Errorf("build resource: %w", err)
	}

	tp, err := buildTracerProvider(ctx, rc, res)
	if err != nil {
		return nil, fmt.Errorf("tracer provider: %w", err)
	}
	otel.SetTracerProvider(tp)
	otel.SetTextMapPropagator(
		propagation.NewCompositeTextMapPropagator(
			propagation.TraceContext{},
			propagation.Baggage{},
		),
	)

	mp, err := buildMeterProvider(ctx, rc, res)
	if err != nil {
		return nil, fmt.Errorf("meter provider: %w", err)
	}
	otel.SetMeterProvider(mp)
	bindMeter(mp.Meter(rc.serviceName))

	return &Telemetry{
		tracerProvider: tp,
		meterProvider:  mp,
		resolved:       rc,
	}, nil
}

func buildResource(ctx context.Context, rc resolvedConfig, extra map[string]string) (*sdkresource.Resource, error) {
	attrs := []attribute.KeyValue{
		attribute.String("service.name", rc.serviceName),
		attribute.String("service.version", rc.serviceVersion),
		attribute.String("deployment.environment", rc.environment),
		attribute.String("application.type", "homelab-app"),
	}
	for k, v := range extra {
		attrs = append(attrs, attribute.String(k, v))
	}
	extras, err := sdkresource.New(
		ctx,
		sdkresource.WithProcess(),
		sdkresource.WithHost(),
		sdkresource.WithAttributes(attrs...),
	)
	if err != nil {
		return nil, err
	}
	return sdkresource.Merge(sdkresource.Default(), extras)
}

func buildTracerProvider(ctx context.Context, rc resolvedConfig, res *sdkresource.Resource) (*sdktrace.TracerProvider, error) {
	exp, err := otlptracegrpc.New(
		ctx,
		otlptracegrpc.WithEndpoint(rc.otlpHost()),
		otlptracegrpc.WithInsecure(),
	)
	if err != nil {
		return nil, err
	}
	tp := sdktrace.NewTracerProvider(
		sdktrace.WithBatcher(exp),
		sdktrace.WithSampler(sdktrace.TraceIDRatioBased(rc.sampleRate)),
		sdktrace.WithResource(res),
	)
	return tp, nil
}

func buildMeterProvider(ctx context.Context, rc resolvedConfig, res *sdkresource.Resource) (*sdkmetric.MeterProvider, error) {
	exp, err := otlpmetricgrpc.New(
		ctx,
		otlpmetricgrpc.WithEndpoint(rc.otlpHost()),
		otlpmetricgrpc.WithInsecure(),
	)
	if err != nil {
		return nil, err
	}
	mp := sdkmetric.NewMeterProvider(
		sdkmetric.WithReader(sdkmetric.NewPeriodicReader(exp)),
		sdkmetric.WithResource(res),
	)
	return mp, nil
}
