//! Typed errors, derived from `spec/nrouter-sdk-spec.json`.
//!
//! The gateway states a stable `code` in the error body. That code — not the
//! HTTP status alone — decides the variant, because two codes share 400 and two
//! share 429, and a caller reacts differently to each.

use std::fmt;

/// Why the gateway refused a request.
///
/// Variants map one-to-one to the `errors` block of the SDK spec. A code the
/// SDK does not know is preserved as [`NRouterError::Other`] rather than being
/// forced into a neighbouring variant — guessing here would tell a caller to
/// retry something permanent.
#[derive(Clone, PartialEq)]
#[allow(clippy::large_enum_variant)] // every payload variant is boxed below
pub enum NRouterError {
    /// `invalid_request` (400) — invalid JSON or request shape.
    Request(Box<ErrorBody>),
    /// `guardrail_blocked` (400) — a guardrail rule denied the request.
    GuardrailBlocked(Box<ErrorBody>),
    /// `invalid_api_key` (401) — virtual-key authentication refused.
    Authentication(Box<ErrorBody>),
    /// `insufficient_credits` (402) — the credit reserve failed. Top up.
    Credit(Box<ErrorBody>),
    /// A BUDGET ceiling (402), not a shortfall.
    ///
    /// Three conditions share 402 and two are budget ceilings, whose fix is the
    /// OPPOSITE of a credit shortfall's: raise the budget, not top up. Telling
    /// a customer whose budget is exhausted to add money is a wrong answer
    /// delivered confidently.
    BudgetExceeded(Box<ErrorBody>),
    /// `model_not_found` (404) — alias absent or invisible to this tenant.
    NotFound(Box<ErrorBody>),
    /// `rate_limit_exceeded` / `tpm_limit_exceeded` (429).
    RateLimit(Box<ErrorBody>),
    /// `credit_check_failed` / `service_unavailable` (503).
    Service(Box<ErrorBody>),
    /// A 403 about where a model, or nRouter itself, may be used:
    /// `model_unavailable_in_region`, `model_unavailable_for_organization`,
    /// `organization_details_required`, `nrouter_unavailable_in_region`.
    /// Never retryable; `code` names which.
    RegionUnavailable(Box<ErrorBody>),
    /// A code this SDK version does not know. Never re-classified.
    Other(Box<ErrorBody>),
    /// The request left this process and did not get an answer — DNS, TLS, a
    /// dropped connection, a timeout. Retryable.
    Transport(String),
    /// The SDK refused before sending anything: no key, or a key that is not
    /// shaped like an nRouter key.
    ///
    /// Separate from [`NRouterError::Transport`] on purpose. Both are raised
    /// locally, but this one is PERMANENT — a caller retrying on
    /// `is_retryable()` would spin forever without ever making a request.
    Configuration(String),
}

/// The parsed gateway error payload plus the metadata worth acting on.
#[derive(Clone, Default, PartialEq)]
pub struct ErrorBody {
    pub message: String,
    pub code: Option<String>,
    pub param: Option<String>,
    pub error_type: Option<String>,
    pub status: Option<u16>,
    pub request_id: Option<String>,
    /// Present on a 429: which limit measured the refusal. Never guessed —
    /// absent means the gateway did not say, and reporting a guess sends a
    /// customer to raise the wrong limit.
    pub limit_source: Option<String>,
    /// Present on a 401: the gateway's stable reason, e.g. `key_route_not_allowed`.
    pub auth_reason: Option<String>,
    /// Present on a 429 when the gateway supplied `retry-after`, in seconds.
    pub retry_after: Option<u64>,
    /// Posture of the guardrail chain when reported by the gateway.
    pub guardrails: Option<String>,
    /// Parsed response metadata when available.
    pub meta: Option<crate::meta::ResponseMeta>,
}

