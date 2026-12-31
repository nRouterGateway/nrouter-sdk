//! The gateway contract this SDK must keep, asserted against the values in
//! `spec/nrouter-sdk-spec.json`. These are the assertions that make "the
//! gateway works across every SDK" checkable rather than asserted.

use nrouter::errors::{ErrorBody, NRouterError};
use nrouter::meta::{BudgetWarningInfo, ResponseMeta, HEADER_NAMES};
use nrouter::{resolve_api_key, DEFAULT_BASE_URL, ENV_KEY, KEY_PREFIX};

fn body(code: &str) -> ErrorBody {
    ErrorBody {
        message: "boom".into(),
        code: Some(code.into()),
        status: None,
        ..Default::default()
    }
}

#[test]
fn constants_match_the_spec() {
    assert_eq!(DEFAULT_BASE_URL, "https://api.nrouter.ai/v1");
    assert_eq!(ENV_KEY, "NROUTER_API_KEY");
    assert_eq!(KEY_PREFIX, "sk-nrouter-");
}

#[test]
fn every_spec_header_is_read() {
    for name in [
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
        "x-nr-auth-reason",
        "x-nr-response-cache",
        "x-nr-response-cache-age",
        "x-nr-compression",
        "x-nr-routing",
        "x-nr-attempts",
        "x-nr-intent",
        "x-nr-budget-warning",
        "x-nr-guardrails",
        "x-nr-funding-source",
        "x-nr-byok-fallback",
        "x-nr-pot-fallback",
        "x-nr-allowance-reset",
        "x-nr-model-deprecated",
        "x-nr-deprecation-notice",
    ] {
        assert!(
            HEADER_NAMES.contains(&name),
            "{name} is not read by this SDK"
        );
    }
}

#[test]
fn latency_and_trace_reach_the_metadata() {
    // Both are advertised in HEADER_NAMES, so both owe a real parse site — a
    // name in that list the parser ignores is a promise the SDK does not keep.
    let meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-latency-ms" => Some("318".into()),
        "x-nr-trace-id" => Some("4bf92f3577b34da6a3ce929d0e0e4736".into()),
        _ => None,
    });
    assert_eq!(meta.latency_ms, Some(318));
    assert_eq!(
        meta.trace_id.as_deref(),
        Some("4bf92f3577b34da6a3ce929d0e0e4736")
    );

    // Whole milliseconds only. A fractional or garbage value is a mangled
    // header, not a latency a caller should chart.
    for hostile in ["4.5", "not-a-number", "-1", ""] {
        let meta = ResponseMeta::from_lookup(|n| match n {
            "x-nr-latency-ms" => Some(hostile.into()),
            _ => None,
        });
        assert_eq!(meta.latency_ms, None, "x-nr-latency-ms: {hostile:?}");
    }
}

