package observability

import "testing"

func TestCounterRequiresTotal(t *testing.T) {
	bindMeter(nil) // ensure no-op path; we test name validation pre-meter
	// counter check runs even when meter is nil for unit-test purposes only
	// when meter() returns nil, helpers exit early — so for validation we
	// call the lower-level check directly:
	if err := checkName("foo_seconds", "_total"); err == nil {
		t.Fatal("expected counter name validation to reject _seconds suffix")
	}
}

func TestHistogramRequiresSecondsOrBytes(t *testing.T) {
	if err := checkName("foo_total", "_seconds", "_bytes"); err == nil {
		t.Fatal("expected histogram name validation to reject _total suffix")
	}
}

func TestGaugeRequiresCount(t *testing.T) {
	if err := checkName("foo_total", "_count"); err == nil {
		t.Fatal("expected gauge name validation to reject _total suffix")
	}
}

func TestRegexRejectsUppercase(t *testing.T) {
	if err := checkName("FooTotal", "_total"); err == nil {
		t.Fatal("expected regex to reject uppercase")
	}
}

func TestRegexAcceptsValid(t *testing.T) {
	if err := checkName("ramayanam_slokas_searched_total", "_total"); err != nil {
		t.Fatalf("expected valid name to pass, got %v", err)
	}
}