impl NRouterError {
    /// Classify a gateway refusal.
    ///
    /// Three signals, in order, because no single one is sufficient:
    ///
    /// 1. **`code`**, when present — the only thing that separates
    ///    `rate_limit_exceeded` from `tpm_limit_exceeded`. The gateway's WAF
    ///    and its upstream passthrough send one.
    /// 2. **status**, otherwise. The gateway's main error path
    ///    (`GatewayError::into_response`) emits `{"error":{"type","message"}}`
    ///    with **no code at all**, so this is the ordinary case, not the
    ///    fallback it looks like.
    /// 3. **the message**, to split the two 400s. `invalid_request` and
    ///    `guardrail_blocked` share a status, and with no code the message is
    ///    the only signal present — classifying every 400 as a request error
    ///    would make [`NRouterError::GuardrailBlocked`] unreachable, telling a
    ///    caller to fix a body that was never the problem.
    pub fn from_code(mut body: ErrorBody) -> Self {
        body.message = redact_keys(&body.message);
        let boxed = Box::new(body);
        let body = boxed;
        match body.code.as_deref() {
            Some("invalid_request")
            | Some("input_too_large")
            | Some("max_output_tokens_too_large")
            | Some("fallback_not_allowed")
            | Some("guardrail_not_found")
            | Some("guardrail_misconfigured")
            | Some("image_input_unsupported")
            | Some("pot_route_feature_unsupported")
            | Some("cost_band_unsatisfiable")
            | Some("waf_method_not_allowed")
            | Some("waf_uri_too_long")
            | Some("waf_malformed_path")
            | Some("waf_malformed_headers")
            | Some("waf_ambiguous_length")
            | Some("waf_headers_too_large")
            | Some("waf_unsupported_media_type")
            | Some("waf_body_too_large")
            | Some("waf_body_too_complex")
            | Some("waf_body_read_timeout")
            | Some("context_ceiling_missing")
            | Some("max_output_tokens_too_small")
            | Some("payload_too_large") => Self::Request(body),
            Some("guardrail_blocked") => Self::GuardrailBlocked(body),
            Some("invalid_api_key")
            | Some("company_sign_in_required")
            | Some("key_blocked")
            | Some("byok_credential_rejected") => Self::Authentication(body),
            Some("insufficient_credits")
            | Some("plan_allowance_exhausted")
            | Some("plan_required")
            | Some("insufficient_promo_credit")
            | Some("insufficient_hack_credit")
            | Some("byok_plan_required")
            | Some("card_required") => Self::Credit(body),
            Some("budget_exceeded") => Self::BudgetExceeded(body),
            Some("model_not_found") => Self::NotFound(body),
            Some("rate_limit_exceeded")
            | Some("tpm_limit_exceeded")
            | Some("pot_spend_limit_exceeded")
            | Some("byok_fair_use_exceeded")
            | Some("repeated_failed_request") => Self::RateLimit(body),
            Some("credit_check_failed")
            | Some("service_unavailable")
            | Some("rate_limit_unavailable")
            | Some("platform_maintenance")
            | Some("upstream_error") => Self::Service(body),
            Some("model_unavailable_in_region")
            | Some("model_unavailable_for_organization")
            | Some("organization_details_required")
            | Some("nrouter_unavailable_in_region") => Self::RegionUnavailable(body),
            // 403/404/409/502/504 codes intentionally kept on Other (non-retryable;
            // preserves exact code and status).
            Some("model_denied_by_org")
            | Some("model_denied_by_team")
            | Some("model_denied_by_key")
            | Some("model_not_on_key_host")
            | Some("host_not_allowed_for_key")
            | Some("byok_credential_unavailable")
            | Some("body_too_large")
            | Some("key_model_not_allowed")
            | Some("not_found")
            | Some("org_web_search_disabled")
            | Some("timeout") => Self::Other(body),
            Some(_) => Self::Other(body),
            None => match body.status {
                Some(400) => {
                    if body.guardrails.as_deref() == Some("blocked")
                        || body.error_type.as_deref() == Some("guardrail_blocked")
                        || body.message.to_lowercase().contains("guardrail")
                    {
                        Self::GuardrailBlocked(body)
                    } else {
                        Self::Request(body)
                    }
                }
                Some(405) | Some(408) | Some(413) | Some(414) | Some(415) | Some(422)
                | Some(431) => Self::Request(body),
                Some(401) => Self::Authentication(body),
                // A permission or credential-state refusal with no code: no
                // dedicated variant, so the base `Other` keeps the status.
                Some(403) | Some(409) => Self::Other(body),
                // The gateway's own wording is the only discriminator it gives
                // us, and it is stable: GatewayError::{BudgetExceeded,
                // ScopedBudgetExceeded} both start their Display with "budget".
                Some(402) => {
                    if body
                        .message
                        .trim_start()
                        .to_lowercase()
                        .starts_with("budget")
                    {
                        Self::BudgetExceeded(body)
                    } else {
                        Self::Credit(body)
                    }
                }
                // Scoped to MODELS. A 404 is also a missing video job, an
                // unknown MCP server or an unknown agent run; calling those
                // `model_not_found` is a wrong answer with a confident stable
                // code on it. Anything unidentifiable stays Other.
                Some(404) => {
                    if body.message.to_lowercase().contains("model") {
                        Self::NotFound(body)
                    } else {
                        Self::Other(body)
                    }
                }
                Some(429) => Self::RateLimit(body),
                Some(502) => {
                    if body.message.to_lowercase().contains("too large") {
                        Self::Other(body)
                    } else {
                        Self::Service(body)
                    }
                }
                // Gateway deadline expired: never classify as retryable Service
                // because a timed-out POST may already have executed and billed upstream.
                Some(504) => Self::Other(body),
                Some(503) => Self::Service(body),
                _ => Self::Other(body),
            },
        }
    }