// covers: SDK-10
#[test]
fn each_gateway_code_maps_to_its_variant() {
    for (code, want) in [
        ("invalid_request", "Request"),
        ("guardrail_blocked", "GuardrailBlocked"),
        ("invalid_api_key", "Authentication"),
        ("insufficient_credits", "Credit"),
        ("budget_exceeded", "BudgetExceeded"),
        ("model_not_found", "NotFound"),
        ("rate_limit_exceeded", "RateLimit"),
        ("repeated_failed_request", "RateLimit"),
        ("tpm_limit_exceeded", "RateLimit"),
        ("credit_check_failed", "Service"),
        ("service_unavailable", "Service"),
        ("cost_band_unsatisfiable", "Request"),
        ("fallback_not_allowed", "Request"),
        // An unknown id in `nrouter_guardrails` is a request error, never a block.
        ("guardrail_not_found", "Request"),
        ("image_input_unsupported", "Request"),
        ("model_unavailable_in_region", "RegionUnavailable"),
        ("model_unavailable_for_organization", "RegionUnavailable"),
        ("organization_details_required", "RegionUnavailable"),
        ("nrouter_unavailable_in_region", "RegionUnavailable"),
        ("model_denied_by_org", "Other"),
        ("model_denied_by_team", "Other"),
        ("model_denied_by_key", "Other"),
        // Key default host in `only` mode (403, $0).
        ("model_not_on_key_host", "Other"),
        ("host_not_allowed_for_key", "Other"),
        // Promotional and hackathon pot refusals.
        ("insufficient_promo_credit", "Credit"),
        ("insufficient_hack_credit", "Credit"),
        ("pot_spend_limit_exceeded", "RateLimit"),
        ("pot_route_feature_unsupported", "Request"),
        // BYOK refusals.
        ("byok_plan_required", "Credit"),
        // No card on file for the organization (402, every plan).
        ("card_required", "Credit"),
        ("byok_fair_use_exceeded", "RateLimit"),
        ("byok_credential_rejected", "Authentication"),
        ("byok_credential_unavailable", "Other"),
        ("rate_limit_unavailable", "Service"),
        // Pre-authentication edge WAF refusals.
        ("waf_method_not_allowed", "Request"),
        ("waf_uri_too_long", "Request"),
        ("waf_malformed_path", "Request"),
        ("waf_malformed_headers", "Request"),
        ("waf_ambiguous_length", "Request"),
        ("waf_headers_too_large", "Request"),
        ("waf_unsupported_media_type", "Request"),
        ("waf_body_too_large", "Request"),
        ("waf_body_too_complex", "Request"),
        ("waf_body_read_timeout", "Request"),
    ] {
        let got = match NRouterError::from_code(body(code)) {
            NRouterError::Request(_) => "Request",
            NRouterError::GuardrailBlocked(_) => "GuardrailBlocked",
            NRouterError::Authentication(_) => "Authentication",
            NRouterError::Credit(_) => "Credit",
            NRouterError::BudgetExceeded(_) => "BudgetExceeded",
            NRouterError::NotFound(_) => "NotFound",
            NRouterError::RateLimit(_) => "RateLimit",
            NRouterError::Service(_) => "Service",
            NRouterError::RegionUnavailable(_) => "RegionUnavailable",
            NRouterError::Other(_) => "Other",
            NRouterError::Transport(_) => "Transport",
            NRouterError::Configuration(_) => "Configuration",
        };
        assert_eq!(got, want, "code {code} mapped to {got}, expected {want}");
    }

    // Verify pot funding headers and 429 pot_spend_limit_exceeded with x-nr-limit-source: pot_window.
    let promo_meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-funding-source" => Some("promo".into()),
        _ => None,
    });
    assert_eq!(promo_meta.funding_source.as_deref(), Some("promo"));
    assert_eq!(promo_meta.pot_fallback, None);

    let pot_meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-request-id" => Some("req-pot-win-rs".into()),
        "x-nr-limit-source" => Some("pot_window".into()),
        "x-nr-funding-source" => Some("credits".into()),
        "x-nr-pot-fallback" => Some("window_day".into()),
        _ => None,
    });
    assert_eq!(pot_meta.limit_source.as_deref(), Some("pot_window"));
    assert_eq!(pot_meta.funding_source.as_deref(), Some("credits"));
    assert_eq!(pot_meta.pot_fallback.as_deref(), Some("window_day"));
    let pot_err = NRouterError::from_code(ErrorBody {
        message: "Daily promotional credit spend limit reached".into(),
        code: Some("pot_spend_limit_exceeded".into()),
        status: Some(429),
        request_id: pot_meta.request_id.clone(),
        limit_source: pot_meta.limit_source.clone(),
        ..Default::default()
    });
    assert!(matches!(pot_err, NRouterError::RateLimit(_)));
    assert_eq!(
        pot_err.body().and_then(|b| b.limit_source.as_deref()),
        Some("pot_window")
    );
    assert!(pot_err.is_retryable());
}

#[test]
fn an_unknown_code_is_never_reclassified() {
    // Forcing an unrecognised code into a neighbouring variant is how a caller
    // is told to retry something permanent.
    assert!(matches!(
        NRouterError::from_code(body("some_future_code")),
        NRouterError::Other(_)
    ));
}

#[test]
fn only_transient_failures_are_retryable() {
    assert!(NRouterError::from_code(body("rate_limit_exceeded")).is_retryable());
    assert!(NRouterError::from_code(body("service_unavailable")).is_retryable());
    assert!(NRouterError::from_code(body("rate_limit_unavailable")).is_retryable());
    assert!(NRouterError::Transport("dns".into()).is_retryable());
    // A local configuration failure is PERMANENT. Marking it retryable makes a
    // caller's retry loop spin forever without ever making a request.
    assert!(!NRouterError::Configuration("no key".into()).is_retryable());

    for permanent in [
        "invalid_request",
        "guardrail_blocked",
        "invalid_api_key",
        "insufficient_credits",
        "model_not_found",
        "cost_band_unsatisfiable",
        "fallback_not_allowed",
        "image_input_unsupported",
        "model_unavailable_in_region",
        "model_unavailable_for_organization",
        "organization_details_required",
        "nrouter_unavailable_in_region",
        "model_denied_by_org",
        "model_denied_by_team",
        "model_denied_by_key",
        "model_not_on_key_host",
        "host_not_allowed_for_key",
    ] {
        assert!(
            !NRouterError::from_code(body(permanent)).is_retryable(),
            "{permanent} must not be advertised as retryable"
        );
    }
}

