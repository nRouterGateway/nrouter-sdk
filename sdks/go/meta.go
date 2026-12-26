package nrouter

import (
	"fmt"
	"math"
	"strconv"
	"strings"
)

// ResponseMeta is the per-request metadata the gateway reports on `x-nr-*`
// response headers.
//
// Every numeric field is a POINTER on purpose. The gateway omits a header
// rather than sending a placeholder, and the two that matter most are
// omissions: x-nr-request-cost is ABSENT when the model is unpriced — never
// "0" — and x-nr-response-cache-age is absent on a miss. A float64 zero value
// would render an unpriced request as free, which no enabled model is.
type ResponseMeta struct {
	// RequestID is present on every response; the join key for a spend row or
	// a support ticket.
	RequestID string

	// LatencyMs is the milliseconds the gateway measured from edge arrival to
	// response headers ready.
	//
	// TIME TO HEADERS, not time to the last byte: on a streamed response the
	// headers are ready before the first token, so this is never a
	// total-generation figure. Nil only when the header was absent or
	// unparseable — the edge stamps it on every response it produces.
	LatencyMs *uint64

	// TraceID is the gateway's OpenTelemetry trace id, empty when no valid
	// trace exists.
	//
	// A caller may SEND x-nr-trace-id (and x-nr-session-id) to correlate its
	// own spans; the gateway overwrites the response value with its own, so
	// join on this rather than assuming it echoes what was sent.
	TraceID string

	// Cost is the exact settled cost in USD. Nil when unpriced or funded by
	// byok. Never treat nil as 0.
	Cost *float64

	// CostStatus is "exact", "unpriced", "byok", or "pending" (a stream: the
	// cost arrives in the final usage chunk).
	CostStatus string

	// Model is the model that actually served the request, which is not
	// always the alias that was asked for.
	Model string

	// Host is the lowercase key of the host that served the request
	// (x-nr-host, e.g. "azure", "bedrock", "google", "deepinfra"). Empty on a
	// refusal before any provider call.
	Host string

	InputTokens      *uint64
	OutputTokens     *uint64
	TotalTokens      *uint64
	CacheReadTokens  *uint64
	CacheWriteTokens *uint64

	// LimitSource says which limit measured a 429: key, plan, team, user or
	// budget. Empty means the gateway did not say — never guess, or the
	// customer raises the wrong limit.
	LimitSource string

	// BudgetWarning is set when this request crossed a soft budget you
	// configured; the request still served. Its value is
	// "<scope> soft_budget <spend>/<ceiling>", e.g. "org soft_budget 80.00/100.00".
	BudgetWarning string

	// Guardrails is the posture of the PRE-CALL guardrail chain: "none",
	// "monitor", "redacted", "pass", "partial", "blocked" or "unavailable".
	// Compare it exactly and case-sensitively.
	//
	// "redacted" means an enforcing chain REWROTE part of the prompt (PII or
	// keyword redaction) before the provider saw it and the request then
	// served; "partial" means only that some content went uninspected, never
	// that anything was rewritten.
	//
	// Empty means the gateway made NO pre-call guardrail claim about this
	// response — a /v1/models call, a 200 on the free video collection routes
	// GET /v1/videos/{id} and GET /v1/videos/{id}/content, or an auth refusal
	// that never reached preflight — never "no guardrail applied", which is the
	// explicit "none". Published on every inference POST route and
	// /v1/messages/count_tokens with the seven closed-set tokens ("none",
	// "monitor", "pass", "redacted", "partial", "blocked", "unavailable"), and
	// stamped as "blocked" (400) or "unavailable" (503) when post-call output
	// guardrails withhold GET /v1/videos/{id} job metadata.
	//
	// Posture only, by design: the policy name, its id, the detector family,
	// the rule count and, for "partial", which channel went uninspected are all
	// deliberately withheld. A rule count moves when a policy moves, so a
	// caller watching it maps a tenant's controls without ever tripping one.
	Guardrails string

	// AuthReason is the gateway's stable reason for refusing a virtual key on
	// a 401, e.g. "key_route_not_allowed".
	AuthReason string

	// ResponseCache is "hit", "miss", or "bypass"; empty when the response cache did not
	// participate at all (unconfigured or disabled platform feature).
	ResponseCache string

	// ResponseCacheAge is whole seconds since a cached response was produced.
	// Set on hits only.
	ResponseCacheAge *uint64

	// FundingSource is how this response was funded.
	FundingSource string

	// ByokFallback is why a saved provider key attempt fell back to prepaid
	// credits when BYOK credit fallback is enabled (e.g. "credential_rejected",
	// "rate_limited", "plan_inactive"). Empty on every other response.
	ByokFallback string

	// PotFallback is why promo/hack credit did not fund a request charged to
	// prepaid credits under the organization's paid fallback (e.g. "pot_empty",
	// "window_day"). Empty on every other response.
	PotFallback string

	// AllowanceReset is when the current usage allowance resets.
	AllowanceReset *uint64

	// Compression is the prompt compression outcome: "applied", "not_requested",
	// "off", or "skipped" ("skipped" on cache hits; empty on refusals).
	Compression string

	// Routing is which chain entry answered: "direct" for the first entry,
	// "fallback:<n>" for the entry n fallbacks deep. Empty on cache hits and refusals.
	Routing string

	// Attempts is provider calls made for this request, retries and failovers
	// alike (>= 1). Nil on cache hits and refusals.
	Attempts *uint64

	// Intent is the top evaluated intent category if intent routing was requested.
	Intent string

	// ModelDeprecated is true when the served model carries a retirement date in
	// the gateway catalog, false when it does not, or nil when absent.
	ModelDeprecated *bool

	// DeprecationNotice is the human-readable retirement warning when
	// x-nr-model-deprecated is true.
	DeprecationNotice string
}