    /// The gateway payload, when the request actually reached the gateway.
    pub fn body(&self) -> Option<&ErrorBody> {
        match self {
            Self::Request(b)
            | Self::GuardrailBlocked(b)
            | Self::Authentication(b)
            | Self::Credit(b)
            | Self::BudgetExceeded(b)
            | Self::NotFound(b)
            | Self::RateLimit(b)
            | Self::Service(b)
            | Self::RegionUnavailable(b)
            | Self::Other(b) => Some(b),
            Self::Transport(_) | Self::Configuration(_) => None,
        }
    }

    /// Parameter name in error when reported by gateway.
    pub fn param(&self) -> Option<&str> {
        self.body().and_then(|b| b.param.as_deref())
    }

    /// Error family/type when reported by gateway.
    pub fn error_type(&self) -> Option<&str> {
        self.body().and_then(|b| b.error_type.as_deref())
    }

    /// Request ID of the response when available.
    pub fn request_id(&self) -> Option<&str> {
        self.body().and_then(|b| b.request_id.as_deref())
    }

    /// Limit source when reported by gateway.
    pub fn limit_source(&self) -> Option<&str> {
        self.body().and_then(|b| b.limit_source.as_deref())
    }

    /// Auth reason when reported by gateway.
    pub fn auth_reason(&self) -> Option<&str> {
        self.body().and_then(|b| b.auth_reason.as_deref())
    }

    /// Guardrail posture when reported by gateway.
    pub fn guardrails(&self) -> Option<&str> {
        self.body().and_then(|b| b.guardrails.as_deref())
    }

    /// Response metadata when available.
    pub fn meta(&self) -> Option<&crate::meta::ResponseMeta> {
        self.body().and_then(|b| b.meta.as_ref())
    }

