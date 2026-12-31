package nrouter

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"regexp"
	"strings"
)

var (
	metaKeyRe    = regexp.MustCompile(`LLM\|[A-Za-z0-9._|-]{8,}`)
	nrouterKeyRe = regexp.MustCompile(`\bsk-nrouter-[A-Za-z0-9._-]{4,}`)
	genericKeyRe = regexp.MustCompile(`\bsk-[A-Za-z0-9._-]{6,}`)
	bearerRe     = regexp.MustCompile(`(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*`)
	jwtRe        = regexp.MustCompile(`\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+`)
)

// RedactKeys masks nRouter keys, provider API keys, Meta LLM|* keys, Bearer tokens, and JWTs in strings to prevent credential leaks.
func RedactKeys(s string) string {
	masked := metaKeyRe.ReplaceAllString(s, "LLM|***")
	masked = bearerRe.ReplaceAllString(masked, "Bearer [REDACTED]")
	masked = jwtRe.ReplaceAllString(masked, "[REDACTED_JWT]")
	masked = nrouterKeyRe.ReplaceAllString(masked, "sk-nrouter-***")
	return genericKeyRe.ReplaceAllStringFunc(masked, func(m string) string {
		if strings.HasPrefix(m, "sk-nrouter") {
			return m
		}
		return "sk-***"
	})
}

// Kind classifies why a request failed, one value per entry in the `errors`
// block of spec/nrouter-sdk-spec.json plus the two conditions that never
// reach the gateway.
type Kind string

const (
	// KindRequest is invalid_request (400) — invalid JSON or request shape.
	KindRequest Kind = "request"
	// KindGuardrailBlocked is guardrail_blocked (400) — a guardrail rule denied it.
	KindGuardrailBlocked Kind = "guardrail_blocked"
	// KindAuthentication is invalid_api_key (401); see ResponseMeta.AuthReason.
	KindAuthentication Kind = "authentication"
	// KindCredit is insufficient_credits (402) — the reserve failed, nothing spent.
	KindCredit Kind = "credit"
	// KindBudgetExceeded is a BUDGET ceiling (402), not a shortfall.
	//
	// Two conditions share 402 and their fixes are opposites: raise the
	// budget, versus top up the balance. Telling a customer whose budget is
	// exhausted to add money is a wrong answer delivered confidently.
	KindBudgetExceeded Kind = "budget_exceeded"
	// KindNotFound is model_not_found (404) — alias absent or invisible to this key.
	KindNotFound Kind = "not_found"
	// KindRateLimit is rate_limit_exceeded or tpm_limit_exceeded (429).
	KindRateLimit Kind = "rate_limit"
	// KindService is credit_check_failed or service_unavailable (503).
	KindService Kind = "service"
	// KindRegionUnavailable is a 403 about where a model, or nRouter itself, may
	// be used. Error.Code names which of the four; never retryable.
	KindRegionUnavailable Kind = "region_unavailable"
	// KindOther is a code this SDK version does not know. Never reclassified.
	KindOther Kind = "other"
	// KindTransport means the request left this process and got no answer —
	// DNS, TLS, a dropped connection, a timeout. Retryable.
	KindTransport Kind = "transport"
	// KindConfiguration means the SDK refused before sending anything: no key,
	// or a key not shaped like an nRouter key.
	//
	// Separate from KindTransport on purpose. Both are raised locally, but
	// this one is PERMANENT — a caller retrying on IsRetryable would spin
	// forever without ever making a request.
	KindConfiguration Kind = "configuration"
)

// Sentinels for errors.Is. Callers match on the condition, not on a string:
//
//	if errors.Is(err, nrouter.ErrRateLimit) { backOff() }
var (
	ErrRequest           = errors.New("nrouter: invalid request")
	ErrGuardrailBlocked  = errors.New("nrouter: guardrail blocked")
	ErrAuthentication    = errors.New("nrouter: authentication failed")
	ErrCredit            = errors.New("nrouter: insufficient credits")
	ErrBudgetExceeded    = errors.New("nrouter: budget exceeded")
	ErrNotFound          = errors.New("nrouter: model not found")
	ErrRateLimit         = errors.New("nrouter: rate limit exceeded")
	ErrService           = errors.New("nrouter: service unavailable")
	ErrRegionUnavailable = errors.New("nrouter: not available for this location or organization")
	ErrOther             = errors.New("nrouter: unrecognized gateway error")
	ErrTransport         = errors.New("nrouter: transport failure")
	ErrConfiguration     = errors.New("nrouter: configuration error")
)

