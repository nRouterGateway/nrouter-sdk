package nrouter

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestOpenHostRegexAcceptsGoogleAndFutureHosts(t *testing.T) {
	for _, host := range []string{"google", "azure", "deepinfra", "future-host_2"} {
		got, err := FormatHost(host)
		if err != nil || got != host {
			t.Fatalf("FormatHost(%q) = (%q, %v); want (%q, nil)", host, got, err, host)
		}
		extra, err := BuildExtraBody(FeatureOptions{Host: host})
		if err != nil || extra["nrouter_host"] != host {
			t.Fatalf("BuildExtraBody(Host:%q) = (%v, %v)", host, extra, err)
		}
	}

	for _, bad := range []string{"", "Google", " google", "google\r\n", "google\n", "-google", "_google", "google/v1", "go ogle"} {
		if _, err := FormatHost(bad); err == nil {
			t.Fatalf("FormatHost(%q) succeeded; expected error", bad)
		}
		if bad != "" {
			if _, err := New("sk-nrouter-test1234", WithHost(bad)); err == nil {
				t.Fatalf("WithHost(%q) succeeded; expected error", bad)
			}
		}
	}
}

func TestResponseMetaParsesXNrHostAndForwardsRequestHost(t *testing.T) {
	var seenHost string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seenHost = r.Header.Get("x-nr-host")
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("x-nr-request-id", "req_host_go_1")
		w.Header().Set("x-nr-model", "google/gemini-2.5-flash")
		w.Header().Set("x-nr-host", "google")
		w.Header().Set("x-nr-cost-status", "byok")
		w.Header().Set("x-nr-funding-source", "byok")
		_ = json.NewEncoder(w).Encode(map[string]any{"id": "chatcmpl_1", "choices": []any{}})
	}))
	defer srv.Close()

	c, err := New("sk-nrouter-test1234", WithBaseURL(srv.URL), WithHost("google"))
	if err != nil {
		t.Fatalf("New with google host failed: %v", err)
	}
	res, err := c.ChatCompletions(context.Background(), map[string]any{
		"model":        "google/gemini-2.5-flash",
		"messages":     []map[string]string{{"role": "user", "content": "hi"}},
		"nrouter_host": "google",
	})
	if err != nil {
		t.Fatalf("ChatCompletions failed: %v", err)
	}
	if seenHost != "google" {
		t.Fatalf("expected x-nr-host request header 'google', got %q", seenHost)
	}
	if res.Meta.Host != "google" {
		t.Fatalf("expected res.Meta.Host == 'google', got %q", res.Meta.Host)
	}
	if empty := MetaFromLookup(func(string) string { return "" }); empty.Host != "" {
		t.Fatalf("expected empty Host when absent, got %q", empty.Host)
	}
}

func TestRedactKeysMasksMetaLLMKeysIdempotently(t *testing.T) {
	metaKey := "LLM|1234567890123456|AbCdEfGhIjKlMnOpQrStUvWxYz"
	raw := "meta=" + metaKey + " auth=Bearer " + metaKey + " key=sk-nrouter-SECRET123456"
	redacted := RedactKeys(raw)
	for _, secret := range []string{"1234567890123456", "AbCdEfGhIjKlMnOpQrStUvWxYz", "SECRET123456"} {
		if strings.Contains(redacted, secret) {
			t.Fatalf("RedactKeys leaked %q in %q", secret, redacted)
		}
	}
	if !strings.Contains(redacted, "meta=LLM|***") {
		t.Fatalf("expected meta=LLM|*** in %q", redacted)
	}
	if again := RedactKeys(redacted); again != redacted {
		t.Fatalf("RedactKeys not idempotent: %q != %q", again, redacted)
	}
}
