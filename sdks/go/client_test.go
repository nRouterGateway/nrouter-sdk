package nrouter

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

const testKey = KeyPrefix + "test0000000000000abcd"

func newTestClient(t *testing.T, handler http.HandlerFunc) *Client {
	t.Helper()
	srv := httptest.NewServer(handler)
	t.Cleanup(srv.Close)
	c, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(srv.Client()))
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	return c
}

func jsonHandler(status int, headers map[string]string, body any) http.HandlerFunc {
	return func(w http.ResponseWriter, _ *http.Request) {
		for k, v := range headers {
			w.Header().Set(k, v)
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(status)
		_ = json.NewEncoder(w).Encode(body)
	}
}

// --- the connection contract ------------------------------------------------

func TestResolveAPIKey(t *testing.T) {
	t.Run("explicit wins", func(t *testing.T) {
		t.Setenv(EnvKey, KeyPrefix+"from-env")
		got, err := ResolveAPIKey(testKey)
		if err != nil || got != testKey {
			t.Fatalf("got %q, %v; want the explicit key", got, err)
		}
	})
	t.Run("falls back to the environment", func(t *testing.T) {
		t.Setenv(EnvKey, testKey)
		got, err := ResolveAPIKey("")
		if err != nil || got != testKey {
			t.Fatalf("got %q, %v; want the env key", got, err)
		}
	})
	t.Run("missing key is a configuration error, not transport", func(t *testing.T) {
		t.Setenv(EnvKey, "")
		_, err := ResolveAPIKey("")
		var e *Error
		if !errors.As(err, &e) || e.Kind != KindConfiguration {
			t.Fatalf("got %#v; want a KindConfiguration error", err)
		}
		if e.IsRetryable() {
			t.Fatal("a missing key is PERMANENT; retrying can never succeed")
		}
		if !strings.Contains(e.Message, EnvKey) {
			t.Fatalf("the error should name %s; got %q", EnvKey, e.Message)
		}
	})
	t.Run("a foreign key is refused locally, before any request", func(t *testing.T) {
		_, err := ResolveAPIKey("sk-proj-anopenaikey")
		var e *Error
		if !errors.As(err, &e) || e.Kind != KindConfiguration {
			t.Fatalf("got %#v; want a KindConfiguration error", err)
		}
		if !strings.Contains(e.Message, KeyPrefix) {
			t.Fatalf("the error should name the required prefix; got %q", e.Message)
		}
	})
}

func TestDefaultBaseURLIsTheGateway(t *testing.T) {
	if DefaultBaseURL != "https://api.nrouter.ai/v1" {
		t.Fatalf("base URL drifted: %q", DefaultBaseURL)
	}
	c, err := New(testKey)
	if err != nil {
		t.Fatal(err)
	}
	if c.BaseURL() != DefaultBaseURL {
		t.Fatalf("client base URL %q", c.BaseURL())
	}
}

func TestChatCompletionsStreamYieldsIncrementalTextAndMetadata(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/chat/completions" {
			t.Fatalf("path = %q", r.URL.Path)
		}
		var body map[string]any
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Fatalf("decode request: %v", err)
		}
		if body["stream"] != true {
			t.Fatalf("named streaming helper must force stream=true; got %#v", body)
		}
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("x-nr-request-id", "req_stream")
		w.WriteHeader(http.StatusOK)
		_, _ = fmt.Fprint(w, "data: {\"choices\":[{\"delta\":{\"content\":\"hel\"}}]}\n\n")
		_, _ = fmt.Fprint(w, "data: {\"choices\":[{\"delta\":{\"content\":\"lo\"}}]}\n\n")
		_, _ = fmt.Fprint(w, "data: [DONE]\n\n")
	})

	stream, err := c.ChatCompletionsStream(context.Background(), map[string]any{"model": "m"})
	if err != nil {
		t.Fatal(err)
	}
	defer stream.Close()
	if stream.Meta.RequestID != "req_stream" {
		t.Fatalf("metadata must be available before iteration; got %#v", stream.Meta)
	}
	var text strings.Builder
	for stream.Next() {
		text.WriteString(stream.Chunk().Delta)
	}
	if err := stream.Err(); err != nil {
		t.Fatal(err)
	}
	if text.String() != "hello" {
		t.Fatalf("streamed text = %q", text.String())
	}
}

func TestMessagesStreamUnderstandsAnthropicFramesAndTerminator(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/messages" {
			t.Fatalf("path = %q", r.URL.Path)
		}
		w.Header().Set("Content-Type", "text/event-stream")
		_, _ = fmt.Fprint(w, "event: content_block_delta\ndata: {\"type\":\"content_block_delta\",\"delta\":{\"type\":\"text_delta\",\"text\":\"Claude\"}}\n\n")
		_, _ = fmt.Fprint(w, "event: message_stop\ndata: {\"type\":\"message_stop\"}\n\n")
	})

	stream, err := c.MessagesStream(context.Background(), map[string]any{"model": "claude"})
	if err != nil {
		t.Fatal(err)
	}
	defer stream.Close()
	if !stream.Next() || stream.Chunk().Delta != "Claude" {
		t.Fatalf("first chunk = %#v, err = %v", stream.Chunk(), stream.Err())
	}
	if stream.Next() {
		t.Fatal("message_stop is terminal, not a content chunk")
	}
	if err := stream.Err(); err != nil {
		t.Fatal(err)
	}
}

// covers: SDK-10, SDK-12
func TestStreamTurnsGuardrailErrorEventIntoTypedFailure(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("x-nr-request-id", "req_blocked")
		_, _ = fmt.Fprint(w, "event: error\ndata: {\"error\":{\"type\":\"guardrail_blocked\",\"message\":\"the response was withheld by an output guardrail\"}}\n\n")
	})

	stream, err := c.MessagesStream(context.Background(), map[string]any{"model": "claude"})
	if err != nil {
		t.Fatal(err)
	}
	defer stream.Close()
	if stream.Next() {
		t.Fatal("an error frame must never be yielded as a successful chunk")
	}
	if !errors.Is(stream.Err(), ErrGuardrailBlocked) {
		t.Fatalf("got %v; want ErrGuardrailBlocked", stream.Err())
	}
	var e *Error
	if !errors.As(stream.Err(), &e) || e.RequestID != "req_blocked" || e.Code != "guardrail_blocked" {
		t.Fatalf("typed stream error lost response context: %#v", stream.Err())
	}
}

// covers: SDK-12 — a stream error frame that names guardrail_misconfigured only
// in `type` (no `code`) keeps the code and types as a non-retryable request
// error, never a guardrail block or a generic failure.
func TestStreamTypeOnlyGuardrailMisconfiguredFrameIsARequestError(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("x-nr-request-id", "req_misconfigured")
		_, _ = fmt.Fprint(w, "event: error\ndata: {\"error\":{\"type\":\"guardrail_misconfigured\",\"message\":\"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard\"}}\n\n")
	})

	stream, err := c.ChatCompletionsStream(context.Background(), map[string]any{"model": "nrouter/auto"})
	if err != nil {
		t.Fatal(err)
	}
	defer stream.Close()
	if stream.Next() {
		t.Fatal("an error frame must never be yielded as a successful chunk")
	}
	var e *Error
	if !errors.As(stream.Err(), &e) {
		t.Fatalf("expected *Error, got %T (%v)", stream.Err(), stream.Err())
	}
	if e.Kind != KindRequest || e.Code != "guardrail_misconfigured" || e.RequestID != "req_misconfigured" || e.IsRetryable() {
		t.Fatalf("got kind=%v code=%q request_id=%q retryable=%v; want non-retryable KindRequest guardrail_misconfigured", e.Kind, e.Code, e.RequestID, e.IsRetryable())
	}
}

// A stream error frame that names a key default-host refusal only in `type`
// (no `code`) keeps the code and the base kind.
func TestStreamTypeOnlyKeyHostFrameKeepsTheCode(t *testing.T) {
	for _, code := range []string{"model_not_on_key_host", "host_not_allowed_for_key"} {
		t.Run(code, func(t *testing.T) {
			c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/event-stream")
				_, _ = fmt.Fprintf(w, "event: error\ndata: {\"error\":{\"type\":%q,\"message\":\"refused by the key's host policy\"}}\n\n", code)
			})
			stream, err := c.ChatCompletionsStream(context.Background(), map[string]any{"model": "gpt-4"})
			if stream != nil {
				defer stream.Close()
				if stream.Next() {
					t.Fatal("an error frame must never be yielded as a successful chunk")
				}
				err = stream.Err()
			}
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("expected *Error, got %T (%v)", err, err)
			}
			if e.Kind != KindOther || e.Code != code || e.IsRetryable() {
				t.Fatalf("got kind=%v code=%q retryable=%v; want non-retryable KindOther %s", e.Kind, e.Code, e.IsRetryable(), code)
			}
		})
	}
}

// A stream error frame that names a regional refusal only in `type` (no `code`)
// keeps the code and types as the non-retryable region kind: knownErrorCode
// must list all four, or the frame falls to KindOther with an empty code.
func TestStreamTypeOnlyRegionFramesKeepTheirKind(t *testing.T) {
	for _, code := range []string{
		"model_unavailable_in_region", "model_unavailable_for_organization",
		"organization_details_required", "nrouter_unavailable_in_region",
	} {
		t.Run(code, func(t *testing.T) {
			c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "text/event-stream")
				w.Header().Set("x-nr-request-id", "req_region_stream")
				_, _ = fmt.Fprintf(w, "event: error\ndata: {\"error\":{\"type\":%q,\"message\":\"not available here\"}}\n\n", code)
			})
			stream, err := c.ChatCompletionsStream(context.Background(), map[string]any{"model": "gpt-4"})
			if err != nil {
				t.Fatal(err)
			}
			defer stream.Close()
			if stream.Next() {
				t.Fatal("an error frame must never be yielded as a successful chunk")
			}
			var e *Error
			if !errors.As(stream.Err(), &e) || !errors.Is(stream.Err(), ErrRegionUnavailable) {
				t.Fatalf("got %#v; want ErrRegionUnavailable", stream.Err())
			}
			if e.Kind != KindRegionUnavailable || e.Code != code || e.RequestID != "req_region_stream" || e.IsRetryable() {
				t.Fatalf("got kind=%v code=%q request_id=%q retryable=%v", e.Kind, e.Code, e.RequestID, e.IsRetryable())
			}
		})
	}
}

func TestStreamHandlesKeepalivesCrBoundariesAndTrailingEvent(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("x-nr-request-id", "req_robust")
		_, _ = fmt.Fprint(w, ": keep-alive\r\rdata: ping\r\rdata: {\"choices\":[{\"delta\":{\"content\":\"  def foo():\"}}]}\n\ndata: [DONE]")
	})

	stream, err := c.ChatCompletionsStream(context.Background(), map[string]any{"model": "gpt-4"})
	if err != nil {
		t.Fatal(err)
	}
	defer stream.Close()
	if !stream.Next() || stream.Chunk().Delta != "  def foo():" {
		t.Fatalf("first chunk = %#v, err = %v", stream.Chunk(), stream.Err())
	}
	if stream.Next() {
		t.Fatal("[DONE] is terminal")
	}
	if err := stream.Err(); err != nil {
		t.Fatal(err)
	}
}

// A single %+v in a caller's log must not print the key. Go's fmt reflects
// over unexported fields, so this holds only because String/GoString exist.
func TestClientNeverPrintsTheKey(t *testing.T) {
	c, err := New(testKey)
	if err != nil {
		t.Fatal(err)
	}
	for _, format := range []string{"%v", "%s", "%+v", "%#v"} {
		rendered := fmt.Sprintf(format, c)
		if strings.Contains(rendered, testKey) {
			t.Fatalf("%s leaked the api key: %s", format, rendered)
		}
		if !strings.Contains(rendered, "abcd") {
			t.Fatalf("%s should keep the last four to tell keys apart: %s", format, rendered)
		}
	}
}

func TestRequestCarriesBearerAuthAndPath(t *testing.T) {
	var seenAuth, seenPath string
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		seenAuth = r.Header.Get("Authorization")
		seenPath = r.URL.Path
		jsonHandler(200, nil, map[string]any{"ok": true})(w, r)
	})
	if _, err := c.ChatCompletions(context.Background(), map[string]any{"model": "m"}); err != nil {
		t.Fatal(err)
	}
	if seenAuth != "Bearer "+testKey {
		t.Fatalf("Authorization header was %q", seenAuth)
	}
	if seenPath != "/chat/completions" {
		t.Fatalf("path was %q", seenPath)
	}
}

// --- metadata ---------------------------------------------------------------