    /// Whether retrying the identical request could plausibly succeed.
    ///
    /// Deliberately false for every 4xx that names a permanent condition: a
    /// retry there burns quota and cannot change the answer.
    pub fn is_retryable(&self) -> bool {
        if let Some(body) = self.body() {
            // Never retry 504 timeout (double-bill hazard on POST), 408 waf_body_read_timeout,
            // or body_too_large (deterministic oversized upstream response).
            if matches!(
                body.code.as_deref(),
                Some(
                    "timeout"
                        | "waf_body_read_timeout"
                        | "body_too_large"
                        | "repeated_failed_request"
                )
            ) || matches!(body.status, Some(408 | 504))
            {
                return false;
            }
            if matches!(body.status, Some(425)) {
                return true;
            }
        }
        matches!(
            self,
            Self::RateLimit(_) | Self::Service(_) | Self::Transport(_)
        )
    }
}

fn is_word_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

fn is_jwt_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_' || b == b'-'
}

fn is_bearer_token_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'~' | b'+' | b'/' | b'-')
}

fn is_key_tail_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.')
}

fn is_meta_key_tail_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'.' | b'_' | b'|' | b'-')
}

/// Match `LLM\|[A-Za-z0-9._|-]{8,}` starting at `i`.
/// Returns the end byte offset when matched.
fn match_meta_key_at(s: &str, i: usize) -> Option<usize> {
    if !s[i..].starts_with("LLM|") {
        return None;
    }
    let bytes = s.as_bytes();
    let tail_start = i + 4;
    let mut j = tail_start;
    while j < bytes.len() && is_meta_key_tail_byte(bytes[j]) {
        j += 1;
    }
    if j - tail_start >= 8 {
        Some(j)
    } else {
        None
    }
}

/// Match `\bBearer\s+[A-Za-z0-9._~+/-]+=*` (case-insensitive) starting at `i`.
/// Returns the end byte offset when matched.
fn match_bearer_at(s: &str, i: usize) -> Option<usize> {
    let tail = s.get(i..)?;
    if !tail
        .get(..6)
        .is_some_and(|w| w.eq_ignore_ascii_case("bearer"))
    {
        return None;
    }
    let mut j = i + 6;
    let bytes = s.as_bytes();
    while j < bytes.len() {
        let ch = s[j..].chars().next()?;
        if !ch.is_whitespace() {
            break;
        }
        j += ch.len_utf8();
    }
    if j == i + 6 {
        return None;
    }
    let tok_start = j;
    if let Some(meta_end) = match_meta_key_at(s, tok_start) {
        return Some(meta_end);
    }
    while j < bytes.len() && is_bearer_token_byte(bytes[j]) {
        j += 1;
    }
    if j == tok_start {
        return None;
    }
    while j < bytes.len() && bytes[j] == b'=' {
        j += 1;
    }
    Some(j)
}

/// Match `\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+` starting at `i`.
/// Returns the end byte offset when matched.
fn match_jwt_at(s: &str, i: usize) -> Option<usize> {
    if !s[i..].starts_with("eyJ") {
        return None;
    }
    let bytes = s.as_bytes();
    let mut j = i + 3;
    let seg1_start = j;
    while j < bytes.len() && is_jwt_byte(bytes[j]) {
        j += 1;
    }
    if j - seg1_start < 10 || j >= bytes.len() || bytes[j] != b'.' {
        return None;
    }
    j += 1;
    let seg2_start = j;
    while j < bytes.len() && is_jwt_byte(bytes[j]) {
        j += 1;
    }
    if j - seg2_start < 10 || j >= bytes.len() || bytes[j] != b'.' {
        return None;
    }
    j += 1;
    let seg3_start = j;
    while j < bytes.len() && is_jwt_byte(bytes[j]) {
        j += 1;
    }
    if j > seg3_start {
        Some(j)
    } else {
        None
    }
}