#[test]
fn an_unpriced_response_reports_no_cost_rather_than_zero() {
    let meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-cost-status" => Some("unpriced".into()),
        "x-nr-request-id" => Some("req_1".into()),
        _ => None,
    });
    assert_eq!(meta.cost, None, "unpriced must not become a number");
    assert!(!meta.is_priced());
    assert_eq!(meta.request_id.as_deref(), Some("req_1"));
}

#[test]
fn a_priced_response_parses_its_numbers() {
    let meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-request-cost" => Some("0.00042".into()),
        "x-nr-cost-status" => Some("exact".into()),
        "x-nr-input-tokens" => Some("11".into()),
        "x-nr-output-tokens" => Some("22".into()),
        "x-nr-response-cache" => Some("hit".into()),
        "x-nr-response-cache-age" => Some("7".into()),
        "x-nr-budget-warning" => Some("org soft_budget 80.00/100.00".into()),
        "x-nr-guardrails" => Some("pass".into()),
        _ => None,
    });
    assert_eq!(meta.cost, Some(0.00042));
    assert!(meta.is_priced());
    assert!(meta.is_cache_hit());
    assert!(!meta.is_cache_miss());
    assert!(!meta.is_cache_bypass());
    assert_eq!(meta.input_tokens, Some(11));
    assert_eq!(meta.output_tokens, Some(22));
    assert_eq!(meta.response_cache.as_deref(), Some("hit"));
    assert_eq!(meta.response_cache_age, Some(7));

    let bypass_meta = ResponseMeta::from_lookup(|n| match n {
        "x-nr-response-cache" => Some("bypass".into()),
        _ => None,
    });
    assert_eq!(bypass_meta.response_cache.as_deref(), Some("bypass"));
    assert!(bypass_meta.is_cache_bypass());
    assert!(!bypass_meta.is_cache_hit());
    assert!(!bypass_meta.is_cache_miss());
    assert_eq!(bypass_meta.response_cache_age, None);
    assert_eq!(bypass_meta.cache_age_seconds(), 0);
    assert_eq!(
        meta.budget_warning.as_deref(),
        Some("org soft_budget 80.00/100.00")
    );
    let parsed_warning = meta.parse_budget_warning();
    assert_eq!(
        parsed_warning,
        Some(BudgetWarningInfo {
            scope: "org".into(),
            spend: 80.0,
            ceiling: 100.0,
        })
    );
    assert_eq!(meta.guardrails.as_deref(), Some("pass"));
}

#[test]
fn a_key_without_the_prefix_is_refused_before_any_request() {
    assert!(matches!(
        resolve_api_key(Some("sk-openai-nope")),
        Err(NRouterError::Configuration(_))
    ));
    assert!(resolve_api_key(Some("")).is_err() || std::env::var(ENV_KEY).is_ok());
    assert_eq!(
        resolve_api_key(Some("sk-nrouter-abc")).unwrap(),
        "sk-nrouter-abc"
    );
}

#[test]
fn a_codeless_400_is_split_on_the_message() {
    // The gateway's main error path emits {"error":{"type","message"}} with NO
    // code, so this is the ordinary shape — not an edge case. Classifying every
    // codeless 400 as a request error makes GuardrailBlocked unreachable and
    // tells a caller to fix a body that was never the problem.
    let guardrail = ErrorBody {
        message: "blocked by guardrail 'pii'".into(),
        code: None,
        status: Some(400),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(guardrail),
        NRouterError::GuardrailBlocked(_)
    ));

    let malformed = ErrorBody {
        message: "invalid request: messages must be an array".into(),
        code: None,
        status: Some(400),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(malformed),
        NRouterError::Request(_)
    ));
}

#[test]
fn a_code_still_wins_over_the_status_when_the_gateway_sends_one() {
    // The WAF and the upstream passthrough do send a code; it must beat the
    // status, since status alone cannot separate the two 429s.
    let body = ErrorBody {
        message: "slow down".into(),
        code: Some("tpm_limit_exceeded".into()),
        status: Some(429),
        ..Default::default()
    };
    match NRouterError::from_code(body) {
        NRouterError::RateLimit(b) => assert_eq!(b.code.as_deref(), Some("tpm_limit_exceeded")),
        other => panic!("expected RateLimit, got {other:?}"),
    }
}

#[test]
fn a_codeless_status_the_sdk_does_not_know_stays_other() {
    let body = ErrorBody {
        message: "teapot".into(),
        code: None,
        status: Some(418),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(body),
        NRouterError::Other(_)
    ));
}