// GuardrailStatus is a closed-set wire token from the x-nr-guardrails response header.
type GuardrailStatus = string

const (
	GuardrailStatusNone        GuardrailStatus = "none"
	GuardrailStatusMonitor     GuardrailStatus = "monitor"
	GuardrailStatusRedacted    GuardrailStatus = "redacted"
	GuardrailStatusPass        GuardrailStatus = "pass"
	GuardrailStatusPartial     GuardrailStatus = "partial"
	GuardrailStatusBlocked     GuardrailStatus = "blocked"
	GuardrailStatusUnavailable GuardrailStatus = "unavailable"
)

// GuardrailStatusValues lists the closed set of x-nr-guardrails posture tokens.
var GuardrailStatusValues = []string{
	GuardrailStatusNone,
	GuardrailStatusMonitor,
	GuardrailStatusRedacted,
	GuardrailStatusPass,
	GuardrailStatusPartial,
	GuardrailStatusBlocked,
	GuardrailStatusUnavailable,
}

// CompressionStatus is a closed-set wire token from the x-nr-compression response header.
type CompressionStatus = string

const (
	CompressionStatusApplied      CompressionStatus = "applied"
	CompressionStatusNotRequested CompressionStatus = "not_requested"
	CompressionStatusOff          CompressionStatus = "off"
	CompressionStatusSkipped      CompressionStatus = "skipped"
)

// CompressionStatusValues lists the closed set of x-nr-compression outcome tokens.
var CompressionStatusValues = []string{
	CompressionStatusApplied,
	CompressionStatusNotRequested,
	CompressionStatusOff,
	CompressionStatusSkipped,
}

// ParseCompressionStatus validates value against the closed set of x-nr-compression tokens (case-sensitive).
func ParseCompressionStatus(value string) (CompressionStatus, bool) {
	switch value {
	case CompressionStatusApplied, CompressionStatusNotRequested, CompressionStatusOff, CompressionStatusSkipped:
		return value, true
	default:
		return "", false
	}
}