func TestEveryDeclaredHeaderIsRead(t *testing.T) {
	headers := map[string]string{
		"x-nr-request-id":         "nrouter-abc123",
		"x-nr-latency-ms":         "318",
		"x-nr-trace-id":           "4bf92f3577b34da6a3ce929d0e0e4736",
		"x-nr-request-cost":       "0.00347",
		"x-nr-cost-status":        "exact",
		"x-nr-model":              "claude-sonnet-4-5",
		"x-nr-host":               "azure",
		"x-nr-input-tokens":       "42",
		"x-nr-output-tokens":      "18",
		"x-nr-total-tokens":       "60",
		"x-nr-cache-read-tokens":  "7",
		"x-nr-cache-write-tokens": "3",
		"x-nr-limit-source":       "key",
		"x-nr-auth-reason":        "unauthorized",
		"x-nr-response-cache":     "hit",
		"x-nr-response-cache-age": "12",
		"x-nr-budget-warning":     "org soft_budget 80.00/100.00",
		"x-nr-guardrails":         "pass",
		"x-nr-funding-source":     "allowance",
		"x-nr-byok-fallback":      "plan_inactive",
		"x-nr-pot-fallback":       "pot_empty",
		"x-nr-allowance-reset":    "86400",
		"x-nr-compression":        "applied",
		"x-nr-routing":            "fallback:1",
		"x-nr-attempts":           "2",
		"x-nr-intent":             "chitchat",
		"x-nr-model-deprecated":   "true",
		"x-nr-deprecation-notice": "retiring",
	}
	if len(headers) != len(HeaderNames) {
		t.Fatalf("this test covers %d headers, HeaderNames declares %d", len(headers), len(HeaderNames))
	}
	for _, name := range HeaderNames {
		if _, ok := headers[name]; !ok {
			t.Fatalf("HeaderNames declares %q but this test never sends it", name)
		}
	}

	c := newTestClient(t, jsonHandler(200, headers, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	m := res.Meta
	if m.RequestID != "nrouter-abc123" || m.CostStatus != "exact" || m.Model != "claude-sonnet-4-5" {
		t.Fatalf("string headers not parsed: %+v", m)
	}
	if m.TraceID != "4bf92f3577b34da6a3ce929d0e0e4736" {
		t.Fatalf("trace id not parsed: %q", m.TraceID)
	}
	if m.LatencyMs == nil || *m.LatencyMs != 318 {
		t.Fatalf("latency not parsed: %v", m.LatencyMs)
	}
	if m.Cost == nil || *m.Cost != 0.00347 {
		t.Fatalf("cost not parsed: %v", m.Cost)
	}
	for name, got := range map[string]*uint64{
		"input": m.InputTokens, "output": m.OutputTokens, "total": m.TotalTokens,
		"cacheRead": m.CacheReadTokens, "cacheWrite": m.CacheWriteTokens,
		"cacheAge": m.ResponseCacheAge,
		"attempts": m.Attempts,
	} {
		if got == nil {
			t.Fatalf("%s header not parsed", name)
		}
	}
	if m.LimitSource != "key" || m.AuthReason != "unauthorized" || m.ResponseCache != "hit" || m.BudgetWarning != "org soft_budget 80.00/100.00" || m.Guardrails != "pass" {
		t.Fatalf("classification headers not parsed: %+v", m)
	}
	if m.FundingSource != "allowance" || m.AllowanceReset == nil || *m.AllowanceReset != 86400 {
		t.Fatalf("funding headers not parsed: %+v", m)
	}
	if m.ByokFallback != "plan_inactive" {
		t.Fatalf("byok fallback header not parsed: %q", m.ByokFallback)
	}
	if m.PotFallback != "pot_empty" {
		t.Fatalf("pot fallback header not parsed: %q", m.PotFallback)
	}
	if m.Compression != "applied" || m.Routing != "fallback:1" || m.Intent != "chitchat" {
		t.Fatalf("compression/routing/intent headers not parsed: %+v", m)
	}
	if !m.IsPriced() {
		t.Fatal("an exact cost should report IsPriced")
	}
}

// The single most important behaviour in this SDK: unpriced is not free.
func TestUnpricedIsNilNotZero(t *testing.T) {
	c := newTestClient(t, jsonHandler(200, map[string]string{
		"x-nr-request-id":  "nrouter-abc123",
		"x-nr-cost-status": "unpriced",
	}, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if res.Meta.Cost != nil {
		t.Fatalf("an absent x-nr-request-cost must stay nil, got %v", *res.Meta.Cost)
	}
	if res.Meta.IsPriced() {
		t.Fatal("unpriced must never report as priced")
	}
}

func TestOptionalGatewayHeadersAbsent(t *testing.T) {
	c := newTestClient(t, jsonHandler(200, map[string]string{
		"x-nr-request-id": "nrouter-abc123",
	}, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if res.Meta.Compression != "" {
		t.Fatalf("absent x-nr-compression must be empty, got %q", res.Meta.Compression)
	}
	if res.Meta.Routing != "" {
		t.Fatalf("absent x-nr-routing must be empty, got %q", res.Meta.Routing)
	}
	if res.Meta.Attempts != nil {
		t.Fatalf("absent x-nr-attempts must be nil, got %v", res.Meta.Attempts)
	}
}

func TestUnparseableNumericHeaderIsNilNotZero(t *testing.T) {
	c := newTestClient(t, jsonHandler(200, map[string]string{
		"x-nr-input-tokens": "not-a-number",
		"x-nr-request-cost": "also-not",
		"x-nr-attempts":     "not-a-number",
		// The gateway sends WHOLE milliseconds, so a fractional value is a
		// mangled header, not a latency a caller should chart.
		"x-nr-latency-ms": "4.5",
	}, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if res.Meta.InputTokens != nil || res.Meta.Cost != nil || res.Meta.Attempts != nil {
		t.Fatal("an unparseable numeric header must be nil, never a zero")
	}
	if res.Meta.LatencyMs != nil {
		t.Fatalf("a fractional x-nr-latency-ms must be nil, got %v", *res.Meta.LatencyMs)
	}
}

// --- the error contract -----------------------------------------------------

func TestEachGatewayCodeMapsToItsKind(t *testing.T) {
	cases := map[string]struct {
		status int
		kind   Kind
	}{
		"invalid_request":      {400, KindRequest},
		"guardrail_blocked":    {400, KindGuardrailBlocked},
		"invalid_api_key":      {401, KindAuthentication},
		"insufficient_credits": {402, KindCredit},
		"model_not_found":      {404, KindNotFound},
		"rate_limit_exceeded":  {429, KindRateLimit},
		"tpm_limit_exceeded":   {429, KindRateLimit},
		"credit_check_failed":  {503, KindService},
		"service_unavailable":  {503, KindService},
	}
	if len(cases) != 9 {
		t.Fatalf("the spec fixes nine error codes; this test covers %d", len(cases))
	}
	for code, want := range cases {
		t.Run(code, func(t *testing.T) {
			c := newTestClient(t, jsonHandler(want.status, nil, map[string]any{
				"error": map[string]any{"code": code, "message": "refused"},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != want.kind {
				t.Fatalf("code %s classified as %s; want %s", code, e.Kind, want.kind)
			}
			if e.Code != code || e.Status != want.status {
				t.Fatalf("code/status not preserved: %+v", e)
			}
		})
	}
}

func TestRepeatedFailureCooldownPreservesCodeSourceAndWait(t *testing.T) {
	const reason = "This request repeatedly failed: use a supported output format."
	for _, code := range []string{"repeated_failed_request", "rate_limit_exceeded"} {
		t.Run(code, func(t *testing.T) {
			limitSource := "repeated_failure"
			if code == "rate_limit_exceeded" {
				limitSource = "key"
			}
			writeRefusal := jsonHandler(http.StatusTooManyRequests, map[string]string{
				"x-nr-limit-source": limitSource,
				"retry-after":       "60",
			}, map[string]any{"error": map[string]any{"code": code, "message": reason}})
			var posts atomic.Int32
			c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
				if r.Method == http.MethodPost {
					posts.Add(1)
				}
				writeRefusal(w, r)
			})
			_, err := c.ChatCompletions(context.Background(), map[string]any{"model": "m"})
			var e *Error
			if !errors.As(err, &e) || e.Kind != KindRateLimit || e.Code != code || e.Status != http.StatusTooManyRequests {
				t.Fatalf("got %v, want a typed 429 %s", err, code)
			}
			if e.LimitSource != limitSource || e.RetryAfter == nil || *e.RetryAfter != 60 {
				t.Fatalf("cooldown headers not preserved: %+v", e)
			}
			if posts.Load() != 1 || e.IsRetryable() != (code == "rate_limit_exceeded") {
				t.Fatalf("got %d POSTs, IsRetryable=%v for %s", posts.Load(), e.IsRetryable(), code)
			}
		})
	}
}

// The 403 model deny-list codes and the two key default-host codes (a key whose
// default host is in "only" mode) have no dedicated kind: the base kind carries
// the code and the status.
func TestModelDenyCodesKeepCodeAndStatus(t *testing.T) {
	for _, code := range []string{"model_denied_by_org", "model_denied_by_team", "model_denied_by_key", "model_not_on_key_host", "host_not_allowed_for_key"} {
		t.Run(code, func(t *testing.T) {
			c := newTestClient(t, jsonHandler(403, nil, map[string]any{
				"error": map[string]any{"code": code, "message": "model denied"},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != KindOther || e.Code != code || e.Status != 403 {
				t.Fatalf("code/status/kind not preserved: %+v", e)
			}
		})
	}
}

// The four 403 codes about where a model, or nRouter itself, may be used, from the
// recorded answers every SDK shares.
func TestRegionRefusalsHaveTheirOwnKind(t *testing.T) {
	raw, err := os.ReadFile("../../conformance/fixtures/region-refusals.json")
	if err != nil {
		t.Skip("shared fixture is not part of the published module")
	}
	var fixture struct {
		Refusals []struct {
			Status  int               `json:"status"`
			Headers map[string]string `json:"headers"`
			Body    map[string]any    `json:"body"`
		} `json:"refusals"`
	}
	if err := json.Unmarshal(raw, &fixture); err != nil || len(fixture.Refusals) != 4 {
		t.Fatalf("fixture: %v, %d refusals", err, len(fixture.Refusals))
	}
	for _, r := range fixture.Refusals {
		code := r.Headers["x-nr-auth-reason"]
		t.Run(code, func(t *testing.T) {
			_, err := newTestClient(t, jsonHandler(r.Status, r.Headers, r.Body)).Models(context.Background())
			var e *Error
			if !errors.As(err, &e) || !errors.Is(err, ErrRegionUnavailable) {
				t.Fatalf("got %#v; want ErrRegionUnavailable", err)
			}
			if e.Code != code || e.Status != 403 || e.AuthReason != code || e.IsRetryable() {
				t.Fatalf("code, status, reason or retry not preserved: %+v", e)
			}
		})
	}
}

// Promotional and hackathon pot refusals. An unrecognized code returns
// KindOther, so a missing mapping is a wrong kind here, not just a missing name.
func TestPromoAndHackRouteCodesMapToTheirKinds(t *testing.T) {
	cases := map[string]struct {
		status int
		kind   Kind
	}{
		"insufficient_promo_credit":     {402, KindCredit},
		"insufficient_hack_credit":      {402, KindCredit},
		"pot_spend_limit_exceeded":      {429, KindRateLimit},
		"pot_route_feature_unsupported": {400, KindRequest},
		"budget_exceeded":               {402, KindBudgetExceeded},
	}
	for code, want := range cases {
		t.Run(code, func(t *testing.T) {
			hdrs := map[string]string{}
			if code == "pot_spend_limit_exceeded" {
				hdrs["x-nr-limit-source"] = "pot_window"
				hdrs["retry-after"] = "60"
			}
			c := newTestClient(t, jsonHandler(want.status, hdrs, map[string]any{
				"error": map[string]any{"code": code, "message": "refused"},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != want.kind || e.Code != code || e.Status != want.status {
				t.Fatalf("code %s: kind/code/status not preserved: %+v", code, e)
			}
			if code == "pot_spend_limit_exceeded" && e.LimitSource != "pot_window" {
				t.Fatalf("pot_spend_limit_exceeded: LimitSource = %q; want %q", e.LimitSource, "pot_window")
			}
		})
	}
}

func TestBudgetExceeded402EnvelopeParsesAsKindBudgetExceeded(t *testing.T) {
	c := newTestClient(t, jsonHandler(402, map[string]string{
		"x-nr-request-id":   "req-budget-402",
		"x-nr-limit-source": "budget",
	}, map[string]any{
		"error": map[string]any{
			"message": "Key budget exceeded",
			"type":    "budget_exceeded",
			"code":    "budget_exceeded",
		},
	}))
	_, err := c.Models(context.Background())
	if !errors.Is(err, ErrBudgetExceeded) {
		t.Fatalf("got %#v; want ErrBudgetExceeded", err)
	}
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v; want *Error", err)
	}
	if e.Kind != KindBudgetExceeded || e.Code != "budget_exceeded" || e.Status != 402 || e.LimitSource != "budget" || e.IsRetryable() {
		t.Fatalf("unexpected budget_exceeded error fields: %+v", e)
	}
}

func TestByokCodesMapToTheirKinds(t *testing.T) {
	cases := map[string]struct {
		status int
		kind   Kind
	}{
		"byok_plan_required":          {402, KindCredit},
		"card_required":               {402, KindCredit},
		"byok_fair_use_exceeded":      {429, KindRateLimit},
		"byok_credential_rejected":    {401, KindAuthentication},
		"byok_credential_unavailable": {409, KindOther},
		"rate_limit_unavailable":      {503, KindService},
	}
	for code, want := range cases {
		t.Run(code, func(t *testing.T) {
			headers := map[string]string{"x-nr-request-id": "req-byok"}
			if code == "byok_fair_use_exceeded" {
				headers["x-nr-limit-source"] = "byok_fair_use"
			}
			c := newTestClient(t, jsonHandler(want.status, headers, map[string]any{
				"error": map[string]any{"code": code, "message": "refused"},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != want.kind || e.Code != code || e.Status != want.status {
				t.Fatalf("code %s: kind/code/status not preserved: %+v", code, e)
			}
			if code == "rate_limit_unavailable" {
				if !errors.Is(err, ErrService) || !e.IsRetryable() || e.LimitSource != "" {
					t.Fatalf("rate_limit_unavailable must be retryable ErrService with empty LimitSource: %+v", e)
				}
			}
		})
	}
}

func TestWafCodesMapToKindRequest(t *testing.T) {
	cases := map[string]int{
		"waf_method_not_allowed":     405,
		"waf_uri_too_long":           414,
		"waf_malformed_path":         400,
		"waf_malformed_headers":      400,
		"waf_ambiguous_length":       400,
		"waf_headers_too_large":      431,
		"waf_unsupported_media_type": 415,
		"waf_body_too_large":         413,
		"waf_body_too_complex":       400,
		"waf_body_read_timeout":      408,
	}
	for code, status := range cases {
		t.Run(code, func(t *testing.T) {
			c := newTestClient(t, jsonHandler(status, nil, map[string]any{
				"error": map[string]any{"code": code, "type": "invalid_request_error", "message": "edge refusal"},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != KindRequest || e.Code != code || e.Status != status || !errors.Is(err, ErrRequest) {
				t.Fatalf("code %s: expected KindRequest with status %d, got %+v", code, status, e)
			}
		})
	}
}

// The gateway's MAIN error path sends {"error":{"type","message"}} with no
// code at all, so status dispatch is the ordinary route, not a fallback.
func TestCodelessResponsesAreClassifiedByStatusAndMessage(t *testing.T) {
	cases := []struct {
		name    string
		status  int
		message string
		want    Kind
	}{
		{"400 default", 400, "malformed body", KindRequest},
		{"400 guardrail", 400, "Guardrail rule denied this request", KindGuardrailBlocked},
		{"401", 401, "unauthorized", KindAuthentication},
		{"402 shortfall", 402, "insufficient credit balance", KindCredit},
		{"402 budget", 402, "budget exceeded for this team", KindBudgetExceeded},
		{"404 model", 404, "model gpt-9 not found", KindNotFound},
		{"404 other", 404, "video job not found", KindOther},
		{"429", 429, "slow down", KindRateLimit},
		{"503", 503, "upstream unavailable", KindService},
		{"418 unknown", 418, "teapot", KindOther},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			c := newTestClient(t, jsonHandler(tc.status, nil, map[string]any{
				"error": map[string]any{"type": "gateway_error", "message": tc.message},
			}))
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v; want *Error", err)
			}
			if e.Kind != tc.want {
				t.Fatalf("%d %q classified as %s; want %s", tc.status, tc.message, e.Kind, tc.want)
			}
			if e.Code != "" {
				t.Fatalf("no code was sent, but Code is %q", e.Code)
			}
		})
	}
}

func TestUnknownCodeIsNeverReclassified(t *testing.T) {
	c := newTestClient(t, jsonHandler(400, nil, map[string]any{
		"error": map[string]any{"code": "some_future_code", "message": "new"},
	}))
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindOther {
		t.Fatalf("an unknown code must stay KindOther, got %#v", err)
	}
	if e.Code != "some_future_code" {
		t.Fatalf("the unknown code must be preserved, got %q", e.Code)
	}
}

func TestErrorsIsMatchesTheSentinel(t *testing.T) {
	c := newTestClient(t, jsonHandler(429, nil, map[string]any{
		"error": map[string]any{"code": "tpm_limit_exceeded", "message": "tpm"},
	}))
	_, err := c.Models(context.Background())
	if !errors.Is(err, ErrRateLimit) {
		t.Fatalf("errors.Is(err, ErrRateLimit) was false for %#v", err)
	}
	if errors.Is(err, ErrCredit) {
		t.Fatal("a rate limit must not match the credit sentinel")
	}
}

func TestOnlyTransientConditionsAreRetryable(t *testing.T) {
	retryable := map[Kind]bool{
		KindRateLimit: true, KindService: true, KindTransport: true,
		KindRequest: false, KindGuardrailBlocked: false, KindAuthentication: false,
		KindCredit: false, KindBudgetExceeded: false, KindNotFound: false,
		KindRegionUnavailable: false,
		KindOther:             false, KindConfiguration: false,
	}
	if len(retryable) != len(sentinels) {
		t.Fatalf("this test covers %d kinds, %d are declared", len(retryable), len(sentinels))
	}
	for kind, want := range retryable {
		if got := (&Error{Kind: kind}).IsRetryable(); got != want {
			t.Fatalf("%s IsRetryable=%v, want %v", kind, got, want)
		}
	}
}

func TestErrorCarriesTheHeadersWorthActingOn(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("x-nr-request-id", "nrouter-xyz")
		w.Header().Set("x-nr-limit-source", "budget")
		w.Header().Set("Retry-After", "30")
		jsonHandler(429, nil, map[string]any{
			"error": map[string]any{"code": "rate_limit_exceeded", "message": "slow"},
		})(w, r)
	})
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v", err)
	}
	if e.RequestID != "nrouter-xyz" || e.LimitSource != "budget" {
		t.Fatalf("metadata not carried onto the error: %+v", e)
	}
	if e.RetryAfter == nil || *e.RetryAfter != 30 {
		t.Fatalf("Retry-After not parsed: %v", e.RetryAfter)
	}
}

// A bare envelope (a proxy that reshaped it) must still produce a typed error.
func TestBareErrorEnvelopeStillTypes(t *testing.T) {
	c := newTestClient(t, jsonHandler(402, nil, map[string]any{
		"code": "insufficient_credits", "message": "top up",
	}))
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindCredit {
		t.Fatalf("a bare envelope must still type, got %#v", err)
	}
}

// --- billed-but-empty refusals ---------------------------------------------

func TestNonJSONSuccessIsRefusedNotSilentlyEmpty(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "audio/mpeg")
		w.WriteHeader(200)
		_, _ = w.Write([]byte{0xFF, 0xFB, 0x00})
	})
	_, err := c.Post(context.Background(), "/audio/speech", map[string]any{"input": "hi"})
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Fatalf("got %#v; want a KindConfiguration refusal", err)
	}
	if !strings.Contains(e.Message, "Bytes()") {
		t.Fatalf("the refusal must name the method that works; got %q", e.Message)
	}
	// PERMANENT. Only calling a different method can succeed, and every
	// attempt is billed — a generic `if IsRetryable { retry }` loop around a
	// streaming call would spend real credits in a tight loop.
	if e.IsRetryable() {
		t.Fatal("calling the wrong method for an endpoint is never retryable")
	}
	if e.Status != 200 {
		t.Fatalf("the response DID arrive; Status must not stay 0, got %d", e.Status)
	}
}

func TestBytesReturnsBinaryAndMetadata(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "audio/mpeg")
		w.Header().Set("x-nr-request-cost", "0.002")
		w.Header().Set("x-nr-cost-status", "exact")
		w.WriteHeader(200)
		_, _ = w.Write([]byte{0xFF, 0xFB, 0x00})
	})
	res, err := c.Bytes(context.Background(), "POST", "/audio/speech", map[string]any{"input": "hi"})
	if err != nil {
		t.Fatal(err)
	}
	if len(res.Body) != 3 {
		t.Fatalf("body was %v", res.Body)
	}
	if res.Meta.Cost == nil || *res.Meta.Cost != 0.002 {
		t.Fatal("Bytes must still report cost metadata")
	}
}

func TestBytesStillTypesAGatewayRefusal(t *testing.T) {
	c := newTestClient(t, jsonHandler(402, nil, map[string]any{
		"error": map[string]any{"code": "insufficient_credits", "message": "top up"},
	}))
	_, err := c.Bytes(context.Background(), "POST", "/audio/speech", map[string]any{"input": "hi"})
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindCredit {
		t.Fatalf("got %#v; want KindCredit", err)
	}
}

func TestUnparseableJSONSuccessIsRefused(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(200)
		_, _ = w.Write([]byte(`{"truncated":`))
	})
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindTransport {
		t.Fatalf("got %#v; want a transport refusal", err)
	}
	if !strings.Contains(e.Message, "billed") {
		t.Fatalf("the refusal should say the request was billed; got %q", e.Message)
	}
}

func TestMultipartSendsTheFileAndFields(t *testing.T) {
	var gotName, gotModel string
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		if err := r.ParseMultipartForm(1 << 20); err != nil {
			t.Errorf("ParseMultipartForm: %v", err)
		}
		gotModel = r.FormValue("model")
		if fh := r.MultipartForm.File["file"]; len(fh) == 1 {
			gotName = fh[0].Filename
		}
		jsonHandler(200, nil, map[string]any{"text": "hello"})(w, r)
	})
	_, err := c.AudioTranscriptions(context.Background(), []byte("RIFF"), "speech.mp3",
		map[string]string{"model": "whisper-1"})
	if err != nil {
		t.Fatal(err)
	}
	if gotName != "speech.mp3" || gotModel != "whisper-1" {
		t.Fatalf("multipart body wrong: file=%q model=%q", gotName, gotModel)
	}
}

func TestTransportFailureIsTypedAndRetryable(t *testing.T) {
	c, err := New(testKey, WithBaseURL("http://127.0.0.1:1"))
	if err != nil {
		t.Fatal(err)
	}
	_, err = c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindTransport {
		t.Fatalf("got %#v; want KindTransport", err)
	}
	if !e.IsRetryable() {
		t.Fatal("a transport failure is retryable")
	}
}

// --- regressions from the gpt-5.6-sol review --------------------------------

// A pointer receiver puts String/GoString in *Client's method set only, so
// formatting a dereferenced Client falls back to reflection over unexported
// fields and prints the whole key. The original test only covered the pointer.
func TestClientValueAlsoNeverPrintsTheKey(t *testing.T) {
	c, err := New(testKey)
	if err != nil {
		t.Fatal(err)
	}
	value := *c
	type embedder struct{ Client }
	for name, subject := range map[string]any{
		"dereferenced": value,
		"embedded":     embedder{Client: value},
	} {
		for _, format := range []string{"%v", "%s", "%+v", "%#v"} {
			rendered := fmt.Sprintf(format, subject)
			if strings.Contains(rendered, testKey) {
				t.Fatalf("%s of a %s Client leaked the api key: %s", format, name, rendered)
			}
		}
	}
}

// The gateway maps Upstream, UpstreamService, Sandbox and SandboxError to 502
// (src/errors.rs) with no code, and every one of them is transient.
func TestCodeless502IsATransientServiceFailure(t *testing.T) {
	c := newTestClient(t, jsonHandler(502, nil, map[string]any{
		"error": map[string]any{"type": "gateway_error", "message": "upstream service failed"},
	}))
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindService {
		t.Fatalf("got %#v; want KindService", err)
	}
	if !e.IsRetryable() {
		t.Fatal("a transient upstream failure must be retryable")
	}
}

// UpstreamBodyTooLarge shares that 502 and is deterministic: the identical
// request produces the identical oversized response forever.
func TestOversized502IsNotRetryable(t *testing.T) {
	c := newTestClient(t, jsonHandler(502, nil, map[string]any{
		"error": map[string]any{"message": "the upstream response was too large to process"},
	}))
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v", err)
	}
	if e.Kind != KindOther || e.IsRetryable() {
		t.Fatalf("an oversized upstream response must not be retryable; got %s", e.Kind)
	}
}

func TestContextCancellationIsPreservedAndNotRetryable(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		<-r.Context().Done()
	})
	ctx, cancel := context.WithCancel(context.Background())
	go func() { time.Sleep(20 * time.Millisecond); cancel() }()

	_, err := c.Models(ctx)
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("errors.Is(err, context.Canceled) was false for %#v", err)
	}
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v; want *Error", err)
	}
	if e.IsRetryable() {
		t.Fatal("the caller asked to stop; a retry loop must not treat that as try-again")
	}
	// The sentinel still matches, so existing switches keep working.
	if !errors.Is(err, ErrTransport) {
		t.Fatal("the transport sentinel must still match")
	}
}