#[test]
fn a_402_card_required_is_a_credit_error() {
    let card = ErrorBody {
        message: "add a card to this organization's billing to use the API".into(),
        code: Some("card_required".into()),
        status: Some(402),
        ..Default::default()
    };
    match NRouterError::from_code(card) {
        NRouterError::Credit(b) => {
            assert_eq!(b.code.as_deref(), Some("card_required"));
            assert_eq!(b.status, Some(402));
        }
        other => panic!("card_required must classify as Credit, got {other:?}"),
    }
}

#[test]
fn a_codeless_402_separates_a_budget_ceiling_from_a_shortfall() {
    // Three conditions share 402 and two are budget ceilings, whose fix is the
    // OPPOSITE of a shortfall's. Telling a customer whose budget is exhausted
    // to top up is a wrong answer delivered confidently.
    let budget = ErrorBody {
        message: "budget exceeded: spend 5.00 of max_budget 5.00".into(),
        code: None,
        status: Some(402),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(budget),
        NRouterError::BudgetExceeded(_)
    ));

    let shortfall = ErrorBody {
        message: "insufficient credits: 0.01 available, 0.50 required".into(),
        code: None,
        status: Some(402),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(shortfall),
        NRouterError::Credit(_)
    ));
}

#[test]
fn a_codeless_404_is_only_model_not_found_when_it_names_a_model() {
    let model = ErrorBody {
        message: "model 'gpt-9' not found".into(),
        code: None,
        status: Some(404),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(model),
        NRouterError::NotFound(_)
    ));

    // A missing video job or MCP server is also a 404. Calling it
    // `model_not_found` is a wrong answer with a confident code on it.
    let other = ErrorBody {
        message: "unknown video job 'vid_123'".into(),
        code: None,
        status: Some(404),
        ..Default::default()
    };
    assert!(matches!(
        NRouterError::from_code(other),
        NRouterError::Other(_)
    ));
}

#[test]
fn debug_never_prints_the_api_key() {
    // A derived Debug prints `api_key` verbatim, so one `{:?}` in a caller's
    // log leaks a credential that spends real credits (Rule #5).
    let client = nrouter::http::Client::new("sk-nrouter-SECRET123").unwrap();
    let rendered = format!("{client:?}");
    assert!(
        !rendered.contains("SECRET123"),
        "the api key leaked into Debug: {rendered}"
    );
    assert!(rendered.contains("sk-nrouter-...T123"), "{rendered}");
}

#[test]
fn parse_retry_after_accepts_delta_seconds_and_http_date() {
    let now = 1770000000u64;
    assert_eq!(nrouter::parse_retry_after_at(Some("120"), now), Some(120));
    assert_eq!(nrouter::parse_retry_after_at(Some("0"), now), Some(0));
    assert_eq!(nrouter::parse_retry_after_at(Some("  45  "), now), Some(45));
    assert_eq!(
        nrouter::parse_retry_after_at(Some("9999999999"), now),
        Some(nrouter::MAX_RETRY_AFTER_SECONDS)
    );
    assert_eq!(nrouter::parse_retry_after_at(None, now), None);
    assert_eq!(nrouter::parse_retry_after_at(Some(""), now), None);
    assert_eq!(nrouter::parse_retry_after_at(Some("invalid"), now), None);

    // IMF-fixdate future
    // 1770000000 corresponds to: 2026-02-02 02:40:00 GMT
    // +60s = 2026-02-02 02:41:00 GMT (Monday)
    assert_eq!(
        nrouter::parse_retry_after_at(Some("Mon, 02 Feb 2026 02:41:00 GMT"), now),
        Some(60)
    );

    // Past date clamps to 0
    assert_eq!(
        nrouter::parse_retry_after_at(Some("Mon, 02 Feb 2026 02:30:00 GMT"), now),
        Some(0)
    );
}

#[test]
fn redact_keys_masks_credentials() {
    let raw = "Unauthorized using key sk-nrouter-CONFIDENTIAL99 and sk-ANTHROPIC888";
    let redacted = nrouter::redact_keys(raw);
    assert!(!redacted.contains("CONFIDENTIAL99"));
    assert!(!redacted.contains("ANTHROPIC888"));
    assert!(redacted.contains("sk-nrouter-***"));
    assert!(redacted.contains("sk-***"));

    // Idempotent
    let second = nrouter::redact_keys(&redacted);
    assert_eq!(redacted, second);
}