// HeaderNames lists every response header this SDK reads, exactly as the
// gateway spells them. Kept as data so callers can forward the same set
// through their own logging or tracing layer without retyping it.
var HeaderNames = []string{
	"x-nr-request-id",
	"x-nr-latency-ms",
	"x-nr-trace-id",
	"x-nr-request-cost",
	"x-nr-cost-status",
	"x-nr-model",
	"x-nr-host",
	"x-nr-input-tokens",
	"x-nr-output-tokens",
	"x-nr-total-tokens",
	"x-nr-cache-read-tokens",
	"x-nr-cache-write-tokens",
	"x-nr-limit-source",
	"x-nr-budget-warning",
	"x-nr-guardrails",
	"x-nr-auth-reason",
	"x-nr-response-cache",
	"x-nr-response-cache-age",
	"x-nr-funding-source",
	"x-nr-byok-fallback",
	"x-nr-pot-fallback",
	"x-nr-allowance-reset",
	"x-nr-compression",
	"x-nr-routing",
	"x-nr-attempts",
	"x-nr-intent",
	"x-nr-model-deprecated",
	"x-nr-deprecation-notice",
}

// MetaFromLookup builds ResponseMeta from any lowercase-name header lookup.
//
// An unparseable numeric header yields nil rather than a zero: a zero here
// would be indistinguishable from a real measured zero.
func MetaFromLookup(get func(string) string) ResponseMeta {
	num := func(name string) *uint64 {
		raw := get(name)
		if raw == "" {
			return nil
		}
		// No TrimSpace: MEASURED as dead. net/http strips optional whitespace
		// around a header value before Get returns it, and ParseUint rejects a
		// whitespace-only string, a negative and an out-of-range value on its
		// own. A mutation test proved it — deleting the trim changed no result.
		v, err := strconv.ParseUint(raw, 10, 64)
		if err != nil {
			return nil
		}
		return &v
	}
	flag := func(name string) *bool {
		switch strings.TrimSpace(get(name)) {
		case "true":
			t := true
			return &t
		case "false":
			f := false
			return &f
		default:
			return nil
		}
	}
	meta := ResponseMeta{
		RequestID: get("x-nr-request-id"),
		// num, not a raw read: the gateway sends whole milliseconds, so a
		// fractional or garbage value is a mangled header rather than a
		// latency a caller should chart.
		LatencyMs:         num("x-nr-latency-ms"),
		TraceID:           get("x-nr-trace-id"),
		CostStatus:        get("x-nr-cost-status"),
		Model:             get("x-nr-model"),
		Host:              get("x-nr-host"),
		InputTokens:       num("x-nr-input-tokens"),
		OutputTokens:      num("x-nr-output-tokens"),
		TotalTokens:       num("x-nr-total-tokens"),
		CacheReadTokens:   num("x-nr-cache-read-tokens"),
		CacheWriteTokens:  num("x-nr-cache-write-tokens"),
		LimitSource:       get("x-nr-limit-source"),
		BudgetWarning:     get("x-nr-budget-warning"),
		Guardrails:        get("x-nr-guardrails"),
		AuthReason:        get("x-nr-auth-reason"),
		ResponseCache:     get("x-nr-response-cache"),
		ResponseCacheAge:  num("x-nr-response-cache-age"),
		FundingSource:     get("x-nr-funding-source"),
		ByokFallback:      get("x-nr-byok-fallback"),
		PotFallback:       get("x-nr-pot-fallback"),
		AllowanceReset:    num("x-nr-allowance-reset"),
		Compression:       get("x-nr-compression"),
		Routing:           get("x-nr-routing"),
		Attempts:          num("x-nr-attempts"),
		Intent:            get("x-nr-intent"),
		ModelDeprecated:   flag("x-nr-model-deprecated"),
		DeprecationNotice: get("x-nr-deprecation-notice"),
	}
	if raw := get("x-nr-request-cost"); raw != "" {
		if v, err := strconv.ParseFloat(raw, 64); err == nil && isBillableAmount(v) && !isUnderflowZero(raw, v) {
			meta.Cost = &v
		}
	}
	return meta
}

// IsPriced reports whether the gateway priced this request exactly. It is
// deliberately not "Cost != nil": a cost with a status of "unpriced" is a
// contradiction the caller should not bill against.
func (m ResponseMeta) IsPriced() bool {
	return m.CostStatus == "exact" && m.Cost != nil && isBillableAmount(*m.Cost)
}