// Without the read cap, a multi-megabyte error body is parsed whole and its
// message is handed to the caller verbatim.
func TestOversizedErrorBodyIsBoundedWhileReading(t *testing.T) {
	huge := strings.Repeat("A", 3<<20)
	c := newTestClient(t, func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(500)
		_, _ = w.Write([]byte(`{"error":{"message":"` + huge + `"}}`))
	})
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v", err)
	}
	if len(e.Message) > maxErrorBody {
		t.Fatalf("an unbounded error body reached the caller: %d bytes", len(e.Message))
	}
	if e.Status != 500 {
		t.Fatalf("status lost while truncating: %d", e.Status)
	}
}

// The request reached the gateway and may have been billed; the identifiers
// belong on the struct, not buried in a message string.
func TestBodyReadFailureKeepsTheRequestID(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		hj, ok := w.(http.Hijacker)
		if !ok {
			t.Error("test server does not support hijacking")
			return
		}
		conn, buf, err := hj.Hijack()
		if err != nil {
			t.Errorf("hijack: %v", err)
			return
		}
		// Promise 500 bytes, send 5, then drop the connection.
		_, _ = buf.WriteString("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n" +
			"x-nr-request-id: nrouter-truncated\r\nContent-Length: 500\r\n\r\nabcde")
		_ = buf.Flush()
		_ = conn.Close()
	}))
	t.Cleanup(srv.Close)

	c, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(srv.Client()))
	if err != nil {
		t.Fatal(err)
	}
	_, err = c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindTransport {
		t.Fatalf("got %#v; want a transport failure", err)
	}
	if e.RequestID != "nrouter-truncated" {
		t.Fatalf("the request id must survive a body-read failure; got %q", e.RequestID)
	}
}