#[test]
fn error_envelope_and_format_error() {
    use nrouter::{format_error, parse_gateway_error_envelope, ErrorBody, NRouterError};
    use serde_json::json;

    let json_val = json!({
        "error": {
            "message": "Bad request with sk-nrouter-TOPSECRET77",
            "code": "invalid_request",
            "param": "messages[0]",
            "type": "invalid_request_error"
        }
    });

    let env = parse_gateway_error_envelope(&json_val);
    assert_eq!(env.code.as_deref(), Some("invalid_request"));
    assert_eq!(env.param.as_deref(), Some("messages[0]"));
    assert_eq!(env.error_type.as_deref(), Some("invalid_request_error"));
    assert!(!env.message.unwrap().contains("TOPSECRET77"));

    let body = ErrorBody {
        message: "Refused with sk-nrouter-SECRET_KEY_123".into(),
        code: Some("rate_limit_exceeded".into()),
        param: Some("prompt".into()),
        error_type: Some("rate_limit_error".into()),
        status: Some(429),
        request_id: Some("req_xyz".into()),
        limit_source: Some("rpm".into()),
        auth_reason: None,
        retry_after: Some(30),
        ..Default::default()
    };
    let err = NRouterError::from_code(body);
    assert_eq!(err.param(), Some("prompt"));
    assert_eq!(err.error_type(), Some("rate_limit_error"));

    let formatted = format_error(&err);
    assert!(formatted.contains("[rate_limit]"));
    assert!(formatted.contains("HTTP 429"));
    assert!(formatted.contains("code=rate_limit_exceeded"));
    assert!(formatted.contains("param=prompt"));
    assert!(formatted.contains("requestId=req_xyz"));
    assert!(formatted.contains("limitSource=rpm"));
    assert!(formatted.contains("retryAfter=30s"));
    assert!(!formatted.contains("SECRET_KEY_123"));
    assert!(formatted.contains("sk-nrouter-***"));

    let disp = err.to_string();
    assert!(!disp.contains("SECRET_KEY_123"));
    assert!(disp.contains("sk-nrouter-***"));
}

#[test]
fn test_trace_routing_and_context() {
    use nrouter::http::Client;
    use nrouter::{extract_trace_headers, with_trace_context};
    use std::collections::HashMap;

    let client = Client::new("sk-nrouter-test-key-1234")
        .unwrap()
        .with_trace_id("tr-123")
        .unwrap()
        .with_session_id("ses-456")
        .unwrap();

    assert_eq!(client.trace_id(), Some("tr-123"));
    assert_eq!(client.session_id(), Some("ses-456"));

    // Rejects CRLF
    let bad_client = Client::new("sk-nrouter-test-key-1234").unwrap();
    assert!(bad_client.clone().with_trace_id("tr\r\nbad").is_err());
    assert!(bad_client.with_session_id("ses\nbad").is_err());

    // extract_trace_headers
    let meta = ResponseMeta {
        request_id: Some("req-test-999".into()),
        ..Default::default()
    };
    let th = extract_trace_headers(&meta);
    assert_eq!(
        th.get("x-nr-request-id").map(|s| s.as_str()),
        Some("req-test-999")
    );

    // with_trace_context
    let mut orig = HashMap::new();
    orig.insert("authorization".into(), "Bearer tok".into());
    let res = with_trace_context(&orig, Some("tr-abc"), Some("ses-xyz")).unwrap();
    assert_eq!(res.get("x-nr-trace-id").map(|s| s.as_str()), Some("tr-abc"));
    assert_eq!(
        res.get("x-nr-session-id").map(|s| s.as_str()),
        Some("ses-xyz")
    );
    assert_eq!(
        res.get("authorization").map(|s| s.as_str()),
        Some("Bearer tok")
    );

    assert!(with_trace_context(&orig, Some("tr\nbad"), None).is_err());
    assert!(with_trace_context(&orig, None, Some("ses\rbad")).is_err());
}

#[test]
fn test_parses_funding_source_and_allowance_reset() {
    let get = |name: &str| -> Option<String> {
        match name {
            "x-nr-funding-source" => Some("allowance".into()),
            "x-nr-allowance-reset" => Some("86400".into()),
            _ => None,
        }
    };
    let meta = nrouter::meta::ResponseMeta::from_lookup(get);
    assert_eq!(meta.funding_source.as_deref(), Some("allowance"));
    assert_eq!(meta.allowance_reset, Some(86400));

    let byok_fb = nrouter::meta::ResponseMeta::from_lookup(|name| match name {
        "x-nr-funding-source" => Some("credits".into()),
        "x-nr-byok-fallback" => Some("plan_inactive".into()),
        _ => None,
    });
    assert_eq!(byok_fb.funding_source.as_deref(), Some("credits"));
    assert_eq!(byok_fb.byok_fallback.as_deref(), Some("plan_inactive"));

    for source in ["allowance", "credits", "promo", "hack", "byok"] {
        let meta = nrouter::meta::ResponseMeta::from_lookup(|name| match name {
            "x-nr-model" => Some("deepseek/deepseek-chat".into()),
            "x-nr-funding-source" => Some(source.into()),
            _ => None,
        });
        assert_eq!(meta.model.as_deref(), Some("deepseek/deepseek-chat"));
        assert_eq!(meta.funding_source.as_deref(), Some(source));
    }
}