// BudgetWarningInfo contains structured soft budget warning details.
type BudgetWarningInfo struct {
	Scope   string
	Spend   float64
	Ceiling float64
}

// ParseBudgetWarning parses BudgetWarning into scope, spend, and ceiling.
func (m ResponseMeta) ParseBudgetWarning() *BudgetWarningInfo {
	if m.BudgetWarning == "" {
		return nil
	}
	var scope string
	var spend, ceiling float64
	n, err := fmt.Sscanf(m.BudgetWarning, "%s soft_budget %f/%f", &scope, &spend, &ceiling)
	if err != nil || n != 3 {
		return nil
	}
	if math.IsNaN(spend) || math.IsInf(spend, 0) || spend < 0 ||
		math.IsNaN(ceiling) || math.IsInf(ceiling, 0) || ceiling <= 0 {
		return nil
	}
	return &BudgetWarningInfo{
		Scope:   scope,
		Spend:   spend,
		Ceiling: ceiling,
	}
}

// IsCacheHit reports whether the response came from the response cache.
func (m ResponseMeta) IsCacheHit() bool {
	return m.ResponseCache == "hit"
}

// IsCacheMiss reports whether the response cache was queried but missed.
func (m ResponseMeta) IsCacheMiss() bool {
	return m.ResponseCache == "miss"
}

// IsCacheBypass reports whether the response cache was bypassed.
func (m ResponseMeta) IsCacheBypass() bool {
	return m.ResponseCache == "bypass"
}

// CacheAgeSeconds returns the cached age in seconds, or 0 if absent.
func (m ResponseMeta) CacheAgeSeconds() uint64 {
	if m.ResponseCacheAge != nil {
		return *m.ResponseCacheAge
	}
	return 0
}

// isBillableAmount rejects the values that are syntactically valid floats but
// are not amounts of money.
//
// strconv.ParseFloat accepts "NaN", "Inf", "+Inf" and "Infinity" with a nil
// error, so each one produced a non-nil Cost that a caller would bill against
// — and a NaN then poisons every sum it reaches, silently, forever. A negative
// is rejected for the same reason: the gateway never bills a negative amount,
// so a minus sign means corruption, and a negative quietly netted against a
// bill is worse than a missing one.
//
// A genuine 0 survives. The guard rejects nonsense, not small numbers.
//
// Found by porting this file to TypeScript: Number(”) === 0 forced the same
// question there, and asking it exposed that Go had the wider hole.
func isBillableAmount(v float64) bool {
	return !math.IsNaN(v) && !math.IsInf(v, 0) && v >= 0
}

// isUnderflowZero rejects positive subnormal literals such as "1e-999" that
// strconv.ParseFloat collapses to 0.0 (Rule #28: underflow is unknown, never $0).
func isUnderflowZero(raw string, v float64) bool {
	return v == 0 && strings.ContainsAny(raw, "123456789")
}

// ExtractTraceHeaders extracts trace routing headers (e.g. x-nr-request-id) from response metadata.
func ExtractTraceHeaders(meta ResponseMeta) map[string]string {
	out := make(map[string]string)
	if meta.RequestID != "" {
		out["x-nr-request-id"] = meta.RequestID
	}
	return out
}

// WithTraceContext returns a copy of headers with traceID and sessionID injected,
// returning an error if either contains CRLF control characters.
func WithTraceContext(headers map[string]string, traceID, sessionID string) (map[string]string, error) {
	if strings.ContainsAny(traceID, "\r\n") {
		return nil, fmt.Errorf("traceID must not contain CRLF characters")
	}
	if strings.ContainsAny(sessionID, "\r\n") {
		return nil, fmt.Errorf("sessionID must not contain CRLF characters")
	}
	out := make(map[string]string, len(headers)+2)
	for k, v := range headers {
		if !strings.ContainsAny(v, "\r\n") {
			out[k] = v
		}
	}
	if traceID != "" {
		out["x-nr-trace-id"] = traceID
	}
	if sessionID != "" {
		out["x-nr-session-id"] = sessionID
	}
	return out, nil
}