var sentinels = map[Kind]error{
	KindRequest:           ErrRequest,
	KindGuardrailBlocked:  ErrGuardrailBlocked,
	KindAuthentication:    ErrAuthentication,
	KindCredit:            ErrCredit,
	KindBudgetExceeded:    ErrBudgetExceeded,
	KindNotFound:          ErrNotFound,
	KindRateLimit:         ErrRateLimit,
	KindService:           ErrService,
	KindRegionUnavailable: ErrRegionUnavailable,
	KindOther:             ErrOther,
	KindTransport:         ErrTransport,
	KindConfiguration:     ErrConfiguration,
}

// Error is every failure this SDK returns. Inspect it with errors.As.
type Error struct {
	Kind Kind
	// Message is the gateway's wording, or the local reason for a transport
	// or configuration failure.
	Message string
	// Code is the gateway's stable error code when it sent one. The gateway's
	// main error path sends {"error":{"type","message"}} with NO code, so an
	// empty Code is the ordinary case rather than an anomaly.
	Code string
	// Param indicates the specific parameter in error when reported by gateway.
	Param string
	// Type represents the family or category of error from the gateway.
	Type string
	// Status is the HTTP status, 0 when the request never reached the gateway.
	Status int
	// RequestID joins this failure to a gateway spend row or log line.
	RequestID string
	// LimitSource is which limit measured a 429. Empty means the gateway did
	// not say; never guessed.
	LimitSource string
	// AuthReason is the gateway's stable reason on a 401.
	AuthReason string
	// Guardrails is the posture of the guardrail chain when reported by the gateway.
	Guardrails string
	// RetryAfter is the Retry-After header in whole seconds, when sent. Both
	// RFC 9110 forms are accepted: delta-seconds and an HTTP-date, which
	// upstreams do send and the gateway relays unchanged.
	RetryAfter *uint64
	// Cause is the underlying error when one exists — a context cancellation,
	// a DNS failure, a TLS handshake. Exposed through Unwrap so
	// errors.Is(err, context.Canceled) keeps working through this type.
	Cause error
	// Meta is the parsed response metadata when available.
	Meta *ResponseMeta
}

func (e *Error) Error() string {
	msg := RedactKeys(e.Message)
	if e.Code != "" {
		return fmt.Sprintf("nrouter: %s (%s)", msg, e.Code)
	}
	return "nrouter: " + msg
}

// ErrorEnvelope represents a structured error returned by the gateway.
type ErrorEnvelope struct {
	Code    string `json:"code,omitempty"`
	Message string `json:"message,omitempty"`
	Param   string `json:"param,omitempty"`
	Type    string `json:"type,omitempty"`
}

// ParseGatewayErrorEnvelope safely extracts an ErrorEnvelope from JSON bytes.
func ParseGatewayErrorEnvelope(raw []byte) ErrorEnvelope {
	var envelope map[string]any
	if err := json.Unmarshal(raw, &envelope); err != nil {
		return ErrorEnvelope{Message: RedactKeys(string(raw))}
	}
	node := envelope
	if nested, ok := envelope["error"].(map[string]any); ok {
		node = nested
	}
	msg, _ := node["message"].(string)
	code, _ := node["code"].(string)
	param, _ := node["param"].(string)
	errType, _ := node["type"].(string)

	return ErrorEnvelope{
		Code:    code,
		Message: RedactKeys(msg),
		Param:   param,
		Type:    errType,
	}
}

// SafeJSONUnmarshal unmarshals raw JSON bytes with number preservation and syntax validation.
func SafeJSONUnmarshal(raw []byte, v any) error {
	if len(bytes.TrimSpace(raw)) == 0 {
		return errors.New("empty JSON payload")
	}
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.UseNumber()
	return dec.Decode(v)
}