#[test]
fn test_plan_limits_map_to_credit_error() {
    use nrouter::errors::{ErrorBody, NRouterError};

    let mut body1 = ErrorBody::default();
    body1.status = Some(402);
    body1.limit_source = Some("plan_allowance_exhausted".into());
    // Simulate what http::error_body does
    body1.code = body1.limit_source.clone();
    let err1 = NRouterError::from_code(body1);
    match err1 {
        NRouterError::Credit(b) => assert_eq!(b.code.as_deref(), Some("plan_allowance_exhausted")),
        _ => panic!("Expected Credit error"),
    }

    let mut body2 = ErrorBody::default();
    body2.status = Some(402);
    body2.limit_source = Some("plan_required".into());
    body2.code = body2.limit_source.clone();
    let err2 = NRouterError::from_code(body2);
    match err2 {
        NRouterError::Credit(b) => assert_eq!(b.code.as_deref(), Some("plan_required")),
        _ => panic!("Expected Credit error"),
    }
}

#[test]
fn test_parses_compression_routing_and_attempts() {
    let get = |name: &str| -> Option<String> {
        match name {
            "x-nr-compression" => Some("applied".into()),
            "x-nr-routing" => Some("fallback:1".into()),
            "x-nr-attempts" => Some("2".into()),
            _ => None,
        }
    };
    let meta = nrouter::meta::ResponseMeta::from_lookup(get);
    assert_eq!(meta.compression.as_deref(), Some("applied"));
    assert_eq!(meta.routing.as_deref(), Some("fallback:1"));
    assert_eq!(meta.attempts, Some(2));

    let empty = nrouter::meta::ResponseMeta::from_lookup(|_| None);
    assert_eq!(empty.compression, None);
    assert_eq!(empty.routing, None);
    assert_eq!(empty.attempts, None);
}

#[test]
fn test_cache_age_seconds_and_guardrail_metadata() {
    let mut meta = ResponseMeta::default();
    assert_eq!(meta.cache_age_seconds(), 0);
    meta.response_cache_age = Some(120);
    assert_eq!(meta.cache_age_seconds(), 120);

    let client = nrouter::http::Client::new("sk-nrouter-test00000000000000000123")
        .unwrap()
        .with_tags("env:prod,service:chat")
        .unwrap()
        .with_compress("on")
        .unwrap();

    assert_eq!(client.tags(), Some("env:prod,service:chat"));
    assert_eq!(client.compress(), Some("on"));

    let client_off = client.with_compress("off").unwrap();
    assert_eq!(client_off.compress(), Some("off"));

    assert!(
        nrouter::http::Client::new("sk-nrouter-test00000000000000000123")
            .unwrap()
            .with_tags("tag\r\nbad")
            .is_err()
    );
    assert!(
        nrouter::http::Client::new("sk-nrouter-test00000000000000000123")
            .unwrap()
            .with_compress("compress\nbad")
            .is_err()
    );

    let body = ErrorBody {
        message: "Prompt refused".into(),
        status: Some(400),
        guardrails: Some("blocked".into()),
        meta: Some(meta.clone()),
        ..Default::default()
    };
    let err = NRouterError::from_code(body);
    assert!(matches!(err, NRouterError::GuardrailBlocked(_)));
    assert_eq!(err.guardrails(), Some("blocked"));
    assert_eq!(err.meta().unwrap().response_cache_age, Some(120));
}

// covers: SDK-10, SDK-8
#[test]
fn a_guardrail_capacity_503_is_a_retryable_service_error_not_a_block() {
    // spec response_headers.x-nr-guardrails.value_semantics.unavailable: the
    // content was never judged, so the caller retries rather than rewriting.
    let err = NRouterError::from_code(ErrorBody {
        message: "a guardrail check is temporarily unavailable; please retry".into(),
        code: Some("service_unavailable".into()),
        error_type: Some("service_unavailable".into()),
        status: Some(503),
        retry_after: Some(1),
        guardrails: Some("unavailable".into()),
        ..Default::default()
    });
    assert!(matches!(err, NRouterError::Service(_)), "{err:?}");
    assert_eq!(err.guardrails(), Some("unavailable"));
    assert!(err.is_retryable());
}