func TestParseRetryAfterAcceptsBothRFC9110Forms(t *testing.T) {
	now := time.Date(2026, 8, 27, 12, 0, 0, 0, time.UTC)
	cases := []struct {
		name string
		raw  string
		want *uint64
	}{
		{"absent", "", nil},
		{"delta seconds", "30", ptr(uint64(30))},
		{"delta seconds padded", "  45  ", ptr(uint64(45))},
		{"delta seconds clamped to ceiling", "999999", ptr(MaxRetryAfterSeconds)},
		{"http date in the future", now.Add(90 * time.Second).Format(http.TimeFormat), ptr(uint64(90))},
		{"http date in the past means now", now.Add(-time.Hour).Format(http.TimeFormat), ptr(uint64(0))},
		{"http date clamped to ceiling", now.Add(100000 * time.Second).Format(http.TimeFormat), ptr(MaxRetryAfterSeconds)},
		{"negative delta", "-10", nil},
		{"float delta", "12.5", nil},
		{"garbage", "soon-ish", nil},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got := ParseRetryAfter(tc.raw, now)
			switch {
			case tc.want == nil && got != nil:
				t.Fatalf("want nil, got %d", *got)
			case tc.want != nil && got == nil:
				t.Fatalf("want %d, got nil", *tc.want)
			case tc.want != nil && *got != *tc.want:
				t.Fatalf("want %d, got %d", *tc.want, *got)
			}
		})
	}
}

func TestComputeJitteredBackoff(t *testing.T) {
	// Base backoff without retry-after
	d0 := ComputeJitteredBackoff(0, 1000*time.Millisecond, 10*time.Second, nil)
	if d0 < 500*time.Millisecond || d0 > 1000*time.Millisecond {
		t.Fatalf("d0 out of range: %v", d0)
	}

	d2 := ComputeJitteredBackoff(2, 1000*time.Millisecond, 10*time.Second, nil)
	if d2 < 2000*time.Millisecond || d2 > 4000*time.Millisecond {
		t.Fatalf("d2 out of range: %v", d2)
	}

	// Attempt clamp prevents overflow
	dhuge := ComputeJitteredBackoff(100, 1000*time.Millisecond, 8*time.Second, nil)
	if dhuge < 4*time.Second || dhuge > 8*time.Second {
		t.Fatalf("dhuge out of range: %v", dhuge)
	}

	// Negative attempt safe
	dneg := ComputeJitteredBackoff(-5, 500*time.Millisecond, 10*time.Second, nil)
	if dneg < 250*time.Millisecond || dneg > 500*time.Millisecond {
		t.Fatalf("dneg out of range: %v", dneg)
	}

	// Retry-After priority (server-mandated floor, jittered upward [1.0, 1.5))
	ra := uint64(5)
	dretry := ComputeJitteredBackoff(0, 1000*time.Millisecond, 10*time.Second, &ra)
	if dretry < 5*time.Second || dretry > 7500*time.Millisecond {
		t.Fatalf("dretry out of range: %v", dretry)
	}

	// Retry-After: 3600 is NEVER clamped down to maxDelay (30s)
	raWindow := uint64(3600)
	dretryFloor := ComputeJitteredBackoff(0, 500*time.Millisecond, 30*time.Second, &raWindow)
	if dretryFloor < 3600*time.Second || dretryFloor > 5400*time.Second {
		t.Fatalf("Retry-After: 3600 was clamped or shortened below floor: %v", dretryFloor)
	}
}

func TestRetryAfterHTTPDateReachesTheError(t *testing.T) {
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Retry-After", time.Now().Add(60*time.Second).UTC().Format(http.TimeFormat))
		jsonHandler(429, nil, map[string]any{
			"error": map[string]any{"code": "rate_limit_exceeded", "message": "slow"},
		})(w, r)
	})
	_, err := c.Models(context.Background())
	var e *Error
	if !errors.As(err, &e) {
		t.Fatalf("got %#v", err)
	}
	if e.RetryAfter == nil {
		t.Fatal("an HTTP-date Retry-After must be parsed, not silently dropped")
	}
	// Second-resolution formatting can shave one second off.
	if *e.RetryAfter < 58 || *e.RetryAfter > 60 {
		t.Fatalf("RetryAfter was %d, want ~60", *e.RetryAfter)
	}
}

func ptr[T any](v T) *T { return &v }

// A failure raised after the headers arrived must carry what they said. Status
// 0 is documented as "never reached the gateway"; leaving it there on a billed
// response destroys the only correlation path the caller has.
func TestPostHeaderFailuresKeepResponseContext(t *testing.T) {
	cases := map[string]http.HandlerFunc{
		"unparseable json": func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.Header().Set("x-nr-request-id", "nrouter-ctx")
			w.WriteHeader(200)
			_, _ = w.Write([]byte(`{"truncated":`))
		},
		"non json": func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "audio/mpeg")
			w.Header().Set("x-nr-request-id", "nrouter-ctx")
			w.WriteHeader(200)
			_, _ = w.Write([]byte{0xFF})
		},
	}
	for name, handler := range cases {
		t.Run(name, func(t *testing.T) {
			c := newTestClient(t, handler)
			_, err := c.Models(context.Background())
			var e *Error
			if !errors.As(err, &e) {
				t.Fatalf("got %#v", err)
			}
			if e.RequestID != "nrouter-ctx" {
				t.Fatalf("request id lost: %q", e.RequestID)
			}
			if e.Status != 200 {
				t.Fatalf("status lost: %d", e.Status)
			}
		})
	}
}

// Go's multipart writer escapes quotes and backslashes in a
// Content-Disposition parameter but NOT line breaks, so a CR or LF terminates
// the header and injects whatever follows. Filenames come from user uploads.
func TestMultipartRefusesHeaderInjection(t *testing.T) {
	reached := false
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		reached = true
		jsonHandler(200, nil, map[string]any{"ok": true})(w, r)
	})
	hostile := []struct {
		name  string
		file  string
		field map[string]string
	}{
		{"filename CRLF", "a.mp3\r\nX-Injected: yes", map[string]string{"model": "whisper-1"}},
		{"filename LF", "a.mp3\nX-Injected: yes", map[string]string{"model": "whisper-1"}},
		{"field name CRLF", "a.mp3", map[string]string{"model\r\nX-Injected: yes": "whisper-1"}},
	}
	for _, tc := range hostile {
		t.Run(tc.name, func(t *testing.T) {
			_, err := c.AudioTranscriptions(context.Background(), []byte("RIFF"), tc.file, tc.field)
			var e *Error
			if !errors.As(err, &e) || e.Kind != KindConfiguration {
				t.Fatalf("got %#v; want a KindConfiguration refusal", err)
			}
			if reached {
				t.Fatal("the hostile request must be refused BEFORE it is sent")
			}
		})
	}
}

// The gateway never bills NaN, an infinity, or a negative amount. Go's
// ParseFloat accepts all three as valid floats, so each one produced a
// non-nil Cost the caller would bill against — a NaN then poisons every sum
// it reaches. Found by the TypeScript SDK's metadata lane, which had to gate
// the same values, and confirmed against strconv here.
func TestNonsenseCostHeadersAreNilNotBilled(t *testing.T) {
	for _, raw := range []string{"NaN", "Inf", "+Inf", "-Inf", "Infinity", "-0.5", "-3", "  "} {
		t.Run(raw, func(t *testing.T) {
			c := newTestClient(t, jsonHandler(200, map[string]string{
				"x-nr-request-cost": raw,
				"x-nr-cost-status":  "exact",
			}, map[string]any{"ok": true}))
			res, err := c.Models(context.Background())
			if err != nil {
				t.Fatal(err)
			}
			if res.Meta.Cost != nil {
				t.Fatalf("cost header %q parsed to %v; a cost that is not a real amount must be nil", raw, *res.Meta.Cost)
			}
			if res.Meta.IsPriced() {
				t.Fatalf("cost header %q reported as priced", raw)
			}
		})
	}
}

// ...and a genuinely measured zero still parses. The guard must reject
// nonsense, not every small number.
func TestARealZeroCostStillParses(t *testing.T) {
	c := newTestClient(t, jsonHandler(200, map[string]string{
		"x-nr-request-cost": "0",
		"x-nr-cost-status":  "exact",
	}, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if res.Meta.Cost == nil || *res.Meta.Cost != 0 {
		t.Fatalf("a measured 0 must survive, got %v", res.Meta.Cost)
	}
}

// A token count that cannot be represented exactly is not a count.
func TestOutOfRangeTokenCountIsNil(t *testing.T) {
	c := newTestClient(t, jsonHandler(200, map[string]string{
		"x-nr-input-tokens": "18446744073709551616",
		"x-nr-total-tokens": "-3",
	}, map[string]any{"ok": true}))
	res, err := c.Models(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if res.Meta.InputTokens != nil || res.Meta.TotalTokens != nil {
		t.Fatalf("out-of-range counts must be nil: in=%v total=%v", res.Meta.InputTokens, res.Meta.TotalTokens)
	}
}

func TestNamedHelpersCoverEveryRemainingGatewayOperation(t *testing.T) {
	tests := []struct {
		name   string
		method string
		path   string
		binary bool
		call   func(*Client) error
	}{
		{
			name: "decisions", method: http.MethodPost, path: "/decisions",
			call: func(c *Client) error {
				_, err := c.Decisions(context.Background(), map[string]any{
					"model": "typesafe/jev",
					"input": "ping",
					"questions": map[string]any{
						"ok": map[string]any{"type": "noul", "instructions": "non-empty?"},
					},
				})
				return err
			},
		},
		{
			name: "audio speech", method: http.MethodPost, path: "/audio/speech", binary: true,
			call: func(c *Client) error {
				_, err := c.AudioSpeech(context.Background(), map[string]any{"model": "tts-1", "input": "hi"})
				return err
			},
		},
		{
			name: "create video", method: http.MethodPost, path: "/videos",
			call: func(c *Client) error {
				_, err := c.CreateVideo(context.Background(), map[string]any{"model": "video-1", "prompt": "ocean"})
				return err
			},
		},
		{
			name: "retrieve video", method: http.MethodGet, path: "/videos/video%2Fone",
			call: func(c *Client) error {
				_, err := c.RetrieveVideo(context.Background(), "video/one")
				return err
			},
		},
		{
			name: "retrieve model", method: http.MethodGet, path: "/models/provider/model%20one",
			call: func(c *Client) error {
				_, err := c.Model(context.Background(), "provider/model one")
				return err
			},
		},
		{
			name: "download video", method: http.MethodGet, path: "/videos/video%2Fone/content", binary: true,
			call: func(c *Client) error {
				_, err := c.DownloadVideoContent(context.Background(), "video/one")
				return err
			},
		},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			seen := make(chan *http.Request, 1)
			client := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
				seen <- r.Clone(r.Context())
				if tt.binary {
					w.Header().Set("Content-Type", "application/octet-stream")
					_, _ = w.Write([]byte("bytes"))
					return
				}
				jsonHandler(200, nil, map[string]any{"ok": true})(w, r)
			})
			if err := tt.call(client); err != nil {
				t.Fatalf("call failed: %v", err)
			}
			req := <-seen
			if req.Method != tt.method || req.URL.EscapedPath() != tt.path {
				t.Fatalf("got %s %s; want %s %s", req.Method, req.URL.EscapedPath(), tt.method, tt.path)
			}
		})
	}
}