/// Redacts nRouter keys, provider API keys, Meta LLM|* keys, Bearer tokens, and JWTs from arbitrary strings.
pub fn redact_keys(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let bytes = s.as_bytes();
    let mut i = 0;

    while i < bytes.len() {
        let at_word_boundary = i == 0 || !is_word_byte(bytes[i - 1]);

        if at_word_boundary {
            if let Some(end) = match_bearer_at(s, i) {
                out.push_str("Bearer [REDACTED]");
                i = end;
                continue;
            }
            if let Some(end) = match_jwt_at(s, i) {
                out.push_str("[REDACTED_JWT]");
                i = end;
                continue;
            }
        }

        if let Some(end) = match_meta_key_at(s, i) {
            out.push_str("LLM|***");
            i = end;
            continue;
        }

        if s[i..].starts_with("sk-") {
            if s[i..].starts_with("sk-nrouter-***") {
                out.push_str("sk-nrouter-***");
                i += "sk-nrouter-***".len();
                continue;
            }
            if s[i..].starts_with("sk-nrouter-") {
                out.push_str("sk-nrouter-***");
                let mut j = i + "sk-nrouter-".len();
                while j < bytes.len() && is_key_tail_byte(bytes[j]) {
                    j += 1;
                }
                i = j;
                continue;
            }
            if s[i..].starts_with("sk-***") {
                out.push_str("sk-***");
                i += "sk-***".len();
                continue;
            }
            let mut j = i + 3;
            while j < bytes.len() && is_key_tail_byte(bytes[j]) {
                j += 1;
            }
            if j - (i + 3) >= 4 {
                out.push_str("sk-***");
                i = j;
            } else {
                out.push_str("sk-");
                i += 3;
            }
            continue;
        }

        if bytes[i] < 0x80 {
            out.push(bytes[i] as char);
            i += 1;
        } else {
            let ch = s[i..].chars().next().expect("valid utf-8 boundary");
            out.push(ch);
            i += ch.len_utf8();
        }
    }
    out
}

/// Formats any NRouterError into a human-readable, log-safe diagnostic string,
/// masking all API keys.
pub fn format_error(err: &NRouterError) -> String {
    let mut parts = vec![match err {
        NRouterError::Request(_) => "[request]".to_string(),
        NRouterError::GuardrailBlocked(_) => "[guardrail_blocked]".to_string(),
        NRouterError::Authentication(_) => "[authentication]".to_string(),
        NRouterError::Credit(_) => "[credit]".to_string(),
        NRouterError::BudgetExceeded(_) => "[budget_exceeded]".to_string(),
        NRouterError::NotFound(_) => "[not_found]".to_string(),
        NRouterError::RateLimit(_) => "[rate_limit]".to_string(),
        NRouterError::Service(_) => "[service]".to_string(),
        NRouterError::RegionUnavailable(_) => "[region_unavailable]".to_string(),
        NRouterError::Other(_) => "[other]".to_string(),
        NRouterError::Transport(_) => "[transport]".to_string(),
        NRouterError::Configuration(_) => "[configuration]".to_string(),
    }];

    if let Some(b) = err.body() {
        if let Some(status) = b.status {
            parts.push(format!("HTTP {status}"));
        }
        if let Some(code) = &b.code {
            parts.push(format!("code={code}"));
        }
        if let Some(param) = &b.param {
            parts.push(format!("param={param}"));
        }
        if let Some(req_id) = &b.request_id {
            parts.push(format!("requestId={req_id}"));
        }
        if let Some(src) = &b.limit_source {
            parts.push(format!("limitSource={src}"));
        }
        if let Some(ra) = b.retry_after {
            parts.push(format!("retryAfter={ra}s"));
        }
        parts.push(format!(": {}", redact_keys(&b.message)));
    } else {
        parts.push(format!(": {}", redact_keys(&err.to_string())));
    }
    parts.join(" ")
}

/// Structured gateway error envelope.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ErrorEnvelope {
    pub code: Option<String>,
    pub message: Option<String>,
    pub param: Option<String>,
    pub error_type: Option<String>,
}