// covers: SDK-10
#[test]
fn guardrail_misconfigured_422_is_a_non_retryable_request_error() {
    let err = NRouterError::from_code(ErrorBody {
        message: "guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard".into(),
        code: Some("guardrail_misconfigured".into()),
        status: Some(422),
        ..Default::default()
    });
    assert!(matches!(err, NRouterError::Request(_)), "{err:?}");
    assert_eq!(
        err.body().unwrap().code.as_deref(),
        Some("guardrail_misconfigured")
    );
    assert_eq!(err.body().unwrap().status, Some(422));
    assert!(!err.is_retryable());
}

#[test]
fn guardrail_misconfigured_codeless_422_is_a_request_error() {
    let err = NRouterError::from_code(ErrorBody {
        message: "x".into(),
        status: Some(422),
        ..Default::default()
    });
    assert!(matches!(err, NRouterError::Request(_)), "{err:?}");
    assert!(!err.is_retryable());
}

#[test]
fn guardrail_not_found_with_a_guardrail_message_is_still_a_request_error() {
    // The code must beat the message: this one names a guardrail but is a
    // request-shape refusal, permanent for the same body.
    let err = NRouterError::from_code(ErrorBody {
        message: "guardrail \"gr_unknown\" is not a pre-call guardrail of this organization".into(),
        code: Some("guardrail_not_found".into()),
        status: Some(400),
        ..Default::default()
    });
    assert!(matches!(err, NRouterError::Request(_)), "{err:?}");
    assert!(!err.is_retryable());
}

// covers: SDK-8
#[test]
fn every_guardrail_posture_token_reaches_the_metadata_verbatim() {
    // spec response_headers.x-nr-guardrails.values; case-sensitive, and an
    // absent header is "no claim" (None), never the explicit token `none`.
    for token in nrouter::GUARDRAIL_STATUS_VALUES {
        let meta = ResponseMeta::from_lookup(|n| match n {
            "x-nr-guardrails" => Some(token.into()),
            _ => None,
        });
        assert_eq!(meta.guardrails.as_deref(), Some(token));
        let parsed = meta
            .guardrail_status()
            .expect("closed-set token must parse");
        assert_eq!(parsed.as_str(), token);
    }
    assert_eq!(nrouter::GuardrailStatus::ALL.len(), 7);
    assert_eq!(nrouter::GuardrailStatus::from_wire("Blocked"), None);
    assert_eq!(ResponseMeta::from_lookup(|_| None).guardrail_status(), None);
    assert_eq!(ResponseMeta::from_lookup(|_| None).guardrails, None);
}

#[test]
fn every_compression_status_token_reaches_the_metadata_verbatim() {
    assert_eq!(
        nrouter::COMPRESSION_STATUS_VALUES,
        ["applied", "not_requested", "off", "skipped"]
    );
    for token in nrouter::COMPRESSION_STATUS_VALUES {
        let meta = ResponseMeta::from_lookup(|n| match n {
            "x-nr-compression" => Some(token.into()),
            _ => None,
        });
        assert_eq!(meta.compression.as_deref(), Some(token));
        let parsed = meta
            .compression_status()
            .expect("closed-set compression token must parse");
        assert_eq!(parsed.as_str(), token);
    }
    assert_eq!(nrouter::CompressionStatus::ALL.len(), 4);
    assert_eq!(nrouter::CompressionStatus::from_wire("Applied"), None);
    assert_eq!(nrouter::CompressionStatus::from_wire("unknown"), None);
    assert_eq!(
        ResponseMeta::from_lookup(|_| None).compression_status(),
        None
    );
    assert_eq!(ResponseMeta::from_lookup(|_| None).compression, None);
}

#[test]
fn redact_keys_masks_bearer_and_jwt_idempotently() {
    let jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c";
    let raw = format!(
        "Authorization: Bearer abcDEF_123.456~+/== alt=bearer lowercase_token_99 jwt={jwt} key=sk-nrouter-SECRET123456 upstream=sk-UPSTREAM987654"
    );
    let redacted = nrouter::redact_keys(&raw);
    for secret in [
        "abcDEF_123",
        "lowercase_token_99",
        "eyJhbGciOi",
        "SECRET123456",
        "UPSTREAM987654",
    ] {
        assert!(
            !redacted.contains(secret),
            "redact_keys leaked {secret}: {redacted}"
        );
    }
    for want in [
        "Authorization: Bearer [REDACTED]",
        "alt=Bearer [REDACTED]",
        "jwt=[REDACTED_JWT]",
        "key=sk-nrouter-***",
        "upstream=sk-***",
    ] {
        assert!(
            redacted.contains(want),
            "redact_keys missing {want}: {redacted}"
        );
    }
    assert_eq!(nrouter::redact_keys(&redacted), redacted);
}