// --- transport deadlines ----------------------------------------------------
//
// http.DefaultClient waits forever. These pin the replacement: every deadline
// explicitly named, the header deadline actually firing, and a long body NOT
// being severed by it — which is what a blunt http.Client.Timeout would do to
// SSE streaming and to GET /videos/{id}/content.

func TestDefaultHTTPClientNamesItsDeadlinesAndSetsNoWholeRequestTimeout(t *testing.T) {
	c := DefaultHTTPClient()

	// The zero Timeout is the property, not an oversight: http.Client.Timeout
	// covers the response body, so a non-zero value here truncates a stream
	// that has already been billed.
	if c.Timeout != 0 {
		t.Fatalf("http.Client.Timeout = %v; want 0 — a whole-request timeout severs streaming", c.Timeout)
	}

	tr, ok := c.Transport.(*http.Transport)
	if !ok {
		t.Fatalf("transport is %T; want *http.Transport", c.Transport)
	}
	for _, tc := range []struct {
		name string
		got  time.Duration
		want time.Duration
	}{
		{"TLSHandshakeTimeout", tr.TLSHandshakeTimeout, DefaultTLSHandshakeTimeout},
		{"ResponseHeaderTimeout", tr.ResponseHeaderTimeout, DefaultResponseHeaderTimeout},
		{"IdleConnTimeout", tr.IdleConnTimeout, DefaultIdleConnTimeout},
		{"ExpectContinueTimeout", tr.ExpectContinueTimeout, time.Second},
	} {
		if tc.got == 0 {
			t.Errorf("%s is 0 — an unnamed deadline is infinity", tc.name)
		}
		if tc.got != tc.want {
			t.Errorf("%s = %v; want %v", tc.name, tc.got, tc.want)
		}
	}
	// The connect deadline lives inside the dialer closure and cannot be read
	// back; what is assertable is that a dialer was installed at all, and that
	// the constant it was built from is a real number.
	if tr.DialContext == nil {
		t.Error("DialContext is nil — the connect timeout would fall back to the OS default, which is minutes")
	}
	if DefaultConnectTimeout == 0 {
		t.Error("DefaultConnectTimeout is 0 — a black-holed address would be waited on indefinitely")
	}
	// Carried over from http.DefaultTransport: omitting either drops
	// HTTPS_PROXY support or silently downgrades every call to HTTP/1.1.
	if tr.Proxy == nil {
		t.Error("Proxy is nil — HTTPS_PROXY/HTTP_PROXY would be ignored")
	}
	if !tr.ForceAttemptHTTP2 {
		t.Error("ForceAttemptHTTP2 is false — a custom transport silently drops HTTP/2")
	}
	if tr.MaxIdleConnsPerHost != DefaultMaxIdleConnsPerHost {
		t.Errorf("MaxIdleConnsPerHost = %d; want %d", tr.MaxIdleConnsPerHost, DefaultMaxIdleConnsPerHost)
	}
}

func TestNewBuildsOnTheDefaultTimeoutClientNotDefaultClient(t *testing.T) {
	c, err := New(testKey)
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	if c.http == http.DefaultClient {
		t.Fatal("client uses http.DefaultClient, which has no timeout and waits forever")
	}
	if c.http.Timeout != 0 {
		t.Errorf("Timeout = %v; want 0 — see DefaultHTTPClient", c.http.Timeout)
	}
	if c.http.Transport != defaultTransport {
		t.Error("client does not share the package transport, so it does not share the pool either")
	}
}

func TestSlowResponseHeadersAreCutAtTheResponseHeaderTimeout(t *testing.T) {
	release := make(chan struct{})
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		<-release // the gateway accepted the connection and then said nothing
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	defer func() { close(release); srv.Close() }()

	// Same constructor as the shipped transport, one deadline shortened, so
	// this proves the real mechanism rather than a test-only lookalike.
	slow := &http.Client{Transport: newTransport(
		DefaultConnectTimeout, DefaultTLSHandshakeTimeout, 150*time.Millisecond,
	)}
	c, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(slow))
	if err != nil {
		t.Fatalf("New: %v", err)
	}

	// Off the test goroutine, so a transport with NO header deadline fails this
	// test in three seconds instead of hanging the suite until the panic —
	// which is what the mutation check does, and a hang is a poor red.
	done := make(chan error, 1)
	go func() {
		_, callErr := c.ChatCompletions(context.Background(), map[string]any{})
		done <- callErr
	}()
	select {
	case err := <-done:
		if err == nil {
			t.Fatal("a gateway that never sent a header returned success")
		}
		var e *Error
		if !errors.As(err, &e) || e.Kind != KindTransport {
			t.Fatalf("got %v; want a KindTransport failure", err)
		}
	case <-time.After(3 * time.Second):
		t.Fatal("still waiting after 3s; the response-header deadline never fired")
	}
}

func TestSlowResponseBodyIsNotCutByTheHeaderTimeout(t *testing.T) {
	// Headers land immediately; the body then trickles for far longer than the
	// header deadline. This is SSE and GET /videos/{id}/content, and it is
	// exactly what an http.Client.Timeout of the same size would sever.
	const chunks = 8
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "video/mp4")
		w.WriteHeader(http.StatusOK)
		flusher, ok := w.(http.Flusher)
		if !ok {
			return
		}
		flusher.Flush()
		for i := 0; i < chunks; i++ {
			time.Sleep(60 * time.Millisecond)
			_, _ = w.Write([]byte("x"))
			flusher.Flush()
		}
	}))
	defer srv.Close()

	slow := &http.Client{Transport: newTransport(
		DefaultConnectTimeout, DefaultTLSHandshakeTimeout, 150*time.Millisecond,
	)}
	c, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(slow))
	if err != nil {
		t.Fatalf("New: %v", err)
	}

	res, err := c.Bytes(context.Background(), http.MethodGet, "/videos/v_1/content", nil)
	if err != nil {
		t.Fatalf("a body slower than the header deadline was cut: %v", err)
	}
	if got := string(res.Body); got != strings.Repeat("x", chunks) {
		t.Fatalf("body = %q; want %d bytes — the download was truncated", got, chunks)
	}
}

func TestPostHeaderBodyStallsAreCutForBinaryAndStreamingResponses(t *testing.T) {
	for _, streaming := range []bool{false, true} {
		t.Run(map[bool]string{false: "binary", true: "stream"}[streaming], func(t *testing.T) {
			release := make(chan struct{})
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				if streaming {
					w.Header().Set("Content-Type", "text/event-stream")
					_, _ = fmt.Fprint(w, "data: {\"choices\":[{\"delta\":{\"content\":\"first\"}}]}\n\n")
				} else {
					w.Header().Set("Content-Type", "application/octet-stream")
					_, _ = w.Write([]byte("first"))
				}
				w.(http.Flusher).Flush()
				<-release
			}))
			defer func() { close(release); srv.Close() }()

			client, err := New(
				testKey,
				WithBaseURL(srv.URL),
				WithHTTPClient(srv.Client()),
				WithBodyIdleTimeout(75*time.Millisecond),
			)
			if err != nil {
				t.Fatal(err)
			}

			done := make(chan error, 1)
			if streaming {
				stream, openErr := client.ChatCompletionsStream(context.Background(), map[string]any{})
				if openErr != nil {
					t.Fatal(openErr)
				}
				defer stream.Close()
				if !stream.Next() || stream.Chunk().Delta != "first" {
					t.Fatalf("first chunk = %#v, err = %v", stream.Chunk(), stream.Err())
				}
				go func() {
					if stream.Next() {
						done <- fmt.Errorf("stalled stream yielded a second chunk")
						return
					}
					done <- stream.Err()
				}()
			} else {
				go func() {
					_, callErr := client.Bytes(context.Background(), http.MethodGet, "/videos/v/content", nil)
					done <- callErr
				}()
			}

			select {
			case got := <-done:
				var typed *Error
				if !errors.As(got, &typed) || typed.Kind != KindTransport {
					t.Fatalf("got %v; want a typed transport idle-timeout", got)
				}
				if !errors.Is(got, os.ErrDeadlineExceeded) {
					t.Fatalf("got %v; want errors.Is(..., os.ErrDeadlineExceeded)", got)
				}
				if !errors.Is(got, context.DeadlineExceeded) {
					t.Fatalf("got %v; want context deadline compatibility", got)
				}
			case <-time.After(2 * time.Second):
				t.Fatal("post-header body stall was left unbounded")
			}
		})
	}
}

func TestBodyIdleWrapperPreservesConnectionReuse(t *testing.T) {
	var mu sync.Mutex
	var peers []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		mu.Lock()
		peers = append(peers, req.RemoteAddr)
		mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		_, _ = io.WriteString(w, `{"data":[]}`)
	}))
	t.Cleanup(srv.Close)

	client, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(srv.Client()))
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2; i++ {
		if _, callErr := client.Models(context.Background()); callErr != nil {
			t.Fatal(callErr)
		}
	}

	mu.Lock()
	defer mu.Unlock()
	if len(peers) != 2 || peers[0] != peers[1] {
		t.Fatalf("connections = %v; want the fully-read connection reused", peers)
	}
}

func TestWithHTTPClientFullyOverridesTheDefaultTransport(t *testing.T) {
	release := make(chan struct{})
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		<-release
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	defer func() { close(release); srv.Close() }()

	// A whole-request Timeout the SDK deliberately does not set. If the option
	// still overrides everything, this cuts the call; if the default leaked
	// through, the call would wait out the 600 s header deadline instead.
	custom := &http.Client{Timeout: 150 * time.Millisecond}
	c, err := New(testKey, WithBaseURL(srv.URL), WithHTTPClient(custom))
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	if c.http != custom {
		t.Fatal("WithHTTPClient did not install the caller's client")
	}

	start := time.Now()
	if _, err := c.ChatCompletions(context.Background(), map[string]any{}); err == nil {
		t.Fatal("the caller's 150ms timeout did not apply")
	}
	if elapsed := time.Since(start); elapsed > 3*time.Second {
		t.Fatalf("waited %v; the caller's client was not in force", elapsed)
	}

	// A nil client is ignored rather than disarming the defaults.
	d, err := New(testKey, WithHTTPClient(nil))
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	if d.http == nil || d.http.Transport != defaultTransport {
		t.Error("WithHTTPClient(nil) disarmed the default transport")
	}
}

func TestUsesMessagesWire(t *testing.T) {
	if !UsesMessagesWire("claude-3-5-sonnet-20241022") {
		t.Error("expected true for claude model")
	}
	if !UsesMessagesWire("anthropic/claude-3-haiku") {
		t.Error("expected true for anthropic model")
	}
	if !UsesMessagesWire("my-model", "anthropic") {
		t.Error("expected true for anthropic provider attribution")
	}
	if UsesMessagesWire("gpt-4o") {
		t.Error("expected false for gpt-4o")
	}
	if UsesMessagesWire("meta-llama/llama-3") {
		t.Error("expected false for llama-3")
	}
	if UsesMessagesWire("nrouter/auto") {
		t.Error("expected false for nrouter/auto")
	}
}

func TestResponseMetaHelpers(t *testing.T) {
	age := uint64(42)
	meta := ResponseMeta{
		BudgetWarning:    "org soft_budget 80.50/100.00",
		ResponseCache:    "hit",
		ResponseCacheAge: &age,
	}

	bw := meta.ParseBudgetWarning()
	if bw == nil || bw.Scope != "org" || bw.Spend != 80.50 || bw.Ceiling != 100.00 {
		t.Fatalf("unexpected budget warning parse: %+v", bw)
	}

	if !meta.IsCacheHit() {
		t.Error("expected IsCacheHit to be true")
	}
	if meta.IsCacheMiss() {
		t.Error("expected IsCacheMiss to be false")
	}
	if meta.IsCacheBypass() {
		t.Error("expected IsCacheBypass to be false")
	}
	if meta.CacheAgeSeconds() != 42 {
		t.Errorf("expected cache age 42, got %d", meta.CacheAgeSeconds())
	}

	bypassMeta := MetaFromLookup(func(name string) string {
		if name == "x-nr-response-cache" {
			return "bypass"
		}
		return ""
	})
	if bypassMeta.ResponseCache != "bypass" {
		t.Errorf("expected ResponseCache bypass, got %q", bypassMeta.ResponseCache)
	}
	if !bypassMeta.IsCacheBypass() {
		t.Error("expected IsCacheBypass to be true")
	}
	if bypassMeta.IsCacheHit() || bypassMeta.IsCacheMiss() {
		t.Error("expected IsCacheHit and IsCacheMiss to be false for bypass")
	}
	if bypassMeta.ResponseCacheAge != nil || bypassMeta.CacheAgeSeconds() != 0 {
		t.Error("expected nil ResponseCacheAge and 0 CacheAgeSeconds for bypass")
	}
}