/// Parse a gateway JSON error body into a structured ErrorEnvelope with secret redaction.
pub fn parse_gateway_error_envelope(body: &serde_json::Value) -> ErrorEnvelope {
    let node = body.get("error").unwrap_or(body);
    ErrorEnvelope {
        code: node
            .get("code")
            .and_then(serde_json::Value::as_str)
            .map(str::to_owned),
        message: node
            .get("message")
            .and_then(serde_json::Value::as_str)
            .map(redact_keys),
        param: node
            .get("param")
            .and_then(serde_json::Value::as_str)
            .map(str::to_owned),
        error_type: node
            .get("type")
            .and_then(serde_json::Value::as_str)
            .map(str::to_owned),
    }
}

impl fmt::Debug for ErrorBody {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let msg = redact_keys(&self.message);
        let param = self.param.as_deref().map(redact_keys);
        let guardrails = self.guardrails.as_deref().map(redact_keys);
        f.debug_struct("ErrorBody")
            .field("message", &msg)
            .field("code", &self.code)
            .field("param", &param)
            .field("error_type", &self.error_type)
            .field("status", &self.status)
            .field("request_id", &self.request_id)
            .field("limit_source", &self.limit_source)
            .field("auth_reason", &self.auth_reason)
            .field("retry_after", &self.retry_after)
            .field("guardrails", &guardrails)
            .field("meta", &self.meta)
            .finish()
    }
}

impl fmt::Debug for NRouterError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Request(b) => f.debug_tuple("Request").field(b).finish(),
            Self::GuardrailBlocked(b) => f.debug_tuple("GuardrailBlocked").field(b).finish(),
            Self::Authentication(b) => f.debug_tuple("Authentication").field(b).finish(),
            Self::Credit(b) => f.debug_tuple("Credit").field(b).finish(),
            Self::BudgetExceeded(b) => f.debug_tuple("BudgetExceeded").field(b).finish(),
            Self::NotFound(b) => f.debug_tuple("NotFound").field(b).finish(),
            Self::RateLimit(b) => f.debug_tuple("RateLimit").field(b).finish(),
            Self::Service(b) => f.debug_tuple("Service").field(b).finish(),
            Self::RegionUnavailable(b) => f.debug_tuple("RegionUnavailable").field(b).finish(),
            Self::Other(b) => f.debug_tuple("Other").field(b).finish(),
            Self::Transport(m) => f.debug_tuple("Transport").field(&redact_keys(m)).finish(),
            Self::Configuration(m) => f
                .debug_tuple("Configuration")
                .field(&redact_keys(m))
                .finish(),
        }
    }
}

impl fmt::Display for NRouterError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Transport(m) => write!(f, "nRouter transport error: {}", redact_keys(m)),
            Self::Configuration(m) => write!(f, "nRouter configuration error: {}", redact_keys(m)),
            other => {
                let b = other.body().expect("non-transport variants carry a body");
                let msg = redact_keys(&b.message);
                match &b.code {
                    Some(code) => write!(f, "{} ({code})", msg),
                    None => write!(f, "{}", msg),
                }
            }
        }
    }
}

impl std::error::Error for NRouterError {}

/// Maximum allowable backoff in seconds (24 hours).
pub const MAX_RETRY_AFTER_SECONDS: u64 = 86400;

/// Parses an RFC 9110 Retry-After header value (delta-seconds or HTTP-date).
pub fn parse_retry_after(raw: Option<&str>) -> Option<u64> {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    parse_retry_after_at(raw, now)
}

/// Parses an RFC 9110 Retry-After header value relative to a given epoch timestamp in seconds.
pub fn parse_retry_after_at(raw: Option<&str>, now_epoch: u64) -> Option<u64> {
    let raw = raw?.trim();
    if raw.is_empty() {
        return None;
    }
    if let Ok(seconds) = raw.parse::<u64>() {
        return Some(seconds.min(MAX_RETRY_AFTER_SECONDS));
    }
    parse_http_date(raw).map(|epoch| {
        if epoch <= now_epoch {
            0
        } else {
            (epoch - now_epoch).min(MAX_RETRY_AFTER_SECONDS)
        }
    })
}