// FormatError formats any error into a human-readable, log-safe diagnostic string,
// masking all API keys.
func FormatError(err error) string {
	if err == nil {
		return ""
	}
	var nrErr *Error
	if errors.As(err, &nrErr) {
		parts := []string{fmt.Sprintf("[%s]", nrErr.Kind)}
		if nrErr.Status > 0 {
			parts = append(parts, fmt.Sprintf("HTTP %d", nrErr.Status))
		}
		if nrErr.Code != "" {
			parts = append(parts, "code="+nrErr.Code)
		}
		if nrErr.Param != "" {
			parts = append(parts, "param="+nrErr.Param)
		}
		if nrErr.RequestID != "" {
			parts = append(parts, "requestId="+nrErr.RequestID)
		}
		if nrErr.LimitSource != "" {
			parts = append(parts, "limitSource="+nrErr.LimitSource)
		}
		if nrErr.RetryAfter != nil {
			parts = append(parts, fmt.Sprintf("retryAfter=%ds", *nrErr.RetryAfter))
		}
		parts = append(parts, ": "+RedactKeys(nrErr.Message))
		return RedactKeys(strings.Join(parts, " "))
	}
	return RedactKeys(err.Error())
}

// Unwrap exposes the sentinel so errors.Is matches on the condition, AND the
// underlying cause so errors.Is(err, context.Canceled) still matches through
// it. Multi-error Unwrap needs Go 1.20; go.mod declares 1.21.
func (e *Error) Unwrap() []error {
	sentinel := sentinels[e.Kind]
	switch {
	case sentinel != nil && e.Cause != nil:
		return []error{sentinel, e.Cause}
	case sentinel != nil:
		return []error{sentinel}
	case e.Cause != nil:
		return []error{e.Cause}
	}
	return nil
}

// IsRetryable reports whether retrying the identical request could plausibly
// succeed. Deliberately false for every 4xx naming a permanent condition: a
// retry there burns quota and cannot change the answer.
//
// A cancelled or expired context is never retryable whatever its Kind — the
// caller asked to stop, and a retry loop that ignores that spins past the
// deadline it was told to respect.
func (e *Error) IsRetryable() bool {
	if errors.Is(e.Cause, context.Canceled) || errors.Is(e.Cause, context.DeadlineExceeded) {
		return false
	}
	// Never retry 504 timeout (double-bill hazard on POST), 408 waf_body_read_timeout,
	// or body_too_large (deterministic oversized upstream response).
	if e.Code == "timeout" || e.Code == "waf_body_read_timeout" || e.Code == "body_too_large" ||
		e.Code == "repeated_failed_request" ||
		e.Status == 408 || e.Status == 504 {
		return false
	}
	if e.Status == 425 {
		return true
	}
	return e.Kind == KindRateLimit || e.Kind == KindService || e.Kind == KindTransport
}

func configErr(format string, args ...any) *Error {
	return &Error{Kind: KindConfiguration, Message: RedactKeys(fmt.Sprintf(format, args...))}
}

func transportErr(format string, args ...any) *Error {
	return &Error{Kind: KindTransport, Message: RedactKeys(fmt.Sprintf(format, args...))}
}