#[test]
fn error_debug_never_prints_raw_secrets() {
    let jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c";
    let raw =
        format!("bad secret sk-nrouter-DBGSECRET99 sk-OPENAI_DBG Bearer bearer_dbg_tok {jwt}");

    let body = ErrorBody {
        message: raw.clone(),
        param: Some("sk-nrouter-PARAMSECRET".into()),
        status: Some(401),
        ..Default::default()
    };
    let body_dbg = format!("{body:?}");
    let transport_dbg = format!("{:?}", NRouterError::Transport(raw.clone()));
    let config_dbg = format!("{:?}", NRouterError::Configuration(raw.clone()));
    let auth_dbg = format!("{:?}", NRouterError::Authentication(Box::new(body)));

    for rendered in [&body_dbg, &transport_dbg, &config_dbg, &auth_dbg] {
        for secret in [
            "DBGSECRET99",
            "OPENAI_DBG",
            "bearer_dbg_tok",
            "eyJhbGciOi",
            "PARAMSECRET",
        ] {
            if (rendered == &transport_dbg || rendered == &config_dbg) && secret == "PARAMSECRET" {
                continue;
            }
            assert!(
                !rendered.contains(secret),
                "Debug leaked {secret} in: {rendered}"
            );
        }
    }
    assert!(body_dbg.contains("sk-nrouter-***"), "{body_dbg}");
    assert!(
        transport_dbg.contains("Bearer [REDACTED]"),
        "{transport_dbg}"
    );
    assert!(config_dbg.contains("[REDACTED_JWT]"), "{config_dbg}");
    assert!(auth_dbg.contains("sk-***"), "{auth_dbg}");
}

#[test]
fn q22_spec_codes_retry_safety_cost_guards_calendar_dates_and_tags() {
    use nrouter::errors::{parse_retry_after_at, ErrorBody, NRouterError};
    use nrouter::options::{build_extra_body, FeatureOptions};
    use std::collections::BTreeMap;

    let cases: &[(&str, u16, bool)] = &[
        ("body_too_large", 502, false),
        ("company_sign_in_required", 401, false),
        ("context_ceiling_missing", 400, false),
        ("key_blocked", 401, false),
        ("key_model_not_allowed", 403, false),
        ("max_output_tokens_too_small", 400, false),
        ("not_found", 404, false),
        ("org_web_search_disabled", 403, false),
        ("payload_too_large", 413, false),
        ("platform_maintenance", 503, true),
        ("timeout", 504, false),
        ("upstream_error", 502, true),
        ("waf_body_read_timeout", 408, false),
    ];
    for &(code, status, retryable) in cases {
        let err = NRouterError::from_code(ErrorBody {
            message: format!("msg for {code}"),
            code: Some(code.into()),
            status: Some(status),
            ..Default::default()
        });
        assert_eq!(
            err.is_retryable(),
            retryable,
            "code={code} retryable mismatch"
        );
    }

    // Rule #28 cost guards: NaN, inf, -inf, negative, 1e-999 underflow
    for bad in ["NaN", "inf", "-inf", "-0.01", "1e-999"] {
        let meta = ResponseMeta::from_lookup(|n| match n {
            "x-nr-request-cost" => Some(bad.into()),
            "x-nr-cost-status" => Some("exact".into()),
            _ => None,
        });
        assert_eq!(meta.cost, None, "cost={bad} must be rejected");
        assert!(!meta.is_priced(), "cost={bad} must not be priced");
    }

    // Calendar date validation in parse_http_date
    assert_eq!(
        parse_retry_after_at(Some("Fri, 31 Feb 2027 00:00:00 GMT"), 1_700_000_000),
        None
    );
    assert_eq!(
        parse_retry_after_at(Some("Mon, 29 Feb 2027 00:00:00 GMT"), 1_700_000_000),
        None
    );
    assert!(parse_retry_after_at(Some("Tue, 29 Feb 2028 00:00:00 GMT"), 1_700_000_000).is_some());

    // nrouter_tags option builder
    let mut tags = BTreeMap::new();
    tags.insert("env".to_string(), "prod".to_string());
    let extra = build_extra_body(&FeatureOptions {
        tags: Some(tags),
        ..Default::default()
    })
    .expect("valid tags");
    assert_eq!(extra["nrouter_tags"]["env"], "prod");
    let mut too_many = BTreeMap::new();
    for i in 0..17 {
        too_many.insert(format!("k{i}"), "v".into());
    }
    assert!(build_extra_body(&FeatureOptions {
        tags: Some(too_many),
        ..Default::default()
    })
    .is_err());
}