func TestCleartextIsLimitedToLoopbackAndRejectsCredentials(t *testing.T) {
	for _, allowed := range []string{
		"http://127.0.0.1:4000/v1",
		"http://[::1]:4000/v1",
		"http://localhost:4000/v1",
		"https://api.nrouter.ai/v1",
	} {
		if _, err := New(testKey, WithBaseURL(allowed)); err != nil {
			t.Errorf("expected %q to be accepted, got %v", allowed, err)
		}
	}

	for _, refused := range []string{
		"http://api.nrouter.ai/v1",
		"http://192.0.2.10:4000/v1",
		"ftp://127.0.0.1/v1",
		"https://user:pass@api.nrouter.ai/v1",
		"not-a-url",
	} {
		if _, err := New(testKey, WithBaseURL(refused)); err == nil {
			t.Errorf("expected %q to be refused, got nil", refused)
		}
	}
}

func TestRedactKeysAndFormatError(t *testing.T) {
	raw := "Call failed with sk-nrouter-SUPERSECRETKEY123 and sk-OPENAI987654321"
	redacted := RedactKeys(raw)
	if strings.Contains(redacted, "SUPERSECRETKEY123") || strings.Contains(redacted, "987654321") {
		t.Fatalf("RedactKeys leaked secret: %s", redacted)
	}
	if !strings.Contains(redacted, "sk-nrouter-***") || !strings.Contains(redacted, "sk-***") {
		t.Fatalf("RedactKeys did not mask expected prefix: %s", redacted)
	}

	sec := uint64(45)
	err := &Error{
		Kind:        KindRateLimit,
		Status:      429,
		Code:        "rate_limit_exceeded",
		Param:       "model",
		Type:        "rate_limit_error",
		Message:     "Rate limited using key sk-nrouter-MYSECRET999",
		RequestID:   "req_12345",
		LimitSource: "rpm",
		RetryAfter:  &sec,
	}

	formatted := FormatError(err)
	if strings.Contains(formatted, "MYSECRET999") {
		t.Fatalf("FormatError leaked secret: %s", formatted)
	}
	if !strings.Contains(formatted, "[rate_limit]") ||
		!strings.Contains(formatted, "HTTP 429") ||
		!strings.Contains(formatted, "code=rate_limit_exceeded") ||
		!strings.Contains(formatted, "param=model") ||
		!strings.Contains(formatted, "requestId=req_12345") ||
		!strings.Contains(formatted, "limitSource=rpm") ||
		!strings.Contains(formatted, "retryAfter=45s") ||
		!strings.Contains(formatted, "sk-nrouter-***") {
		t.Fatalf("FormatError missing expected fields: %s", formatted)
	}

	if strings.Contains(err.Error(), "MYSECRET999") {
		t.Fatalf("Error() leaked secret: %s", err.Error())
	}
}

func TestParseGatewayErrorEnvelopeAndSafeUnmarshal(t *testing.T) {
	rawJSON := []byte(`{
		"error": {
			"message": "Model not available for key sk-nrouter-SECRET777",
			"code": "model_not_found",
			"param": "model",
			"type": "invalid_request_error"
		}
	}`)

	env := ParseGatewayErrorEnvelope(rawJSON)
	if env.Code != "model_not_found" || env.Param != "model" || env.Type != "invalid_request_error" {
		t.Fatalf("ParseGatewayErrorEnvelope unexpected fields: %+v", env)
	}
	if strings.Contains(env.Message, "SECRET777") || !strings.Contains(env.Message, "sk-nrouter-***") {
		t.Fatalf("ParseGatewayErrorEnvelope leaked secret: %s", env.Message)
	}

	var m map[string]any
	if err := SafeJSONUnmarshal([]byte(`{"count": 100}`), &m); err != nil || m["count"] == nil {
		t.Fatalf("SafeJSONUnmarshal failed on valid JSON: %v", err)
	}
	if err := SafeJSONUnmarshal([]byte(``), &m); err == nil {
		t.Fatal("SafeJSONUnmarshal expected error on empty input")
	}
}

func TestTraceRoutingAndContext(t *testing.T) {
	// 1. CRLF rejection
	if _, err := New(testKey, WithTraceID("trace\r\nbad")); err == nil {
		t.Fatal("expected error on traceID with CRLF, got nil")
	}
	if _, err := New(testKey, WithSessionID("sess\nbad")); err == nil {
		t.Fatal("expected error on sessionID with newline, got nil")
	}

	// 2. HTTP header transmission
	var receivedLang, receivedTrace, receivedSess string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		receivedLang = r.Header.Get("x-nr-client-language")
		receivedTrace = r.Header.Get("x-nr-trace-id")
		receivedSess = r.Header.Get("x-nr-session-id")
		w.Header().Set("x-nr-request-id", "req-test-trace-999")
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"data": []}`))
	}))
	defer srv.Close()

	client, err := New(testKey,
		WithBaseURL(srv.URL),
		WithTraceID("tr-custom-abc"),
		WithSessionID("ses-custom-xyz"),
	)
	if err != nil {
		t.Fatalf("failed to create client: %v", err)
	}

	if client.TraceID() != "tr-custom-abc" || client.SessionID() != "ses-custom-xyz" {
		t.Fatalf("unexpected trace/session getters: %s, %s", client.TraceID(), client.SessionID())
	}

	res, err := client.Models(context.Background())
	if err != nil {
		t.Fatalf("Models request failed: %v", err)
	}

	if receivedLang != "go" {
		t.Errorf("expected x-nr-client-language 'go', got %q", receivedLang)
	}
	if receivedTrace != "tr-custom-abc" {
		t.Errorf("expected x-nr-trace-id 'tr-custom-abc', got %q", receivedTrace)
	}
	if receivedSess != "ses-custom-xyz" {
		t.Errorf("expected x-nr-session-id 'ses-custom-xyz', got %q", receivedSess)
	}

	// 3. ExtractTraceHeaders
	th := ExtractTraceHeaders(res.Meta)
	if th["x-nr-request-id"] != "req-test-trace-999" {
		t.Errorf("expected x-nr-request-id 'req-test-trace-999', got %q", th["x-nr-request-id"])
	}

	// 4. WithTraceContext
	orig := map[string]string{"authorization": "Bearer token"}
	ctxHeaders, err := WithTraceContext(orig, "tr-sub", "ses-sub")
	if err != nil {
		t.Fatalf("WithTraceContext failed: %v", err)
	}
	if ctxHeaders["x-nr-trace-id"] != "tr-sub" || ctxHeaders["x-nr-session-id"] != "ses-sub" || ctxHeaders["authorization"] != "Bearer token" {
		t.Fatalf("WithTraceContext unexpected output: %+v", ctxHeaders)
	}

	if _, err := WithTraceContext(orig, "tr\nbad", "ses"); err == nil {
		t.Fatal("expected WithTraceContext to reject CRLF in traceID")
	}
}

func TestParsesFundingSourceAndAllowanceReset(t *testing.T) {
	meta := MetaFromLookup(func(name string) string {
		switch name {
		case "x-nr-funding-source":
			return "allowance"
		case "x-nr-allowance-reset":
			return "86400"
		default:
			return ""
		}
	})
	if meta.FundingSource != "allowance" {
		t.Errorf("expected allowance, got %v", meta.FundingSource)
	}
	if meta.AllowanceReset == nil || *meta.AllowanceReset != 86400 {
		t.Errorf("expected 86400, got %v", meta.AllowanceReset)
	}
}

func TestPlanLimitsMapToCreditError(t *testing.T) {
	meta1 := ResponseMeta{LimitSource: "plan_allowance_exhausted"}
	err1 := gatewayError(&http.Response{StatusCode: 402}, meta1, []byte("{}"))
	if !errors.Is(err1, ErrCredit) || err1.Code != "plan_allowance_exhausted" {
		t.Errorf("expected ErrCredit with plan_allowance_exhausted, got %v, code %s", err1.Kind, err1.Code)
	}

	meta2 := ResponseMeta{LimitSource: "plan_required"}
	err2 := gatewayError(&http.Response{StatusCode: 402}, meta2, []byte("{}"))
	if !errors.Is(err2, ErrCredit) || err2.Code != "plan_required" {
		t.Errorf("expected ErrCredit with plan_required, got %v, code %s", err2.Kind, err2.Code)
	}
}

func TestTagsAndCompressHeaders(t *testing.T) {
	if _, err := New(testKey, WithTags("tag\r\nbad")); err == nil {
		t.Fatal("expected error on tags with CRLF, got nil")
	}
	if _, err := New(testKey, WithCompress("compress\nbad")); err == nil {
		t.Fatal("expected error on compress with newline, got nil")
	}

	var receivedTags, receivedCompress string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		receivedTags = r.Header.Get("x-nr-tags")
		receivedCompress = r.Header.Get("x-nr-compress")
		w.Header().Set("x-nr-request-id", "req-test-tags-1")
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"data": []}`))
	}))
	defer srv.Close()

	client, err := New(testKey,
		WithBaseURL(srv.URL),
		WithTags("env:test,team:core"),
		WithCompress("on"),
	)
	if err != nil {
		t.Fatalf("failed to create client: %v", err)
	}

	_, err = client.Models(context.Background())
	if err != nil {
		t.Fatalf("Models request failed: %v", err)
	}

	if receivedTags != "env:test,team:core" {
		t.Errorf("expected x-nr-tags 'env:test,team:core', got %q", receivedTags)
	}
	if receivedCompress != "on" {
		t.Errorf("expected x-nr-compress 'on', got %q", receivedCompress)
	}

	clientOff, err := New(testKey, WithBaseURL(srv.URL), WithCompress("off"))
	if err != nil {
		t.Fatalf("failed to create off client: %v", err)
	}
	if _, err := clientOff.Models(context.Background()); err != nil {
		t.Fatalf("Models request (compress=off) failed: %v", err)
	}
	if receivedCompress != "off" {
		t.Errorf("expected x-nr-compress 'off', got %q", receivedCompress)
	}
}

// covers: SDK-10, SDK-8
func TestGuardrailBlockedClassificationAndMetadata(t *testing.T) {
	meta1 := ResponseMeta{RequestID: "req-gr-1", Guardrails: "blocked"}
	err1 := gatewayError(&http.Response{StatusCode: 400}, meta1, []byte(`{"error":{"message":"Prompt blocked by moderation"}}`))
	if !errors.Is(err1, ErrGuardrailBlocked) {
		t.Errorf("expected ErrGuardrailBlocked, got %v", err1.Kind)
	}
	if err1.Guardrails != "blocked" {
		t.Errorf("expected Guardrails 'blocked', got %q", err1.Guardrails)
	}
	if err1.Meta == nil || err1.Meta.RequestID != "req-gr-1" {
		t.Errorf("expected Meta with RequestID req-gr-1, got %+v", err1.Meta)
	}

	meta2 := ResponseMeta{RequestID: "req-gr-2"}
	err2 := gatewayError(&http.Response{StatusCode: 400}, meta2, []byte(`{"error":{"type":"guardrail_blocked","message":"Blocked"}}`))
	if !errors.Is(err2, ErrGuardrailBlocked) {
		t.Errorf("expected ErrGuardrailBlocked for type guardrail_blocked, got %v", err2.Kind)
	}
	if err2.Code != "guardrail_blocked" {
		t.Errorf("expected code guardrail_blocked, got %q", err2.Code)
	}
}

