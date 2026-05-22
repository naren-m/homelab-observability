package observability

import (
	"context"
	"fmt"
	"regexp"
	"sync"

	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/metric"
)

var nameRE = regexp.MustCompile(`^[a-z][a-z0-9_]*_(total|seconds|bytes|count)$`)

var (
	boundMeter metric.Meter
	meterMu    sync.RWMutex
	counters   = map[string]metric.Int64Counter{}
	histograms = map[string]metric.Float64Histogram{}
	gauges     = map[string]metric.Int64UpDownCounter{}
)

// Tags is a convenience alias to mirror the Python lib's tags keyword.
type Tags map[string]string

func bindMeter(m metric.Meter) {
	meterMu.Lock()
	boundMeter = m
	meterMu.Unlock()
}

func meter() metric.Meter {
	meterMu.RLock()
	defer meterMu.RUnlock()
	return boundMeter
}

func tagsToAttrs(tags Tags) []attribute.KeyValue {
	if len(tags) == 0 {
		return nil
	}
	out := make([]attribute.KeyValue, 0, len(tags))
	for k, v := range tags {
		out = append(out, attribute.String(k, v))
	}
	return out
}

// Counter increments the counter named name by 1. First call registers it.
// Returns nil error on success or before Setup() is called (silent no-op).
func Counter(name string, tags Tags) error {
	return CounterAdd(name, 1, tags)
}

// CounterAdd increments the counter named name by delta.
func CounterAdd(name string, delta int64, tags Tags) error {
	m := meter()
	if m == nil {
		return nil
	}
	if err := checkName(name, "_total"); err != nil {
		return err
	}
	meterMu.Lock()
	c, ok := counters[name]
	if !ok {
		var err error
		c, err = m.Int64Counter(name, metric.WithDescription(name))
		if err != nil {
			meterMu.Unlock()
			return err
		}
		counters[name] = c
	}
	meterMu.Unlock()
	c.Add(context.Background(), delta, metric.WithAttributes(tagsToAttrs(tags)...))
	return nil
}

// Histogram records value into the histogram named name. First call registers it.
func Histogram(name string, value float64, tags Tags) error {
	m := meter()
	if m == nil {
		return nil
	}
	if err := checkName(name, "_seconds", "_bytes"); err != nil {
		return err
	}
	meterMu.Lock()
	h, ok := histograms[name]
	if !ok {
		unit := "s"
		if hasSuffix(name, "_bytes") {
			unit = "By"
		}
		var err error
		h, err = m.Float64Histogram(name, metric.WithDescription(name), metric.WithUnit(unit))
		if err != nil {
			meterMu.Unlock()
			return err
		}
		histograms[name] = h
	}
	meterMu.Unlock()
	h.Record(context.Background(), value, metric.WithAttributes(tagsToAttrs(tags)...))
	return nil
}

// Gauge adjusts the up/down counter named name by delta.
func Gauge(name string, delta int64, tags Tags) error {
	m := meter()
	if m == nil {
		return nil
	}
	if err := checkName(name, "_count"); err != nil {
		return err
	}
	meterMu.Lock()
	g, ok := gauges[name]
	if !ok {
		var err error
		g, err = m.Int64UpDownCounter(name, metric.WithDescription(name))
		if err != nil {
			meterMu.Unlock()
			return err
		}
		gauges[name] = g
	}
	meterMu.Unlock()
	g.Add(context.Background(), delta, metric.WithAttributes(tagsToAttrs(tags)...))
	return nil
}

func checkName(name string, allowedSuffixes ...string) error {
	if !nameRE.MatchString(name) {
		return fmt.Errorf("metric name %q violates convention %s (see conventions/metrics.md)",
			name, nameRE.String())
	}
	for _, sfx := range allowedSuffixes {
		if hasSuffix(name, sfx) {
			return nil
		}
	}
	return fmt.Errorf("metric name %q must end with one of %v", name, allowedSuffixes)
}

func hasSuffix(s, sfx string) bool {
	return len(s) >= len(sfx) && s[len(s)-len(sfx):] == sfx
}
