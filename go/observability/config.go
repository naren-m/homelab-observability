package observability

import (
	"fmt"
	"net/url"
	"os"
	"strconv"
)

type resolvedConfig struct {
	serviceName    string
	serviceVersion string
	environment    string
	otlpEndpoint   string // full URL form (with scheme), kept for diagnostics
	lokiEndpoint   string // empty if unset
	metricsPort    int
	sampleRate     float64
}

// otlpHost returns the host:port the OTLP gRPC exporter expects (no scheme).
func (r resolvedConfig) otlpHost() string {
	if u, err := url.Parse(r.otlpEndpoint); err == nil && u.Host != "" {
		return u.Host
	}
	return r.otlpEndpoint
}

func resolveConfig(cfg Config) (resolvedConfig, error) {
	name := cfg.ServiceName
	if env := os.Getenv("OTEL_SERVICE_NAME"); env != "" {
		name = env
	}
	if name == "" {
		return resolvedConfig{}, fmt.Errorf("ServiceName is required (or set OTEL_SERVICE_NAME)")
	}

	version := cfg.ServiceVersion
	if env := os.Getenv("OTEL_SERVICE_VERSION"); env != "" {
		version = env
	}
	if version == "" {
		version = "unknown"
	}

	rc := resolvedConfig{
		serviceName:    name,
		serviceVersion: version,
		environment:    envOr("HOMELAB_ENV", "prod"),
		otlpEndpoint:   envOr("HOMELAB_OTLP_ENDPOINT", "http://tempo.monitoring.svc.cluster.local:4317"),
		lokiEndpoint:   os.Getenv("HOMELAB_LOKI_ENDPOINT"),
		metricsPort:    parseInt(os.Getenv("HOMELAB_METRICS_PORT"), 9090),
		sampleRate:     parseFloat(os.Getenv("HOMELAB_SAMPLE_RATE"), 0.1),
	}

	if rc.sampleRate < 0 || rc.sampleRate > 1 {
		return resolvedConfig{}, fmt.Errorf("HOMELAB_SAMPLE_RATE out of range [0,1]: %f", rc.sampleRate)
	}
	if rc.metricsPort < 1 || rc.metricsPort > 65535 {
		return resolvedConfig{}, fmt.Errorf("HOMELAB_METRICS_PORT out of range: %d", rc.metricsPort)
	}
	return rc, nil
}

func envOr(key, def string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return def
}

func parseInt(s string, def int) int {
	if s == "" {
		return def
	}
	if v, err := strconv.Atoi(s); err == nil {
		return v
	}
	return def
}

func parseFloat(s string, def float64) float64 {
	if s == "" {
		return def
	}
	if v, err := strconv.ParseFloat(s, 64); err == nil {
		return v
	}
	return def
}