func TestNRouterAutoWireHeadersAndCostBandErrors(t *testing.T) {
	extra, err := BuildExtraBody(FeatureOptions{
		Optimize:  "balanced",
		CostBand:  "mid",
		Fallbacks: []string{"gpt-4o-mini", "claude-haiku-4-5"},
	})
	if err != nil {
		t.Fatalf("BuildExtraBody: %v", err)
	}
	payload := map[string]any{
		"model":    "nrouter/auto",
		"messages": []map[string]string{{"role": "user", "content": "hi"}},
	}
	for k, v := range extra {
		payload[k] = v
	}

	var gotBody map[string]any
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		raw, _ := io.ReadAll(r.Body)
		_ = json.Unmarshal(raw, &gotBody)
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("x-nr-request-id", "req-auto-go")
		w.Header().Set("x-nr-routing", "auto")
		w.Header().Set("x-nr-model", "deepseek/deepseek-chat")
		w.Header().Set("x-nr-funding-source", "credits")
		w.WriteHeader(200)
		_, _ = w.Write([]byte(`{"id":"chatcmpl-auto","choices":[{"message":{"role":"assistant","content":"ok"}}]}`))
	})
	res, err := c.Post(context.Background(), "/chat/completions", payload)
	if err != nil {
		t.Fatalf("Post: %v", err)
	}
	if gotBody["model"] != "nrouter/auto" || gotBody["nrouter_optimize"] != "balanced" || gotBody["nrouter_cost_band"] != "mid" {
		t.Errorf("unexpected wire body: %#v", gotBody)
	}
	if res.Meta.Model != "deepseek/deepseek-chat" || res.Meta.Routing != "auto" || res.Meta.FundingSource != "credits" {
		t.Errorf("unexpected auto response meta: %#v", res.Meta)
	}

	for _, source := range []string{"allowance", "credits", "promo", "hack", "byok"} {
		h := http.Header{}
		h.Set("x-nr-model", "claude-sonnet-4-6")
		h.Set("x-nr-funding-source", source)
		m := MetaFromLookup(func(k string) string { return h.Get(k) })
		if m.Model != "claude-sonnet-4-6" || m.FundingSource != source {
			t.Errorf("funding source %q parse mismatch: %#v", source, m)
		}
	}

	for _, code := range []string{"cost_band_unsatisfiable", "fallback_not_allowed", "image_input_unsupported"} {
		ec := newTestClient(t, jsonHandler(400, map[string]string{"x-nr-request-id": "req-" + code}, map[string]any{
			"error": map[string]any{"type": "invalid_request_error", "code": code, "message": "failed: " + code},
		}))
		_, err := ec.Post(context.Background(), "/chat/completions", payload)
		var ge *Error
		if !errors.As(err, &ge) {
			t.Fatalf("%s: expected *Error, got %T (%v)", code, err, err)
		}
		if ge.Kind != KindRequest || ge.Code != code || ge.Status != 400 || ge.IsRetryable() {
			t.Errorf("%s: got %+v; want non-retryable KindRequest status 400", code, ge)
		}
	}

	for _, acl := range []string{"model_denied_by_org", "model_denied_by_team", "model_denied_by_key", "model_not_on_key_host", "host_not_allowed_for_key"} {
		ac := newTestClient(t, jsonHandler(403, nil, map[string]any{
			"error": map[string]any{"type": "permission_error", "code": acl, "message": "denied: " + acl},
		}))
		_, err := ac.Post(context.Background(), "/chat/completions", payload)
		var ge *Error
		if !errors.As(err, &ge) || ge.Code != acl || ge.Status != 403 || ge.IsRetryable() {
			t.Errorf("%s: got %+v; want non-retryable 403", acl, ge)
		}
	}
}

// AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
func TestGuardrailMisconfigured422IsNotRetried(t *testing.T) {
	for _, code := range []string{"guardrail_misconfigured"} {
		t.Run(code, func(t *testing.T) {
			var mu sync.Mutex
			requests := 0
			handler := jsonHandler(422, nil, map[string]any{
				"error": map[string]any{"type": "invalid_request_error", "code": code, "message": "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"},
			})
			c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
				mu.Lock()
				requests++
				mu.Unlock()
				handler(w, r)
			})
			_, err := c.Post(context.Background(), "/chat/completions", map[string]any{
				"model": "nrouter/auto", "messages": []map[string]string{{"role": "user", "content": "hi"}},
			})
			mu.Lock()
			count := requests
			mu.Unlock()
			if count != 1 {
				t.Errorf("sent %d requests; want exactly one", count)
			}
			var ge *Error
			if !errors.As(err, &ge) {
				t.Fatalf("expected *Error, got %T (%v)", err, err)
			}
			if ge.Kind != KindRequest || ge.Code != code || ge.Status != 422 || ge.IsRetryable() {
				t.Errorf("got kind=%v code=%q status=%d retryable=%v; want non-retryable KindRequest status 422 code %s", ge.Kind, ge.Code, ge.Status, ge.IsRetryable(), code)
			}
		})
	}
}

func TestCodeless422IsARequestError(t *testing.T) {
	if got := classify("", "", "", "x", 422); got != KindRequest {
		t.Errorf("classify codeless 422 = %v; want %v", got, KindRequest)
	}
}

func TestNRouterAutoStreamingSSEPreservesRoutingAndFundingHeaders(t *testing.T) {
	extra, err := BuildExtraBody(FeatureOptions{
		Optimize: "cost",
		CostBand: "low",
	})
	if err != nil {
		t.Fatalf("BuildExtraBody: %v", err)
	}
	payload := map[string]any{
		"model":    "nrouter/auto",
		"messages": []map[string]string{{"role": "user", "content": "stream auto"}},
	}
	for k, v := range extra {
		payload[k] = v
	}

	var gotPath string
	var gotBody map[string]any
	c := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		gotPath = r.URL.Path
		raw, _ := io.ReadAll(r.Body)
		_ = json.Unmarshal(raw, &gotBody)
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("x-nr-request-id", "req-auto-stream-go")
		w.Header().Set("x-nr-model", "deepseek/deepseek-chat")
		w.Header().Set("x-nr-routing", "auto")
		w.Header().Set("x-nr-funding-source", "byok")
		w.WriteHeader(http.StatusOK)
		_, _ = fmt.Fprint(w, "data: {\"choices\":[{\"delta\":{\"content\":\"auto \"}}]}\n\n")
		_, _ = fmt.Fprint(w, "data: {\"choices\":[{\"delta\":{\"content\":\"stream\"}}]}\n\n")
		_, _ = fmt.Fprint(w, "data: [DONE]\n\n")
	})

	stream, err := c.ChatCompletionsStream(context.Background(), payload)
	if err != nil {
		t.Fatalf("ChatCompletionsStream: %v", err)
	}
	defer stream.Close()

	if gotPath != "/chat/completions" {
		t.Errorf("got path %q; want /chat/completions", gotPath)
	}
	if gotBody["model"] != "nrouter/auto" || gotBody["stream"] != true || gotBody["nrouter_optimize"] != "cost" || gotBody["nrouter_cost_band"] != "low" {
		t.Errorf("unexpected streaming wire body: %#v", gotBody)
	}
	if stream.Meta.RequestID != "req-auto-stream-go" || stream.Meta.Model != "deepseek/deepseek-chat" || stream.Meta.Routing != "auto" || stream.Meta.FundingSource != "byok" {
		t.Errorf("unexpected streaming auto response meta: %#v", stream.Meta)
	}

	var text strings.Builder
	for stream.Next() {
		text.WriteString(stream.Chunk().Delta)
	}
	if err := stream.Err(); err != nil {
		t.Fatalf("stream.Err(): %v", err)
	}
	if text.String() != "auto stream" {
		t.Errorf("streamed text = %q; want %q", text.String(), "auto stream")
	}
}