/// Computes a bounded jittered exponential backoff duration.
///
/// Honors `retry_after_seconds` as a server-mandated floor when present and > 0
/// (bounded only by `MAX_RETRY_AFTER_SECONDS`, never clamped to `max_delay`, and jittered upward).
/// Clamps `attempt` to 30 to prevent arithmetic overflow on `2^attempt`.
fn random_unit_f64() -> f64 {
    use std::collections::hash_map::RandomState;
    use std::hash::BuildHasher;
    // RandomState::new() draws fresh OS CSPRNG entropy per call, avoiding
    // wall-clock subsec_nanos correlation across concurrent burst retries.
    let bits = RandomState::new().hash_one(0u8);
    ((bits >> 11) as f64) / ((1u64 << 53) as f64)
}

pub fn compute_jittered_backoff(
    attempt: u32,
    base_delay: std::time::Duration,
    max_delay: std::time::Duration,
    retry_after_seconds: Option<u64>,
) -> std::time::Duration {
    let attempt = attempt.min(30);
    if let Some(ra) = retry_after_seconds {
        if ra > 0 {
            let bounded_secs = ra.min(MAX_RETRY_AFTER_SECONDS);
            let retry_dur = std::time::Duration::from_secs(bounded_secs);
            let factor = 1.0 + 0.5 * random_unit_f64();
            return std::time::Duration::from_secs_f64(retry_dur.as_secs_f64() * factor);
        }
    }

    let mult = 1u64 << attempt;
    let raw = base_delay.saturating_mul(mult as u32);
    let capped = raw.min(max_delay);
    let factor = 0.5 + 0.5 * random_unit_f64();
    std::time::Duration::from_secs_f64(capped.as_secs_f64() * factor)
}

fn days_in_month(year: i64, month: u32) -> u32 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if (year % 4 == 0 && year % 100 != 0) || (year % 400 == 0) {
                29
            } else {
                28
            }
        }
        _ => 0,
    }
}

fn parse_http_date(s: &str) -> Option<u64> {
    let parts: Vec<&str> = s.split_whitespace().collect();
    if parts.len() != 6 {
        return None;
    }
    if !parts[0].ends_with(',') {
        return None;
    }
    let day: u32 = parts[1].parse().ok()?;
    let month: u32 = match parts[2].to_ascii_lowercase().as_str() {
        "jan" => 1,
        "feb" => 2,
        "mar" => 3,
        "apr" => 4,
        "may" => 5,
        "jun" => 6,
        "jul" => 7,
        "aug" => 8,
        "sep" => 9,
        "oct" => 10,
        "nov" => 11,
        "dec" => 12,
        _ => return None,
    };
    let year: i64 = parts[3].parse().ok()?;
    if year < 1970 {
        return None;
    }
    let time_parts: Vec<&str> = parts[4].split(':').collect();
    if time_parts.len() != 3 {
        return None;
    }
    let hour: u32 = time_parts[0].parse().ok()?;
    let min: u32 = time_parts[1].parse().ok()?;
    let sec: u32 = time_parts[2].parse().ok()?;
    let max_day = days_in_month(year, month);
    if hour > 23 || min > 59 || sec > 60 || day == 0 || day > max_day {
        return None;
    }
    let days = days_from_civil(year, month, day)?;
    let total_secs = days as u64 * 86400 + hour as u64 * 3600 + min as u64 * 60 + sec as u64;
    Some(total_secs)
}

fn days_from_civil(y: i64, m: u32, d: u32) -> Option<i64> {
    let mut y = y;
    if m <= 2 {
        y -= 1;
    }
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = (y - era * 400) as u32;
    let m_adj = if m > 2 { m - 3 } else { m + 9 };
    let doy = (153 * m_adj + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe as i64 - 719468;
    if days >= 0 {
        Some(days)
    } else {
        None
    }
}