// classify turns a gateway refusal into a Kind.
//
// Three signals, in order, because no single one is sufficient:
//
//  1. Code, when present — the only thing separating rate_limit_exceeded from
//     tpm_limit_exceeded. The gateway's WAF and its upstream passthrough send one.
//  2. Status, otherwise. The gateway's main error path emits no code at all,
//     so this is the ordinary route, not the fallback it looks like.
//  3. The message, to split the two 400s and the two 402s. Classifying every
//     400 as a request error makes KindGuardrailBlocked unreachable, telling a
//     caller to fix a body that was never the problem.
func classify(code, errType, guardrails, message string, status int) Kind {
	if code == "" && knownErrorCode(errType) {
		code = errType
	}
	switch code {
	// All but the first are PRE-EGRESS refusals: the gateway named
	// what the caller sent and refused it before any provider call, so nothing
	// was reserved and nothing was spent, and a retry of the identical body is
	// refused identically. They MUST be listed: an unrecognized code returns
	// KindOther below and never reaches the status dispatch, so leaving them
	// out is a real misclassification, not merely a missing name.
	case "invalid_request",
		"input_too_large",
		"max_output_tokens_too_large",
		"max_output_tokens_too_small",
		"context_ceiling_missing",
		"fallback_not_allowed",
		"guardrail_not_found",
		"guardrail_misconfigured",
		"image_input_unsupported",
		"pot_route_feature_unsupported",
		"cost_band_unsatisfiable",
		"payload_too_large",
		"waf_method_not_allowed",
		"waf_uri_too_long",
		"waf_malformed_path",
		"waf_malformed_headers",
		"waf_ambiguous_length",
		"waf_headers_too_large",
		"waf_unsupported_media_type",
		"waf_body_too_large",
		"waf_body_too_complex",
		"waf_body_read_timeout":
		return KindRequest
	case "guardrail_blocked":
		return KindGuardrailBlocked
	case "invalid_api_key", "byok_credential_rejected", "company_sign_in_required", "key_blocked":
		return KindAuthentication
	case "insufficient_credits", "plan_allowance_exhausted", "plan_required",
		"insufficient_promo_credit", "insufficient_hack_credit", "byok_plan_required",
		"card_required":
		return KindCredit
	case "budget_exceeded":
		return KindBudgetExceeded
	case "model_not_found":
		return KindNotFound
	case "rate_limit_exceeded", "tpm_limit_exceeded", "pot_spend_limit_exceeded",
		"byok_fair_use_exceeded", "repeated_failed_request":
		return KindRateLimit
	case "credit_check_failed", "service_unavailable", "rate_limit_unavailable",
		"platform_maintenance", "upstream_error":
		return KindService
	case "model_unavailable_in_region", "model_unavailable_for_organization",
		"organization_details_required", "nrouter_unavailable_in_region":
		return KindRegionUnavailable
	case "model_denied_by_org", "model_denied_by_team", "model_denied_by_key",
		"model_not_on_key_host", "host_not_allowed_for_key",
		"byok_credential_unavailable", "body_too_large", "key_model_not_allowed",
		"not_found", "org_web_search_disabled", "timeout":
		// 403/404/409/502/504 codes intentionally kept on KindOther (non-retryable;
		// preserves exact code and HTTP status on Error).
		return KindOther
	case "":
		// fall through to status dispatch below
	default:
		return KindOther
	}

	lower := strings.ToLower(message)
	switch status {
	case 400:
		if guardrails == "blocked" || errType == "guardrail_blocked" || strings.Contains(lower, "guardrail") {
			return KindGuardrailBlocked
		}
		return KindRequest
	case 405, 408, 413, 414, 415, 422, 431:
		return KindRequest
	case 401:
		return KindAuthentication
	case 402:
		// The gateway's own wording is the only discriminator it gives us, and
		// it is stable: GatewayError::{BudgetExceeded, ScopedBudgetExceeded}
		// both begin their Display with "budget".
		if strings.HasPrefix(strings.TrimSpace(lower), "budget") {
			return KindBudgetExceeded
		}
		return KindCredit
	case 403, 409:
		// A permission or credential-state refusal with no code: the base kind keeps the status.
		return KindOther
	case 404:
		// Scoped to MODELS. A 404 is also a missing video job, an unknown MCP
		// server or an unknown agent run; calling those model_not_found is a
		// wrong answer with a confident stable code on it.
		if strings.Contains(lower, "model") {
			return KindNotFound
		}
		return KindOther
	case 425:
		return KindService
	case 429:
		return KindRateLimit
	case 502:
		// The gateway's ORDINARY upstream-failure status. GatewayError maps
		// Upstream, UpstreamService, Sandbox and SandboxError to 502
		// (src/errors.rs), every one of them transient, and leaving them
		// KindOther made a provider blip non-retryable.
		//
		// UpstreamBodyTooLarge shares that 502 and is NOT transient: the same
		// request produces the same oversized response forever. Its code
		// (`body_too_large`) maps to KindOther above; for legacy codeless 502s
		// its customer message ("the upstream response was too large to process")
		// keeps it on KindOther.
		if strings.Contains(lower, "too large") {
			return KindOther
		}
		return KindService
	case 504:
		// Gateway deadline expired: never classify as retryable KindService
		// because a timed-out POST may already have executed and billed upstream.
		return KindOther
	case 503:
		return KindService
	}
	return KindOther
}