// AUTO-55, COST-16, COST-50, AUTO-14, AUTO-70
func TestNRouterAutoMessagesAndResponsesWireRoundTrip(t *testing.T) {
	extra, err := BuildExtraBody(FeatureOptions{
		Optimize: "cost",
		CostBand: "low",
	})
	if err != nil {
		t.Fatalf("BuildExtraBody: %v", err)
	}

	var paths []string
	var bodies []map[string]any
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		paths = append(paths, r.URL.Path)
		raw, _ := io.ReadAll(r.Body)
		var decoded map[string]any
		_ = json.Unmarshal(raw, &decoded)
		bodies = append(bodies, decoded)

		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("x-nr-request-id", "req-auto-wire-"+r.URL.Path)
		w.Header().Set("x-nr-model", "claude-haiku-4-5")
		w.Header().Set("x-nr-routing", "auto")
		w.Header().Set("x-nr-funding-source", "credits")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"id":"msg-auto","content":[{"type":"text","text":"ok"}]}`))
	}))
	defer srv.Close()

	c, err := New(testKey, WithBaseURL(srv.URL+"/v1"), WithHTTPClient(srv.Client()))
	if err != nil {
		t.Fatalf("New: %v", err)
	}

	msgBody := map[string]any{
		"model":    "nrouter/auto",
		"messages": []any{map[string]any{"role": "user", "content": "hello"}},
	}
	for k, v := range extra {
		msgBody[k] = v
	}
	msgRes, err := c.Messages(context.Background(), msgBody)
	if err != nil {
		t.Fatalf("Messages: %v", err)
	}
	if msgRes.Meta.Model != "claude-haiku-4-5" || msgRes.Meta.Routing != "auto" || msgRes.Meta.FundingSource != "credits" {
		t.Errorf("Messages unexpected meta: %#v", msgRes.Meta)
	}

	respBody := map[string]any{
		"model": "nrouter/auto",
		"input": "hello",
	}
	for k, v := range extra {
		respBody[k] = v
	}
	respRes, err := c.Responses(context.Background(), respBody)
	if err != nil {
		t.Fatalf("Responses: %v", err)
	}
	if respRes.Meta.Model != "claude-haiku-4-5" || respRes.Meta.Routing != "auto" || respRes.Meta.FundingSource != "credits" {
		t.Errorf("Responses unexpected meta: %#v", respRes.Meta)
	}

	if len(paths) != 2 || paths[0] != "/v1/messages" || paths[1] != "/v1/responses" {
		t.Fatalf("unexpected paths: %#v", paths)
	}
	for i, b := range bodies {
		if b["model"] != "nrouter/auto" || b["nrouter_optimize"] != "cost" || b["nrouter_cost_band"] != "low" {
			t.Errorf("request %d unexpected auto wire fields: %#v", i, b)
		}
	}
}

func TestModelIDValidation(t *testing.T) {
	var seen []string
	client := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		seen = append(seen, r.URL.EscapedPath())
		jsonHandler(200, nil, map[string]any{
			"id":                strings.TrimPrefix(r.URL.Path, "/v1/models/"),
			"object":            "model",
			"created":           0,
			"owned_by":          "nrouter",
			"nrouter_endpoints": []string{"/v1/chat/completions"},
		})(w, r)
	})

	badIDs := []string{
		"",
		"  ",
		".",
		"..",
		"/openai/gpt-5.4-nano",
		"openai/gpt-5.4-nano/",
		"openai//gpt-5.4-nano",
		"openai/ /gpt-5.4-nano",
		"openai/../secret",
		"openai/%2e%2e/admin",
		"openai/%2E%2E/admin",
		"%2e",
		"%2e%2e",
		"openai/%2f/admin",
		"openai%2f..%2fadmin",
		"openai\\secret",
		"openai/%5c../admin",
		"openai/gpt?x=1",
		"openai/gpt%3Fx=1",
		"openai/gpt#frag",
		"openai/gpt%23frag",
		"openai/gpt\n",
		"openai/gpt\x00",
		"openai/gpt%00",
		"openai/gpt\x7f",
	}
	for _, bad := range badIDs {
		_, err := client.Model(context.Background(), bad)
		var e *Error
		if !errors.As(err, &e) || e.Kind != KindConfiguration {
			t.Fatalf("Model(%q) got err=%v; want KindConfiguration", bad, err)
		}
	}
	if len(seen) != 0 {
		t.Fatalf("expected zero network calls for invalid model IDs, saw %#v", seen)
	}

	if _, err := client.Model(context.Background(), "gpt-5.4-nano"); err != nil {
		t.Fatalf("single-segment model failed: %v", err)
	}
	if _, err := client.Model(context.Background(), "openai/gpt-5.4-nano"); err != nil {
		t.Fatalf("provider-qualified model failed: %v", err)
	}
	if len(seen) != 2 || seen[0] != "/models/gpt-5.4-nano" || seen[1] != "/models/openai/gpt-5.4-nano" {
		t.Fatalf("unexpected paths: %#v", seen)
	}
}

func TestCreateDecisionTypedValidationAndRoundTrip(t *testing.T) {
	seen := 0
	client := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		seen++
		if r.Method != http.MethodPost || r.URL.Path != "/decisions" {
			t.Fatalf("got %s %s; want POST /decisions", r.Method, r.URL.Path)
		}
		jsonHandler(200, map[string]string{
			"x-nr-request-id": "req_go_dec_1",
			"x-nr-host":       "google",
		}, map[string]any{
			"id":     "dec_go_1",
			"object": "decision",
			"model":  "google/gemini-decision-1",
			"answers": map[string]any{
				"damaged": map[string]any{"type": "noul", "probability": 0.95, "confidence": 0.98},
				"queue":   map[string]any{"type": "choice", "choice": "replacements", "probabilities": map[string]any{"billing": 0.05, "replacements": 0.95}, "confidence": 0.95},
				"sev":     map[string]any{"type": "rubric", "score": 1.9, "probabilities": map[string]any{"0": 0.1, "1": 0.9}, "confidence": 0.9},
			},
			"usage": map[string]any{"input_tokens": 42, "output_tokens": 0, "total_tokens": 42},
		})(w, r)
	})

	// Mutual exclusion of input and state must fail pre-egress
	_, err := client.CreateDecision(context.Background(), DecisionRequest{
		Model:     "typesafe/jev",
		Input:     "a",
		State:     "b",
		Questions: map[string]DecisionQuestion{"ok": NewNoulQuestion("ok?")},
	})
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Fatalf("expected KindConfiguration for both input+state, got %v", err)
	}
	if seen != 0 {
		t.Fatalf("expected 0 HTTP calls on validation error, got %d", seen)
	}

	// Choice with <2 options must fail pre-egress
	_, err = client.CreateDecision(context.Background(), DecisionRequest{
		Model:     "typesafe/jev",
		Input:     "a",
		Questions: map[string]DecisionQuestion{"q": NewChoiceQuestion("pick", map[string]string{"only": "one"})},
	})
	if !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Fatalf("expected KindConfiguration for 1-option choice, got %v", err)
	}

	res, err := client.CreateDecision(context.Background(), DecisionRequest{
		Model: "google/gemini-decision-1",
		Input: "Cracked handle",
		Questions: map[string]DecisionQuestion{
			"damaged": NewNoulQuestion("Physically damaged?"),
			"queue":   NewChoiceQuestion("Route", map[string]string{"billing": "Billing", "replacements": "Damaged"}),
			"sev":     NewRubricQuestion("Severity", []string{"0: None", "1: Severe"}),
		},
	})
	if err != nil {
		t.Fatalf("CreateDecision failed: %v", err)
	}
	if res.Body.ID != "dec_go_1" || res.Body.Answers["queue"].Choice != "replacements" || res.Meta.RequestID != "req_go_dec_1" {
		t.Fatalf("unexpected CreateDecision response: %#v", res)
	}
}

func decisionAsking(key string, q DecisionQuestion) DecisionRequest {
	return DecisionRequest{Model: "m", Input: "hi", Questions: map[string]DecisionQuestion{key: q}}
}

func decisionOptions(n int) map[string]string {
	out := make(map[string]string, n)
	for i := 0; i < n; i++ {
		out[fmt.Sprintf("o%d", i)] = "d"
	}
	return out
}

func decisionLevels(n int) []string {
	out := make([]string, n)
	for i := range out {
		out[i] = fmt.Sprintf("level %d", i)
	}
	return out
}

func decisionQuestions(n int) map[string]DecisionQuestion {
	out := make(map[string]DecisionQuestion, n)
	for i := 0; i < n; i++ {
		out[fmt.Sprintf("q%d", i)] = NewNoulQuestion("ok?")
	}
	return out
}

// covers: INV-MODEL-SERVING-SURFACE — one row per refusal in
// ValidateDecisionRequest; the fragment pins which rule fired.
func TestCreateDecisionRefusesEveryInvalidShapePreEgress(t *testing.T) {
	seen := 0
	client := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		seen++
		jsonHandler(200, nil, map[string]any{})(w, r)
	})
	ok := NewNoulQuestion("ok?")
	cases := []struct {
		name, fragment string
		req            DecisionRequest
	}{
		{"blank model", "non-empty model", DecisionRequest{Model: " ", Input: "hi", Questions: decisionQuestions(1)}},
		{"neither input nor state", "exactly one of input or state", DecisionRequest{Model: "m", Questions: decisionQuestions(1)}},
		{"no questions", "1..=1000 entries", DecisionRequest{Model: "m", Input: "hi"}},
		{"1001 questions", "1..=1000 entries", DecisionRequest{Model: "m", Input: "hi", Questions: decisionQuestions(1001)}},
		{"empty key", "1..=128 characters", decisionAsking("", ok)},
		{"129-character key", "1..=128 characters", decisionAsking(strings.Repeat("k", 129), ok)},
		{"blank instructions", "non-empty instructions", decisionAsking("q", NewNoulQuestion(" "))},
		{"unknown type", `unsupported type "essay"`, decisionAsking("q", DecisionQuestion{Type: "essay", Instructions: "x"})},
		{"256 options", "2..=255 criteria options", decisionAsking("q", NewChoiceQuestion("pick", decisionOptions(256)))},
		{"one nullable option", "2..=255 criteria options", decisionAsking("q", DecisionQuestion{Type: "choice", Instructions: "pick", Criteria: map[string]*string{"a": nil}})},
		{"one untyped option", "2..=255 criteria options", decisionAsking("q", DecisionQuestion{Type: "choice", Instructions: "pick", Criteria: map[string]any{"a": nil}})},
		{"slice choice criteria", "requires a criteria map", decisionAsking("q", DecisionQuestion{Type: "choice", Instructions: "pick", Criteria: []string{"a", "b"}})},
		{"one level", "2..=255 criteria levels", decisionAsking("q", NewRubricQuestion("rate", decisionLevels(1)))},
		{"256 levels", "2..=255 criteria levels", decisionAsking("q", NewRubricQuestion("rate", decisionLevels(256)))},
		{"one untyped level", "2..=255 criteria levels", decisionAsking("q", DecisionQuestion{Type: "score", Instructions: "rate", Criteria: []any{"low"}})},
		{"map rubric criteria", "requires a criteria slice", decisionAsking("q", DecisionQuestion{Type: "rubric", Instructions: "rate", Criteria: map[string]string{"a": "b"}})},
		{"blank level", "entries must be non-empty", decisionAsking("q", NewRubricQuestion("rate", []string{"low", " "}))},
		{"unencodable input", "not JSON-encodable", DecisionRequest{Model: "m", Input: make(chan int), Questions: decisionQuestions(1)}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			_, err := client.CreateDecision(context.Background(), tc.req)
			var e *Error
			if !errors.As(err, &e) || e.Kind != KindConfiguration || !strings.Contains(err.Error(), tc.fragment) {
				t.Fatalf("got %v; want KindConfiguration containing %q", err, tc.fragment)
			}
		})
	}
	var nilErr *Error
	if err := ValidateDecisionRequest(nil); !errors.As(err, &nilErr) || nilErr.Kind != KindConfiguration {
		t.Fatalf("nil request: got %v; want KindConfiguration", err)
	}
	if seen != 0 {
		t.Fatalf("a refused request reached the network %d time(s)", seen)
	}
}

func TestCreateDecisionSendsEveryFieldAndDecodesUsage(t *testing.T) {
	var body map[string]any
	client := newTestClient(t, func(w http.ResponseWriter, r *http.Request) {
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			t.Errorf("decode: %v", err)
		}
		jsonHandler(200, nil, map[string]any{
			"id": "dec", "object": "decision", "model": "served",
			"answers": map[string]any{"q": map[string]any{"type": "noul", "probability": 0.0, "confidence": 0.5}},
			"usage":   map[string]any{"input_tokens": 11, "output_tokens": 2, "total_tokens": 13, "cached_input_tokens": 5},
		})(w, r)
	})
	desc := "described"
	res, err := client.CreateDecision(context.Background(), DecisionRequest{
		Model: "m",
		State: map[string]any{"turn": 1},
		Questions: map[string]DecisionQuestion{
			strings.Repeat("k", 128): NewNoulQuestion("ok?"),
			"pick":                   {Type: "choice", Instructions: "pick", Criteria: map[string]*string{"a": &desc, "b": nil}},
			"rate":                   {Type: "score", Instructions: "rate", Criteria: []any{"low", "high"}},
		},
		User:              "usr_1",
		Metadata:          map[string]any{"ticket": "T-1"},
		NRouterHost:       "google",
		NRouterGuardrails: []string{"pii"},
	})
	if err != nil {
		t.Fatalf("CreateDecision: %v", err)
	}
	want := map[string]any{
		"model": "m",
		"state": map[string]any{"turn": 1.0},
		"questions": map[string]any{
			strings.Repeat("k", 128): map[string]any{"type": "noul", "instructions": "ok?"},
			"pick":                   map[string]any{"type": "choice", "instructions": "pick", "criteria": map[string]any{"a": "described", "b": nil}},
			"rate":                   map[string]any{"type": "score", "instructions": "rate", "criteria": []any{"low", "high"}},
		},
		"user":               "usr_1",
		"metadata":           map[string]any{"ticket": "T-1"},
		"nrouter_host":       "google",
		"nrouter_guardrails": []any{"pii"},
	}
	if !reflect.DeepEqual(body, want) {
		t.Fatalf("wire body\n got %#v\nwant %#v", body, want)
	}
	if got := res.Body.Usage; got != (DecisionUsage{InputTokens: 11, OutputTokens: 2, TotalTokens: 13, CachedInputTokens: 5}) {
		t.Fatalf("usage: %#v", got)
	}
	// A measured zero probability is not the same as an absent one.
	if p := res.Body.Answers["q"].Probability; p == nil || *p != 0 {
		t.Fatalf("probability 0.0 was lost: %v", p)
	}
	if res.Body.Answers["q"].Score != nil {
		t.Fatal("an absent score must stay nil")
	}

	for name, q := range map[string]DecisionQuestion{
		"255 options": NewChoiceQuestion("pick", decisionOptions(255)),
		"255 levels":  NewRubricQuestion("rate", decisionLevels(255)),
	} {
		req := decisionAsking("q", q)
		if err := ValidateDecisionRequest(&req); err != nil {
			t.Errorf("%s must be accepted: %v", name, err)
		}
	}
	if err := ValidateDecisionRequest(&DecisionRequest{Model: "m", Input: "hi", Questions: decisionQuestions(1000)}); err != nil {
		t.Errorf("1000 questions must be accepted: %v", err)
	}
}

func TestCreateDecisionSurfacesGatewayAndDecodeErrors(t *testing.T) {
	refused := newTestClient(t, jsonHandler(400, map[string]string{"x-nr-guardrails": "blocked"}, map[string]any{
		"error": map[string]any{"type": "guardrail_blocked", "code": "guardrail_blocked", "message": "blocked"},
	}))
	_, err := refused.CreateDecision(context.Background(), decisionAsking("q", NewNoulQuestion("ok?")))
	var e *Error
	if !errors.As(err, &e) || e.Kind != KindGuardrailBlocked {
		t.Fatalf("got %v; want KindGuardrailBlocked", err)
	}

	malformed := newTestClient(t, jsonHandler(200, nil, map[string]any{"answers": []any{"not a map"}}))
	if res, err := malformed.CreateDecision(context.Background(), decisionAsking("q", NewNoulQuestion("ok?"))); err == nil {
		t.Fatalf("a malformed answers field must not decode: %#v", res)
	}
}

// Every sibling SDK refuses more than two noul criteria before the request
// leaves the process, and the gateway accepts only the pair `true` / `false`.
func TestCreateDecisionRefusesMoreThanTwoNoulCriteria(t *testing.T) {
	req := decisionAsking("q", DecisionQuestion{Type: "noul", Instructions: "ok?", Criteria: decisionOptions(3)})
	var e *Error
	if err := ValidateDecisionRequest(&req); !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Fatalf("three noul criteria: got %v; want KindConfiguration", err)
	}
}

// An untyped slice must obey the same non-empty rule as []string.
func TestCreateDecisionRefusesBlankUntypedRubricLevel(t *testing.T) {
	req := decisionAsking("q", DecisionQuestion{Type: "rubric", Instructions: "rate", Criteria: []any{"low", " "}})
	var e *Error
	if err := ValidateDecisionRequest(&req); !errors.As(err, &e) || e.Kind != KindConfiguration {
		t.Fatalf("blank untyped level: got %v; want KindConfiguration", err)
	}
}

func TestTraceAndTraceStagesHeaders(t *testing.T) {
	if TraceHeader != "x-nr-trace" || TraceStagesHeader != "x-nr-trace-stages" {
		t.Fatalf("unexpected trace header constants: %q %q", TraceHeader, TraceStagesHeader)
	}
	var gotTrace, gotStages string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		gotTrace = r.Header.Get("x-nr-trace")
		gotStages = r.Header.Get("x-nr-trace-stages")
		jsonHandler(200, nil, map[string]any{"data": []any{}})(w, r)
	}))
	defer srv.Close()

	c, err := New(testKey, WithBaseURL(srv.URL), WithTrace(TraceLevelStages), WithTraceStages(TraceLevelOff))
	if err != nil {
		t.Fatalf("New failed: %v", err)
	}
	if c.Trace() != "stages" || c.TraceStages() != "off" {
		t.Fatalf("getters mismatch: trace=%q traceStages=%q", c.Trace(), c.TraceStages())
	}
	if _, err := c.Models(context.Background()); err != nil {
		t.Fatalf("Models failed: %v", err)
	}
	if gotTrace != "stages" || gotStages != "off" {
		t.Fatalf("wire headers mismatch: x-nr-trace=%q x-nr-trace-stages=%q", gotTrace, gotStages)
	}

	if _, err := New(testKey, WithTrace(TraceLevel("stages\r\nX-Inject: 1"))); err == nil {
		t.Fatal("expected CRLF trace to be rejected")
	}
	if _, err := New(testKey, WithTraceStages(TraceLevel("invalid"))); err == nil {
		t.Fatal("expected invalid traceStages to be rejected")
	}
}
