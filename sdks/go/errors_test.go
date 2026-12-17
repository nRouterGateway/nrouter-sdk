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
