package nrouter

import (
	"strings"
	"testing"
)

func TestRedactKeysMasksBearerAndJWTIdempotently(t *testing.T) {
	jwt := "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
	raw := "Authorization: Bearer abcDEF_123.456~+/== " +
		"alt=bearer lowercase_token_99 " +
		"jwt=" + jwt + " " +
		"key=sk-nrouter-SECRET123456 " +
		"upstream=sk-UPSTREAM987654"

	redacted := RedactKeys(raw)
	for _, secret := range []string{
		"abcDEF_123",
		"lowercase_token_99",
		"eyJhbGciOi",
		"SECRET123456",
		"UPSTREAM987654",
	} {
		if strings.Contains(redacted, secret) {
			t.Fatalf("RedactKeys leaked %q in %q", secret, redacted)
		}
	}

	for _, want := range []string{
		"Authorization: Bearer [REDACTED]",
		"alt=Bearer [REDACTED]",
		"jwt=[REDACTED_JWT]",
		"key=sk-nrouter-***",
		"upstream=sk-***",
	} {
		if !strings.Contains(redacted, want) {
			t.Fatalf("RedactKeys missing %q in %q", want, redacted)
		}
	}

	if again := RedactKeys(redacted); again != redacted {
		t.Fatalf("RedactKeys is not idempotent: %q != %q", again, redacted)
	}

	err := &Error{
		Kind:    KindAuthentication,
		Status:  401,
		Message: raw,
	}
	if strings.Contains(err.Error(), "eyJhbGciOi") || strings.Contains(err.Error(), "abcDEF_123") {
		t.Fatalf("Error.Error() leaked secret: %s", err.Error())
	}
	if strings.Contains(FormatError(err), "eyJhbGciOi") || strings.Contains(FormatError(err), "abcDEF_123") {
		t.Fatalf("FormatError leaked secret: %s", FormatError(err))
	}
}

func TestGuardrailStatusClosedSevenTokensAndErrors(t *testing.T) {
	wantTokens := []string{
		GuardrailStatusNone,
		GuardrailStatusMonitor,
		GuardrailStatusRedacted,
		GuardrailStatusPass,
		GuardrailStatusPartial,
		GuardrailStatusBlocked,
		GuardrailStatusUnavailable,
	}
	if len(GuardrailStatusValues) != 7 {
		t.Fatalf("expected 7 GuardrailStatusValues, got %d", len(GuardrailStatusValues))
	}
	for i, token := range wantTokens {
		if GuardrailStatusValues[i] != token {
			t.Fatalf("GuardrailStatusValues[%d] = %q, want %q", i, GuardrailStatusValues[i], token)
		}
		meta := MetaFromLookup(func(name string) string {
			if name == "x-nr-guardrails" {
				return token
			}
			return ""
		})
		if meta.Guardrails != token {
			t.Fatalf("Meta.Guardrails = %q, want %q", meta.Guardrails, token)
		}
	}
	if empty := MetaFromLookup(func(string) string { return "" }); empty.Guardrails != "" {
		t.Fatalf("absent x-nr-guardrails must be empty, got %q", empty.Guardrails)
	}

	if got := classify("guardrail_not_found", "guardrail \"missing\" is not owned by this organization", 400); got != KindRequest {
		t.Fatalf("guardrail_not_found classified as %q, want %q", got, KindRequest)
	}
	if got := classify("guardrail_misconfigured", "guardrail rule is misconfigured", 422); got != KindRequest {
		t.Fatalf("guardrail_misconfigured classified as %q, want %q", got, KindRequest)
	}
	if got := classify("guardrail_blocked", "blocked", 400); got != KindGuardrailBlocked {
		t.Fatalf("guardrail_blocked classified as %q, want %q", got, KindGuardrailBlocked)
	}
	if got := classify("service_unavailable", "guardrail check unavailable", 503); got != KindService {
		t.Fatalf("service_unavailable classified as %q, want %q", got, KindService)
	}
	unavailErr := &Error{
		Kind:       KindService,
		Code:       "service_unavailable",
		Status:     503,
		Guardrails: GuardrailStatusUnavailable,
		Message:    "guardrail check unavailable",
	}
	if !unavailErr.IsRetryable() {
		t.Fatalf("503 service_unavailable with x-nr-guardrails: unavailable must be retryable")
	}
}

func TestCompressionStatusClosedFourTokens(t *testing.T) {
	wantTokens := []string{"applied", "not_requested", "off", "skipped"}
	if len(CompressionStatusValues) != len(wantTokens) {
		t.Fatalf("expected 4 CompressionStatusValues, got %d", len(CompressionStatusValues))
	}
	if CompressionStatusApplied != "applied" ||
		CompressionStatusNotRequested != "not_requested" ||
		CompressionStatusOff != "off" ||
		CompressionStatusSkipped != "skipped" {
		t.Fatalf("CompressionStatus constants drifted from spec tokens")
	}
	for i, token := range wantTokens {
		if CompressionStatusValues[i] != token {
			t.Fatalf("CompressionStatusValues[%d] = %q, want %q", i, CompressionStatusValues[i], token)
		}
		meta := MetaFromLookup(func(name string) string {
			if name == "x-nr-compression" {
				return token
			}
			return ""
		})
		if meta.Compression != token {
			t.Fatalf("Meta.Compression = %q, want %q", meta.Compression, token)
		}
		parsed, ok := ParseCompressionStatus(meta.Compression)
		if !ok || parsed != token {
			t.Fatalf("ParseCompressionStatus(%q) = (%q, %v), want (%q, true)", token, parsed, ok, token)
		}
	}
	if _, ok := ParseCompressionStatus("Applied"); ok {
		t.Fatalf("ParseCompressionStatus must be case-sensitive")
	}
	if _, ok := ParseCompressionStatus("unknown"); ok {
		t.Fatalf("ParseCompressionStatus must reject unknown tokens")
	}
	if empty := MetaFromLookup(func(string) string { return "" }); empty.Compression != "" {
		t.Fatalf("absent x-nr-compression must be empty, got %q", empty.Compression)
	}
}
