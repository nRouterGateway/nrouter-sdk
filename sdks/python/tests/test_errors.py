"""The typed-error contract, pinned against the envelope the gateway REALLY emits.

Every assertion here was measured against a live gateway on 2026-08-25
(`http://127.0.0.1:4000`, nrouter-rust-gateway at 4b26e9e). The shape is built
by `GatewayError::into_response` in `src/errors.rs`:

    {"error": {"type": "gateway_error", "message": "..."}}

Note what is NOT there: a top-level `code`, and a top-level `error` that is a
string. The pre-2.1.0 client read exactly those two fields, so no typed error
could ever be constructed — and the function that read them was never called
from anywhere either.
"""

from __future__ import annotations

import httpx2 as httpx
import pytest
from openai import APIStatusError

from nroutersdk import (
    nRouterAuthenticationError,
    nRouterBudgetExceededError,
    nRouterCreditError,
    nRouterError,
    nRouterGuardrailBlockedError,
    nRouterNotFoundError,
    nRouterRateLimitError,
    nRouterRequestError,
    nRouterServiceError,
    parse_retry_after,
    compute_jittered_backoff,
    MAX_RETRY_AFTER_SECONDS,
)
from nroutersdk.client import _maybe_raise_nrouter_error


def status_error(
    status: int,
    message: str,
    headers: dict | None = None,
    code: str | None = None,
    error_type: str = "gateway_error",
) -> APIStatusError:
    """An APIStatusError carrying the gateway's real envelope.

    `code` is optional because the gateway does not always send one; omitting it
    is the shape this SDK saw before 2.1.0 and must keep handling.
    """
    request = httpx.Request("POST", "https://api.nrouter.ai/v1/chat/completions")
    error: dict = {"type": error_type, "message": message}
    if code is not None:
        error["code"] = code
    response = httpx.Response(
        status,
        request=request,
        headers=headers or {},
        json={"error": error},
    )
    return APIStatusError(message, response=response, body=None)


@pytest.mark.parametrize(
    ("status", "message", "expected"),
    [
        (400, "blocked by guardrail 'pii'", nRouterGuardrailBlockedError),
        (400, "invalid request: messages must be an array", nRouterRequestError),
        (401, "unauthorized", nRouterAuthenticationError),
        (402, "insufficient credits: 0.0100 available, 0.5000 required", nRouterCreditError),
        # A 402 is NOT always "top up". The gateway emits three of them and two
        # are budget ceilings, whose fix is to RAISE THE BUDGET — telling that
        # caller to add funds sends them to the wrong place entirely.
        (402, "budget exceeded: spent 5.0000 of 5.0000", nRouterBudgetExceededError),
        (
            402,
            "budget 'team-cap' (team) exceeded: spent 5.0000 of 5.0000",
            nRouterBudgetExceededError,
        ),
        (404, "unknown model: gpt-9", nRouterNotFoundError),
        # 404 also covers a missing video job, an unknown MCP server and an
        # unknown agent run. Reporting those as a missing MODEL is a wrong
        # answer with a confident stable code attached.
        (404, "video not found: vid_123", nRouterError),
        (429, "rate limit exceeded", nRouterRateLimitError),
        (500, "a backend service is temporarily unavailable", nRouterServiceError),
        (502, "upstream provider error", nRouterServiceError),
        (502, "the upstream response was too large to process", nRouterError),
        (503, "authentication is temporarily unavailable", nRouterServiceError),
        (504, "gateway timeout", nRouterError),
    ],
)
def test_each_status_maps_to_its_typed_error(status, message, expected):
    with pytest.raises(expected):
        _maybe_raise_nrouter_error(status_error(status, message))


def test_the_message_is_the_gateway_string_not_a_dict():
    """The pre-2.1.0 client did `body.get("error")`, which is a DICT here.

    A stringified dict reaching a customer's log is not an error message.
    """
    with pytest.raises(nRouterError) as caught:
        _maybe_raise_nrouter_error(status_error(402, "insufficient credits"))
    assert str(caught.value) == "insufficient credits"


def test_a_429_names_its_limit_source_from_the_header():
    """GATE 7: the gateway reports WHICH ceiling produced the 429 in
    `x-nr-limit-source`. Guessing "rpm" sends the customer to the wrong fix."""
    err = status_error(429, "rate limit exceeded", {"x-nr-limit-source": "budget"})
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.limit_source == "budget"


def test_retry_after_is_carried_through():
    err = status_error(429, "rate limit exceeded", {"retry-after": "30"})
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.retry_after == 30


def test_parse_retry_after_rfc9110():
    # Delta-seconds
    assert parse_retry_after("45") == 45
    assert parse_retry_after(" 120 ") == 120
    assert parse_retry_after("999999") == MAX_RETRY_AFTER_SECONDS

    # Invalid delta-seconds
    assert parse_retry_after("-10") is None
    assert parse_retry_after("12.5") is None
    assert parse_retry_after("invalid") is None
    assert parse_retry_after(None) is None
    assert parse_retry_after("") is None

    # HTTP-date
    now = 1700000000.0
    # Future IMF-fixdate (60s in future)
    future_http = "Tue, 14 Nov 2023 22:14:20 GMT"
    assert parse_retry_after(future_http, now=now) == 60

    # Past IMF-fixdate (clamps to 0)
    past_http = "Tue, 14 Nov 2023 22:12:20 GMT"
    assert parse_retry_after(past_http, now=now) == 0


def test_compute_jittered_backoff_bounds():
    # Attempt exponential calculation
    b0 = compute_jittered_backoff(attempt=0, base_delay_ms=1000, max_delay_ms=10000, jitter_factor=0.0)
    assert b0 == 1000.0

    b2 = compute_jittered_backoff(attempt=2, base_delay_ms=1000, max_delay_ms=10000, jitter_factor=0.0)
    assert b2 == 4000.0

    # Attempt clamp to prevent 2^N overflow
    b_huge = compute_jittered_backoff(attempt=100, base_delay_ms=1000, max_delay_ms=8000, jitter_factor=0.0)
    assert b_huge == 8000.0

    # Negative attempt safe
    b_neg = compute_jittered_backoff(attempt=-5, base_delay_ms=500, jitter_factor=0.0)
    assert b_neg == 500.0

    # Retry-After priority
    b_retry = compute_jittered_backoff(attempt=0, retry_after_seconds=5, max_delay_ms=10000, jitter_factor=0.0)
    assert b_retry == 5000.0

    # Retry-After is a server-mandated floor: never clamped to max_delay_ms (30s)
    # and never shortened below 1.0 * retry_after by jitter.
    b_retry_floor = compute_jittered_backoff(attempt=0, retry_after_seconds=3600, max_delay_ms=30000, jitter_factor=0.0)
    assert b_retry_floor == 3_600_000.0
    for _ in range(20):
        b_retry_jitter = compute_jittered_backoff(attempt=0, retry_after_seconds=3600, max_delay_ms=30000, jitter_factor=0.5)
        assert 3_600_000.0 <= b_retry_jitter <= 5_400_000.0

    # Jitter range on ordinary exponential backoff
    b_jitter = compute_jittered_backoff(attempt=1, base_delay_ms=1000, jitter_factor=0.4)
    assert 1200.0 <= b_jitter <= 2000.0


def test_the_request_id_is_carried_through():
    err = status_error(402, "insufficient credits", {"x-nr-request-id": "req-abc"})
    with pytest.raises(nRouterCreditError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.request_id == "req-abc"


def test_service_errors_carry_the_actual_status_code():
    with pytest.raises(nRouterServiceError) as caught:
        _maybe_raise_nrouter_error(
            status_error(500, "a backend service is temporarily unavailable")
        )
    assert caught.value.status_code == 500


def test_an_unmapped_status_is_left_for_the_openai_sdk():
    """Not every failure is ours to reclassify; a 418 stays an APIStatusError."""
    assert _maybe_raise_nrouter_error(status_error(418, "teapot")) is None


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (405, "waf_method_not_allowed"),
        (414, "waf_uri_too_long"),
        (400, "waf_malformed_path"),
        (400, "waf_malformed_headers"),
        (400, "waf_ambiguous_length"),
        (431, "waf_headers_too_large"),
        (415, "waf_unsupported_media_type"),
        (413, "waf_body_too_large"),
        (400, "waf_body_too_complex"),
        (408, "waf_body_read_timeout"),
    ],
)
def test_waf_edge_refusal_codes_classify_as_request_error_and_preserve_status(status, code):
    with pytest.raises(nRouterRequestError) as caught:
        _maybe_raise_nrouter_error(status_error(status, "edge refusal", code=code))
    assert caught.value.code == code
    assert caught.value.status_code == status


def test_a_non_json_body_does_not_mask_the_original_error():
    request = httpx.Request("POST", "https://api.nrouter.ai/v1/chat/completions")
    response = httpx.Response(502, request=request, text="<html>gateway</html>")
    assert (
        _maybe_raise_nrouter_error(APIStatusError("bad gateway", response=response, body=None))
        is None
    )


def test_every_error_class_the_api_contract_names_is_importable():
    """`nrouter-app/src/data/api-reference/api-contract.ts` publishes these class
    names to customers. A name in the docs with no class behind it is a lie."""
    for cls in (
        nRouterBudgetExceededError,
        nRouterRequestError,
        nRouterGuardrailBlockedError,
        nRouterAuthenticationError,
        nRouterCreditError,
        nRouterNotFoundError,
        nRouterRateLimitError,
        nRouterServiceError,
    ):
        assert issubclass(cls, nRouterError)


def test_a_budget_ceiling_is_not_swallowed_by_a_credit_handler():
    """`except nRouterCreditError` must NOT catch a budget refusal.

    If it did, the caller would be told to top up while the actual fix is to
    raise a budget — and topping up would not clear the refusal.
    """
    assert not issubclass(nRouterBudgetExceededError, nRouterCreditError)
    assert not issubclass(nRouterCreditError, nRouterBudgetExceededError)


def test_a_generic_404_is_not_reported_as_a_missing_model():
    err = status_error(404, "video not found: vid_123")
    with pytest.raises(nRouterError) as caught:
        _maybe_raise_nrouter_error(err)
    assert not isinstance(caught.value, nRouterNotFoundError)


def test_a_tpm_refusal_reports_its_own_code_not_the_class_default():
    """`tpm_limit_exceeded` and `rate_limit_exceeded` share status 429.

    Both correctly raise nRouterRateLimitError, but reporting the class default
    `rate_limit_exceeded` for a TPM refusal is a wrong stable code on a right
    exception — and `code` is what a caller branches on when `limit_source` is
    absent.
    """
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(
            status_error(429, "token rate exceeded", code="tpm_limit_exceeded")
        )
    assert caught.value.code == "tpm_limit_exceeded"


def test_an_rpm_refusal_keeps_its_own_code_too():
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(
            status_error(429, "too many requests", code="rate_limit_exceeded")
        )
    assert caught.value.code == "rate_limit_exceeded"


def test_a_429_without_a_code_falls_back_to_the_class_default():
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(status_error(429, "too many requests"))
    assert caught.value.code == "rate_limit_exceeded"


# covers: SDK-10
def test_a_code_when_present_beats_the_status():
    """The gateway's WAF and upstream passthrough DO send a code.

    Status alone cannot separate the two 429s or the two 400s, so a code the
    gateway did send must win.
    """
    with pytest.raises(nRouterGuardrailBlockedError):
        _maybe_raise_nrouter_error(
            # A message that does NOT say "guardrail" — only the code does.
            status_error(400, "request rejected", code="guardrail_blocked")
        )


def test_the_header_name_list_matches_what_is_parsed():
    import json
    from pathlib import Path

    from nroutersdk import nRouterResponseMeta

    # DERIVED from the published spec, never a literal. The count sat here as
    # `15` and was a third snapshot of a set the spec and HEADER_NAMES already
    # hold; it rotted the day the gateway shipped `x-nr-latency-ms` and
    # `x-nr-trace-id`. Comparing the SETS also catches a rename, which a length
    # check never could.
    spec = json.loads(
        (Path(__file__).resolve().parents[3] / "spec" / "nrouter-sdk-spec.json").read_text()
    )
    assert set(nRouterResponseMeta.HEADER_NAMES) == set(spec["response_headers"])
    meta = nRouterResponseMeta.from_headers(
        {name: "1" for name in nRouterResponseMeta.HEADER_NAMES}
    )
    # Every advertised header must reach a field; a name in the list that the
    # parser ignores is a promise the SDK does not keep.
    assert meta.request_id is not None
    assert meta.latency_ms is not None
    assert meta.trace_id is not None
    assert meta.cost is not None
    assert meta.limit_source is not None
    assert meta.response_cache is not None
    assert meta.budget_warning is not None
    assert meta.guardrails is not None
    assert meta.compression is not None
    assert meta.routing is not None
    assert meta.attempts is not None
    assert meta.byok_fallback is not None
    assert meta.pot_fallback is not None


def test_compression_routing_attempts_reach_the_metadata():
    """All three headers are parsed into typed fields on nRouterResponseMeta.

    They are optional and absent on cache hits and refusals.
    """
    from nroutersdk import nRouterResponseMeta

    meta = nRouterResponseMeta.from_headers(
        {
            "x-nr-compression": "applied",
            "x-nr-routing": "fallback:1",
            "x-nr-attempts": "2",
        }
    )
    assert meta.compression == "applied"
    assert meta.routing == "fallback:1"
    assert meta.attempts == 2

    # Absent/None when headers are missing
    empty_meta = nRouterResponseMeta.from_headers({})
    assert empty_meta.compression is None
    assert empty_meta.routing is None
    assert empty_meta.attempts is None

    # attempts is an optional integer: non-numeric values parse as None
    for hostile in ("not-a-number", "", "  "):
        assert (
            nRouterResponseMeta.from_headers({"x-nr-attempts": hostile}).attempts
            is None
        )



def test_latency_and_trace_reach_the_metadata():
    """Both are advertised in HEADER_NAMES, so both owe a real parse site.

    `latency_ms` is an INT: the gateway sends whole milliseconds, so a
    fractional or garbage value is a mangled header rather than a latency a
    caller should chart, and must stay None instead of becoming a number.
    """
    from nroutersdk import nRouterResponseMeta

    meta = nRouterResponseMeta.from_headers(
        {
            "x-nr-latency-ms": "318",
            "x-nr-trace-id": "4bf92f3577b34da6a3ce929d0e0e4736",
        }
    )
    assert meta.latency_ms == 318
    assert meta.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"

    for hostile in ("4.5", "not-a-number", "", "  "):
        assert nRouterResponseMeta.from_headers({"x-nr-latency-ms": hostile}).latency_ms is None


def test_auth_reason_reaches_the_metadata():
    """HEADER_NAMES advertises it, so the parser has to produce it.

    A name in that list the parser ignores is a promise the SDK does not keep,
    and the cross-SDK gate cannot see the difference.
    """
    from nroutersdk import nRouterResponseMeta

    meta = nRouterResponseMeta.from_headers(
        {"x-nr-auth-reason": "key_route_not_allowed", "x-nr-request-id": "req_1"}
    )
    assert meta.auth_reason == "key_route_not_allowed"


def test_cache_hit_and_miss_and_budget_warning():
    from nroutersdk import BudgetWarningInfo, nRouterResponseMeta

    meta_hit = nRouterResponseMeta.from_headers(
        {"x-nr-response-cache": "hit", "x-nr-response-cache-age": "42"}
    )
    assert meta_hit.is_cache_hit is True
    assert meta_hit.is_cache_miss is False
    assert meta_hit.is_cache_bypass is False
    assert meta_hit.response_cache_age == 42

    meta_miss = nRouterResponseMeta.from_headers({"x-nr-response-cache": "miss"})
    assert meta_miss.is_cache_hit is False
    assert meta_miss.is_cache_miss is True
    assert meta_miss.is_cache_bypass is False

    meta_bypass = nRouterResponseMeta.from_headers({"x-nr-response-cache": "bypass"})
    assert meta_bypass.response_cache == "bypass"
    assert meta_bypass.is_cache_hit is False
    assert meta_bypass.is_cache_miss is False
    assert meta_bypass.is_cache_bypass is True
    assert meta_bypass.response_cache_age is None
    assert meta_bypass.cache_age_seconds == 0

    warning_meta = nRouterResponseMeta.from_headers(
        {"x-nr-budget-warning": "org soft_budget 80.00/100.00"}
    )
    parsed = warning_meta.parse_budget_warning()
    assert parsed == BudgetWarningInfo(scope="org", spend=80.0, ceiling=100.0)

    no_warning = nRouterResponseMeta.from_headers({})
    assert no_warning.parse_budget_warning() is None


def test_a_service_error_keeps_the_code_the_gateway_named():
    """`credit_check_failed` and `service_unavailable` share one class.

    Without the code the exception reports the class default, so a caller
    branching on the stable code is handed the wrong one.
    """
    with pytest.raises(nRouterServiceError) as caught:
        _maybe_raise_nrouter_error(
            status_error(503, "credit system unavailable", code="credit_check_failed")
        )
    assert caught.value.code == "credit_check_failed"


def test_redact_keys_in_error_messages():
    from nroutersdk._errors import redact_keys, nRouterError

    raw = "Failed call with key sk-nrouter-LIVE12345678 and upstream sk-ant-api03-SECRETKEY999"
    redacted = redact_keys(raw)
    assert "LIVE12345678" not in redacted
    assert "SECRETKEY999" not in redacted
    assert "sk-nrouter-***" in redacted
    assert "sk-***" in redacted

    err = nRouterError(f"Refused request with key sk-nrouter-CONFIDENTIAL99")
    assert "CONFIDENTIAL99" not in str(err)
    assert "CONFIDENTIAL99" not in err.message
    assert "sk-nrouter-***" in str(err)


def test_error_envelope_parsing():
    from nroutersdk import NRouterErrorEnvelope, parse_gateway_error_envelope

    raw_dict = {
        "error": {
            "message": "Model not available with key sk-nrouter-TOPSECRET123",
            "code": "model_not_found",
            "type": "invalid_request_error",
            "param": "model",
        }
    }
    env = parse_gateway_error_envelope(raw_dict)
    assert isinstance(env, NRouterErrorEnvelope)
    assert env.code == "model_not_found"
    assert env.param == "model"
    assert env.type == "invalid_request_error"
    assert "TOPSECRET123" not in (env.message or "")
    assert "sk-nrouter-***" in (env.message or "")

    str_env = parse_gateway_error_envelope("plain text error with sk-OPENAI99999")
    assert "OPENAI99999" not in (str_env.message or "")
    assert str_env.code is None


def test_safe_json_parse():
    from nroutersdk import safe_json_parse

    valid = safe_json_parse('{"status": "ok", "count": 42}')
    assert valid == {"status": "ok", "count": 42}

    assert safe_json_parse("") is None
    assert safe_json_parse("   ") is None
    assert safe_json_parse("invalid json") is None
    # NaN and Infinity non-standard tokens should be refused
    assert safe_json_parse('{"val": NaN}') is None
    assert safe_json_parse('{"val": Infinity}') is None


def test_format_error_redaction_and_structure():
    from nroutersdk import format_error, nRouterRateLimitError

    err = nRouterRateLimitError(
        "Rate limit hit using key sk-nrouter-SECRET999",
        code="rate_limit_exceeded",
        request_id="req_987",
        limit_source="rpm",
        retry_after=60,
        param="model",
        type="rate_limit_error",
    )
    formatted = format_error(err)
    assert "[nRouterRateLimitError]" in formatted
    assert "HTTP 429" in formatted
    assert "code=rate_limit_exceeded" in formatted
    assert "param=model" in formatted
    assert "requestId=req_987" in formatted
    assert "limitSource=rpm" in formatted
    assert "retryAfter=60s" in formatted
    assert "SECRET999" not in formatted
    assert "sk-nrouter-***" in formatted

    # Representation never reveals secret
    rep = repr(err)
    assert "SECRET999" not in rep
    assert "sk-nrouter-***" in rep

    generic_err = ValueError("Invalid operation on sk-KEY123456789")
    generic_formatted = format_error(generic_err)
    assert "KEY123456789" not in generic_formatted
    assert "sk-***" in generic_formatted



def test_a_402_with_plan_allowance_exhausted_maps_to_credit_error_with_that_code():
    err = status_error(402, "plan allowance exhausted", {"x-nr-limit-source": "plan_allowance_exhausted"})
    with pytest.raises(nRouterCreditError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.code == "plan_allowance_exhausted"

def test_a_402_with_plan_required_maps_to_credit_error_with_that_code():
    err = status_error(402, "plan required", {"x-nr-limit-source": "plan_required"})
    with pytest.raises(nRouterCreditError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.code == "plan_required"

def test_an_old_402_keeps_insufficient_credits():
    err = status_error(402, "insufficient credits", {})
    with pytest.raises(nRouterCreditError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.code == "insufficient_credits"

def test_funding_source_and_allowance_reset_are_parsed_from_headers():
    from nroutersdk import nRouterResponseMeta
    meta = nRouterResponseMeta.from_headers({
        "x-nr-funding-source": "allowance",
        "x-nr-allowance-reset": "86400",
    })
    assert meta.funding_source == "allowance"
    assert meta.allowance_reset == 86400


def test_pot_fallback_is_parsed_and_absent_means_none():
    from nroutersdk import nRouterResponseMeta
    meta = nRouterResponseMeta.from_headers({
        "x-nr-funding-source": "credits",
        "x-nr-pot-fallback": "window_day",
    })
    assert meta.funding_source == "credits"
    assert meta.pot_fallback == "window_day"
    assert nRouterResponseMeta.from_headers({"x-nr-funding-source": "promo"}).pot_fallback is None
    hack_meta = nRouterResponseMeta.from_headers({"x-nr-funding-source": "hack"})
    assert hack_meta.funding_source == "hack"
    assert hack_meta.pot_fallback is None


def test_pot_spend_limit_exceeded_preserves_pot_window_limit_source():
    err = status_error(
        429,
        "Daily promotional credit spend limit reached",
        {"x-nr-request-id": "req-pot-win-py", "x-nr-limit-source": "pot_window", "retry-after": "60"},
        code="pot_spend_limit_exceeded",
    )
    with pytest.raises(nRouterRateLimitError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.code == "pot_spend_limit_exceeded"
    assert caught.value.limit_source == "pot_window"
    assert caught.value.request_id == "req-pot-win-py"


def test_model_deprecated_and_deprecation_notice_are_parsed_from_headers():
    from nroutersdk import nRouterResponseMeta
    meta = nRouterResponseMeta.from_headers({
        "x-nr-model-deprecated": "true",
        "x-nr-deprecation-notice": "This model is deprecated; move to its successor.",
    })
    assert meta.model_deprecated is True
    assert meta.deprecation_notice == "This model is deprecated; move to its successor."

    assert nRouterResponseMeta.from_headers(
        {"x-nr-model-deprecated": "false"}
    ).model_deprecated is False
    # bool("false") and bool("0") are both True; a value that is not one of the
    # two tokens must not be coerced into a claim.
    for hostile in ("1", "0", "yes", "TRUE", "", "  "):
        assert nRouterResponseMeta.from_headers(
            {"x-nr-model-deprecated": hostile}
        ).model_deprecated is None

    absent = nRouterResponseMeta.from_headers({"x-nr-request-id": "req_1"})
    assert absent.model_deprecated is None
    assert absent.deprecation_notice is None


def test_is_priced_and_cache_age_seconds_properties():
    from nroutersdk import nRouterResponseMeta
    meta_priced = nRouterResponseMeta.from_headers({
        "x-nr-request-cost": "0.001234",
        "x-nr-cost-status": "exact",
        "x-nr-response-cache-age": "42",
    })
    assert meta_priced.is_priced is True
    assert meta_priced.cache_age_seconds == 42

    meta_unpriced = nRouterResponseMeta.from_headers({
        "x-nr-cost-status": "zero_cost_tier",
    })
    assert meta_unpriced.is_priced is False
    assert meta_unpriced.cache_age_seconds == 0


# covers: SDK-10, SDK-8
def test_400_with_guardrail_blocked_header_maps_to_guardrail_error():
    err = status_error(400, "Refused by rule", {"x-nr-guardrails": "blocked", "x-nr-request-id": "req-123"})
    with pytest.raises(nRouterGuardrailBlockedError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.guardrails == "blocked"
    assert caught.value.request_id == "req-123"
    assert caught.value.meta is not None
    assert caught.value.meta.guardrails == "blocked"


def test_prepare_default_headers_tags_and_compress():
    from nroutersdk.client import _prepare_default_headers
    headers = _prepare_default_headers(
        tags={"env": "prod", "team": "data"},
        compress=True,
    )
    assert headers["x-nr-tags"] == "env=prod,team=data"
    assert headers["x-nr-compress"] == "true"


def test_credit_error_preserves_specific_gateway_codes():
    """Verify that specific 402 error codes like plan_allowance_exhausted and plan_required
    are preserved on nRouterCreditError instances instead of defaulting to insufficient_credits.
    """
    for code in ("plan_allowance_exhausted", "plan_required", "insufficient_credits"):
        err = status_error(402, f"Funding refusal: {code}", {"x-nr-request-id": "req-fund-1"}, code=code)
        with pytest.raises(nRouterCreditError) as caught:
            _maybe_raise_nrouter_error(err)
        assert caught.value.code == code
        assert caught.value.request_id == "req-fund-1"




@pytest.mark.parametrize(
    "status, code, expected",
    [
        (402, "insufficient_promo_credit", nRouterCreditError),
        (402, "insufficient_hack_credit", nRouterCreditError),
        (429, "pot_spend_limit_exceeded", nRouterRateLimitError),
        (429, "repeated_failed_request", nRouterRateLimitError),
        (400, "pot_route_feature_unsupported", nRouterRequestError),
    ],
)
def test_promo_and_hack_route_refusals_classify_and_keep_their_code(status, code, expected):
    """Promotional and hackathon pot refusals reach the class the spec names.

    An unmapped code raises the base class on purpose, so a missing entry would
    surface here as the wrong exception, not merely a missing name.
    """
    err = status_error(status, f"refused: {code}", {"x-nr-request-id": "req-pot-1"}, code=code)
    with pytest.raises(expected) as caught:
        _maybe_raise_nrouter_error(err)
    assert type(caught.value) is expected
    assert caught.value.code == code
    assert caught.value.request_id == "req-pot-1"


def test_budget_exceeded_402_maps_to_budget_exceeded_error_not_generic():
    """HTTP 402 with code='budget_exceeded' and message 'Key budget exceeded'
    (which does not begin with 'budget') maps to nRouterBudgetExceededError."""
    from nroutersdk import is_retryable, nRouterBudgetExceededError

    err = status_error(
        402,
        "Key budget exceeded",
        {"x-nr-request-id": "req-budget-402", "x-nr-limit-source": "budget"},
        code="budget_exceeded",
        error_type="budget_exceeded",
    )
    with pytest.raises(nRouterBudgetExceededError) as caught:
        _maybe_raise_nrouter_error(err)
    assert type(caught.value) is nRouterBudgetExceededError
    assert caught.value.code == "budget_exceeded"
    assert caught.value.status_code == 402
    assert caught.value.limit_source == "budget"
    assert caught.value.meta.limit_source == "budget"
    assert caught.value.request_id == "req-budget-402"
    assert is_retryable(caught.value) is False


def test_byok_funding_and_fallback_headers_are_parsed():
    """Verify BYOK funding/cost metadata and all six x-nr-byok-fallback reasons
    (including plan_inactive and credential_rejected)."""
    from nroutersdk import nRouterResponseMeta

    pure_byok = nRouterResponseMeta.from_headers({
        "x-nr-request-id": "req-byok-1",
        "x-nr-funding-source": "byok",
        "x-nr-cost-status": "byok",
    })
    assert pure_byok.funding_source == "byok"
    assert pure_byok.cost_status == "byok"
    assert pure_byok.cost is None
    assert pure_byok.is_priced is False
    assert pure_byok.byok_fallback is None

    for reason in (
        "credential_rejected",
        "permission_denied",
        "rate_limited",
        "overloaded",
        "connect_refused",
        "plan_inactive",
    ):
        fb = nRouterResponseMeta.from_headers({
            "x-nr-request-id": f"req-fb-{reason}",
            "x-nr-funding-source": "credits",
            "x-nr-cost-status": "exact",
            "x-nr-request-cost": "0.00125",
            "x-nr-byok-fallback": reason,
        })
        assert fb.funding_source == "credits"
        assert fb.byok_fallback == reason
        assert fb.is_priced is True
        assert fb.cost == 0.00125


@pytest.mark.parametrize(
    ("status", "code", "headers", "expected"),
    [
        (402, "byok_plan_required", {"x-nr-request-id": "req-byok-402"}, nRouterCreditError),
        (402, "card_required", {"x-nr-request-id": "req-card-402"}, nRouterCreditError),
        (
            429,
            "byok_fair_use_exceeded",
            {
                "x-nr-request-id": "req-byok-429",
                "x-nr-limit-source": "byok_fair_use",
                "retry-after": "3600",
            },
            nRouterRateLimitError,
        ),
        (
            401,
            "byok_credential_rejected",
            {"x-nr-request-id": "req-byok-401"},
            nRouterAuthenticationError,
        ),
        (
            409,
            "byok_credential_unavailable",
            {"x-nr-request-id": "req-byok-409"},
            nRouterError,
        ),
        (
            503,
            "rate_limit_unavailable",
            {"x-nr-request-id": "req-rl-503"},
            nRouterServiceError,
        ),
    ],
)
def test_byok_refusal_codes_classify_and_preserve_code_and_metadata(
    status, code, headers, expected
):
    err = status_error(status, f"BYOK refusal: {code}", headers, code=code)
    with pytest.raises(expected) as caught:
        _maybe_raise_nrouter_error(err)
    assert type(caught.value) is expected
    assert caught.value.code == code
    assert caught.value.status_code == status
    assert caught.value.request_id == headers["x-nr-request-id"]
    if code == "byok_fair_use_exceeded":
        assert caught.value.limit_source == "byok_fair_use"
        assert caught.value.retry_after == 3600
    if code == "rate_limit_unavailable":
        from nroutersdk import is_retryable

        assert is_retryable(caught.value) is True
        assert caught.value.retry_after is None


def test_rate_limit_unavailable_stream_frame_raises_retryable_service_error():
    from nroutersdk import is_retryable
    from nroutersdk.client import parse_stream_frame

    with pytest.raises(nRouterServiceError) as caught:
        parse_stream_frame(
            "error",
            '{"error":{"code":"rate_limit_unavailable","type":"service_unavailable","message":"rate limiting is temporarily unavailable; please retry"}}',
        )
    assert caught.value.code == "rate_limit_unavailable"
    assert is_retryable(caught.value) is True


@pytest.mark.parametrize(
    "code",
    ["cost_band_unsatisfiable", "fallback_not_allowed", "image_input_unsupported"],
)
def test_nrouter_auto_400_codes_raise_non_retryable_request_error(code):
    from nroutersdk import is_retryable

    with pytest.raises(nRouterRequestError) as caught:
        _maybe_raise_nrouter_error(
            status_error(400, f"refused: {code}", code=code, error_type="invalid_request_error")
        )
    assert caught.value.code == code
    assert caught.value.status_code == 400
    assert is_retryable(caught.value) is False


# covers: SDK-10
def test_guardrail_misconfigured_is_a_non_retryable_request_error():
    from nroutersdk import is_retryable

    rule_id = "7f9c2a1e-0000-4000-8000-000000000001"
    message = f"guardrail rule {rule_id} is misconfigured; fix it in the dashboard"
    with pytest.raises(nRouterRequestError) as caught:
        _maybe_raise_nrouter_error(
            status_error(422, message, code="guardrail_misconfigured", error_type="invalid_request_error")
        )
    assert type(caught.value) is nRouterRequestError
    assert caught.value.code == "guardrail_misconfigured"
    assert caught.value.status_code == 422
    assert is_retryable(caught.value) is False
    assert rule_id in str(caught.value)


def test_codeless_422_is_a_request_error():
    from nroutersdk import is_retryable

    with pytest.raises(nRouterRequestError) as caught:
        _maybe_raise_nrouter_error(status_error(422, "x"))
    assert type(caught.value) is nRouterRequestError
    assert caught.value.status_code == 422
    assert is_retryable(caught.value) is False


def test_guardrail_misconfigured_stream_frame_raises_request_error():
    from nroutersdk import is_retryable
    from nroutersdk.client import parse_stream_frame

    with pytest.raises(nRouterRequestError) as caught:
        parse_stream_frame(
            "error",
            '{"error":{"type":"invalid_request_error","code":"guardrail_misconfigured","message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"}}',
        )
    assert type(caught.value) is nRouterRequestError
    assert caught.value.code == "guardrail_misconfigured"
    assert is_retryable(caught.value) is False


def test_guardrail_not_found_is_a_request_error_never_a_guardrail_block():
    """spec errors.guardrail_not_found: 400, class nRouterRequestError.

    The message names a guardrail, so a classifier that let the message beat
    the code would report a content refusal for a request whose only fault is
    an unknown id in `nrouter_guardrails`. The code must win.
    """
    from nroutersdk import is_retryable

    err = status_error(
        400,
        'guardrail "gr_unknown" is not a pre-call guardrail of this organization',
        {"x-nr-request-id": "req-gnf"},
        code="guardrail_not_found",
        error_type="gateway_error",
    )
    with pytest.raises(nRouterRequestError) as caught:
        _maybe_raise_nrouter_error(err)
    assert not isinstance(caught.value, nRouterGuardrailBlockedError)
    assert caught.value.code == "guardrail_not_found"
    assert caught.value.status_code == 400
    assert caught.value.request_id == "req-gnf"
    assert is_retryable(caught.value) is False


# covers: SDK-10, SDK-8
def test_guardrail_unavailable_503_is_a_retryable_service_error_not_a_block():
    """spec response_headers.x-nr-guardrails.value_semantics.unavailable.

    An enforcing guardrail that could not run answers 503 with
    `error.type`/`error.code` `service_unavailable` and `x-nr-guardrails:
    unavailable`: the content was never judged, so the right client move is to
    retry, not to rewrite the prompt. It must never surface as a block.
    """
    from nroutersdk import is_retryable

    err = status_error(
        503,
        "a guardrail check is temporarily unavailable; please retry",
        {"x-nr-guardrails": "unavailable", "retry-after": "1", "x-nr-request-id": "req-gu"},
        code="service_unavailable",
        error_type="service_unavailable",
    )
    with pytest.raises(nRouterServiceError) as caught:
        _maybe_raise_nrouter_error(err)
    assert not isinstance(caught.value, nRouterGuardrailBlockedError)
    assert caught.value.code == "service_unavailable"
    assert caught.value.guardrails == "unavailable"
    assert caught.value.meta.guardrails == "unavailable"
    assert caught.value.retry_after == 1
    assert is_retryable(caught.value) is True


# covers: SDK-10
def test_precall_guardrail_block_with_current_envelope_is_typed_and_not_retryable():
    """spec errors.guardrail_blocked.detection.buffered — the contract arms.

    Current gateways send `guardrail_blocked` as both `type` and `code`, with
    `x-nr-guardrails: blocked`. Retrying an identical body is refused
    identically, so the error must not be retryable.
    """
    from nroutersdk import is_retryable

    err = status_error(
        400,
        "request blocked by a guardrail: policy",
        {"x-nr-guardrails": "blocked", "x-nr-request-id": "req-gb"},
        code="guardrail_blocked",
        error_type="guardrail_blocked",
    )
    with pytest.raises(nRouterGuardrailBlockedError) as caught:
        _maybe_raise_nrouter_error(err)
    assert caught.value.code == "guardrail_blocked"
    assert caught.value.guardrails == "blocked"
    assert is_retryable(caught.value) is False


# covers: SDK-8
@pytest.mark.parametrize(
    "token", ["none", "monitor", "redacted", "pass", "partial", "blocked", "unavailable"]
)
def test_every_guardrail_posture_token_reaches_the_metadata_verbatim(token):
    """spec response_headers.x-nr-guardrails.values — all seven, case-sensitive.

    The SDK surfaces the token exactly as sent; it never normalises or maps it
    to a neighbour, and an absent header stays None (no claim), never "none".
    """
    import json
    from pathlib import Path

    from nroutersdk import nRouterResponseMeta

    spec = json.loads(
        (Path(__file__).resolve().parents[3] / "spec" / "nrouter-sdk-spec.json").read_text()
    )
    assert token in spec["response_headers"]["x-nr-guardrails"]["values"]
    assert nRouterResponseMeta.from_headers({"x-nr-guardrails": token}).guardrails == token
    assert nRouterResponseMeta.from_headers({}).guardrails is None
    assert nRouterResponseMeta.from_headers({"x-nr-guardrails": "Blocked"}).guardrails == "Blocked"


# covers: SDK-10, SDK-12
def test_the_gateway_stream_cut_frame_raises_the_typed_guardrail_error():
    """spec errors.guardrail_blocked.detection.streaming — the exact cut frame.

    The terminal frame inside a 200 carries a top-level `"type":"error"` beside
    the OpenAI-shaped `error` object, and the status line already said 200 with
    a pre-call posture of `pass`. The typed error must still be raised.
    """
    from nroutersdk import nRouterResponseMeta
    from nroutersdk.client import parse_stream_frame

    meta = nRouterResponseMeta.from_headers(
        {"x-nr-guardrails": "pass", "x-nr-request-id": "req-cut"}
    )
    frame = (
        '{"type":"error","error":{"type":"guardrail_blocked",'
        '"message":"the response was withheld by an output guardrail",'
        '"code":"guardrail_blocked"}}'
    )
    with pytest.raises(nRouterGuardrailBlockedError) as caught:
        parse_stream_frame("error", frame, meta=meta)
    assert caught.value.request_id == "req-cut"
    assert caught.value.guardrails == "pass"


def test_redact_keys_masks_bearer_and_jwt_idempotently():
    from nroutersdk._errors import format_error, nRouterError, redact_keys

    jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
    raw = (
        f"Authorization: Bearer abcDEF_123.456~+/== "
        f"alt=bearer lowercase_token_99 "
        f"jwt={jwt} "
        f"key=sk-nrouter-SECRET123456 "
        f"upstream=sk-UPSTREAM987654"
    )
    redacted = redact_keys(raw)
    assert "abcDEF_123.456~+/==" not in redacted
    assert "lowercase_token_99" not in redacted
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in redacted
    assert "SECRET123456" not in redacted
    assert "UPSTREAM987654" not in redacted
    assert "Authorization: Bearer [REDACTED]" in redacted
    assert "alt=Bearer [REDACTED]" in redacted
    assert "jwt=[REDACTED_JWT]" in redacted
    assert "key=sk-nrouter-***" in redacted
    assert "upstream=sk-***" in redacted

    # Idempotent across repeated calls and error wrappers
    assert redact_keys(redacted) == redacted
    err = nRouterError(raw)
    assert err.message == redacted
    assert "abcDEF_123" not in str(err)
    assert "eyJhbGciOi" not in repr(err)
    assert "eyJhbGciOi" not in format_error(err)


@pytest.mark.parametrize(
    ("status", "body", "expected_retryable"),
    [
        (400, "<html>400 Bad Request: Bearer secret sk-nrouter-secret123456</html>", False),
        (405, "Method Not Allowed for Bearer secret sk-nrouter-secret123456", False),
        (408, "<html>408 Request Timeout: Bearer secret sk-nrouter-secret123456</html>", False),
        (413, "<html>413 Payload Too Large: Bearer secret sk-nrouter-secret123456</html>", False),
        (414, "URI Too Long: Bearer secret sk-nrouter-secret123456", False),
        (415, "Unsupported Media Type: Bearer secret sk-nrouter-secret123456", False),
        (422, "Unprocessable Entity: Bearer secret sk-nrouter-secret123456", False),
        (431, "Request Header Fields Too Large: Bearer secret sk-nrouter-secret123456", False),
    ],
)
def test_sync_client_non_json_waf_responses_raise_typed_request_error(
    status, body, expected_retryable
):
    from nroutersdk import is_retryable, nRouter

    req_id = f"req-waf-sync-{status}"
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            status,
            headers={"content-type": "text/html", "x-nr-request-id": req_id},
            text=body,
        )
    )
    with nRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=transport),
    ) as client:
        with pytest.raises(nRouterRequestError) as caught:
            client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )

    err = caught.value
    assert type(err) is nRouterRequestError
    assert err.status_code == status
    assert err.request_id == req_id
    assert err.meta is not None
    assert err.meta.request_id == req_id
    assert is_retryable(err) is expected_retryable
    assert "secret" not in err.message
    assert "sk-nrouter-secret123456" not in str(err)
    assert "Bearer [REDACTED]" in err.message
    assert "sk-nrouter-***" in err.message


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body", "expected_retryable"),
    [
        (400, "<html>400 Bad Request: Bearer secret sk-nrouter-secret123456</html>", False),
        (405, "Method Not Allowed for Bearer secret sk-nrouter-secret123456", False),
        (408, "<html>408 Request Timeout: Bearer secret sk-nrouter-secret123456</html>", False),
        (413, "<html>413 Payload Too Large: Bearer secret sk-nrouter-secret123456</html>", False),
        (414, "URI Too Long: Bearer secret sk-nrouter-secret123456", False),
        (415, "Unsupported Media Type: Bearer secret sk-nrouter-secret123456", False),
        (422, "Unprocessable Entity: Bearer secret sk-nrouter-secret123456", False),
        (431, "Request Header Fields Too Large: Bearer secret sk-nrouter-secret123456", False),
    ],
)
async def test_async_client_non_json_waf_responses_raise_typed_request_error(
    status, body, expected_retryable
):
    from nroutersdk import AsyncnRouter, is_retryable

    req_id = f"req-waf-async-{status}"
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            status,
            headers={"content-type": "text/plain", "x-nr-request-id": req_id},
            text=body,
        )
    )
    client = AsyncnRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.AsyncClient(transport=transport),
    )
    try:
        with pytest.raises(nRouterRequestError) as caught:
            await client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )
    finally:
        await client.close()

    err = caught.value
    assert type(err) is nRouterRequestError
    assert err.status_code == status
    assert err.request_id == req_id
    assert err.meta is not None
    assert err.meta.request_id == req_id
    assert is_retryable(err) is expected_retryable
    assert "secret" not in err.message
    assert "sk-nrouter-secret123456" not in str(err)
    assert "Bearer [REDACTED]" in err.message
    assert "sk-nrouter-***" in err.message


def test_non_json_400_with_guardrails_blocked_header_raises_guardrail_error():
    from nroutersdk import is_retryable, nRouter

    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            400,
            headers={"x-nr-guardrails": "blocked", "x-nr-request-id": "req-waf-gr"},
            text="Blocked with token Bearer secret sk-nrouter-secret123456",
        )
    )
    with nRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=transport),
    ) as client:
        with pytest.raises(nRouterGuardrailBlockedError) as caught:
            client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )

    err = caught.value
    assert err.status_code == 400
    assert err.request_id == "req-waf-gr"
    assert err.guardrails == "blocked"
    assert err.meta is not None
    assert err.meta.guardrails == "blocked"
    assert is_retryable(err) is False
    assert "secret" not in err.message
    assert "sk-nrouter-secret123456" not in err.message


def test_non_json_waf_extracts_x_request_id_fallback_and_truncates_excerpt():
    from nroutersdk import nRouter

    long_body = ("WAF rejected: " + ("a" * 300))
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            413,
            headers={"x-request-id": "req-fallback-413"},
            text=long_body,
        )
    )
    with nRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=transport),
    ) as client:
        with pytest.raises(nRouterRequestError) as caught:
            client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )

    assert caught.value.status_code == 413
    assert caught.value.request_id == "req-fallback-413"
    assert len(caught.value.message) <= 200


@pytest.mark.asyncio
async def test_unmarked_html_502_stays_raw_api_status_error_in_sync_and_async():
    from nroutersdk import AsyncnRouter, nRouter

    def make_502(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(502, headers={"content-type": "text/html"}, text="<html>gateway</html>")

    with nRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(make_502)),
    ) as sync_client:
        with pytest.raises(APIStatusError) as sync_caught:
            sync_client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )
        assert not isinstance(sync_caught.value, nRouterError)

    async_client = AsyncnRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(make_502)),
    )
    try:
        with pytest.raises(APIStatusError) as async_caught:
            await async_client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )
        assert not isinstance(async_caught.value, nRouterError)
    finally:
        await async_client.close()


@pytest.mark.parametrize(
    ("status", "headers", "expected_cls"),
    [
        (
            401,
            {"x-nr-request-id": "req-nr-401", "x-nr-auth-reason": "revoked_key"},
            nRouterAuthenticationError,
        ),
        (
            429,
            {"x-nr-request-id": "req-nr-429", "x-nr-limit-source": "rpm", "retry-after": "15"},
            nRouterRateLimitError,
        ),
        (502, {"x-nr-request-id": "req-nr-502"}, nRouterServiceError),
        (503, {"x-nr-request-id": "req-nr-503", "retry-after": "5"}, nRouterServiceError),
    ],
)
def test_non_json_401_429_5xx_with_x_nr_headers_classify_while_unmarked_stay_none(
    status, headers, expected_cls
):
    from nroutersdk import AsyncnRouter, nRouter

    body_text = f"<html>HTTP {status} Bearer secret sk-nrouter-secret123456</html>"

    # Marked with x-nr-* -> typed nRouterError
    with nRouter(
        api_key="sk-nrouter-test-only-not-a-real-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(status, headers=headers, text=body_text)
            )
        ),
    ) as client:
        with pytest.raises(expected_cls) as caught:
            client.chat.completions.create(
                model="gpt-5.4-mini",
                messages=[{"role": "user", "content": "hi"}],
            )

    err = caught.value
    assert type(err) is expected_cls
    assert err.status_code == status
    assert err.request_id == headers["x-nr-request-id"]
    assert err.meta is not None
    assert err.meta.request_id == headers["x-nr-request-id"]
    assert "secret" not in err.message
    assert "sk-nrouter-secret123456" not in err.message
    if expected_cls is nRouterAuthenticationError:
        assert err.auth_reason == "revoked_key"
    elif expected_cls is nRouterRateLimitError:
        assert err.limit_source == "rpm"
        assert err.retry_after == 15
    elif expected_cls is nRouterServiceError and "retry-after" in headers:
        assert err.retry_after == 5

    # Unmarked (no x-nr-* headers) -> returns None from _maybe_raise_nrouter_error
    req = httpx.Request("POST", "https://api.nrouter.ai/v1/chat/completions")
    unmarked_resp = httpx.Response(status, request=req, text=body_text)
    assert (
        _maybe_raise_nrouter_error(APIStatusError("err", response=unmarked_resp, body=None))
        is None
    )


def test_base_nrouter_error_exposes_auth_reason_uniformly_on_403_409_and_meta():
    from nroutersdk import (
        nRouter,
        nRouterError,
        nRouterRequestError,
        nRouterResponseMeta,
    )

    direct = nRouterError("refused", auth_reason="key_blocked")
    assert direct.auth_reason == "key_blocked"

    meta = nRouterResponseMeta.from_headers({"x-nr-auth-reason": "key_model_not_allowed"})
    from_meta = nRouterError("denied", status_code=403, meta=meta)
    assert from_meta.auth_reason == "key_model_not_allowed"

    # Subclasses inherit auth_reason without AttributeError
    req_err = nRouterRequestError("bad", meta=meta)
    assert req_err.auth_reason == "key_model_not_allowed"
    assert nRouterError("plain").auth_reason is None

    # End-to-end 403 and 409 responses with x-nr-auth-reason
    for status, code, reason in [
        (403, "model_denied_by_key", "key_model_not_allowed"),
        (409, "byok_credential_unavailable", "key_blocked"),
        (403, None, "key_route_not_allowed"),
    ]:
        with nRouter(
            api_key="sk-nrouter-test-only-not-a-real-key",
            base_url="https://api.nrouter.ai/v1",
            http_client=httpx.Client(
                transport=httpx.MockTransport(
                    lambda _req, s=status, c=code, r=reason: httpx.Response(
                        s,
                        headers={"x-nr-request-id": "req-ar", "x-nr-auth-reason": r},
                        json={"error": {"message": "refused", **({"code": c} if c else {})}},
                    )
                )
            ),
        ) as client:
            with pytest.raises(nRouterError) as caught:
                client.chat.completions.create(
                    model="gpt-5.4-mini",
                    messages=[{"role": "user", "content": "hi"}],
                )
        assert caught.value.auth_reason == reason


@pytest.mark.asyncio
async def test_python_client_api_key_rotation_and_explicit_auth_override():
    from nroutersdk import AsyncnRouter, nRouter

    # 1. Sync rotation across messages, videos, nrouter_models, mcp + dict indexing
    seen_auth: list[str | None] = []

    def sync_handler(req: httpx.Request) -> httpx.Response:
        seen_auth.append(req.headers.get("authorization"))
        if req.url.path == "/mcp":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})
        return httpx.Response(200, json={"ok": True, "data": []})

    with nRouter(
        api_key="sk-nrouter-key-one",
        base_url="https://api.nrouter.ai/v1",
        host="azure",
        http_client=httpx.Client(transport=httpx.MockTransport(sync_handler)),
    ) as client:
        assert client._nrouter_headers["x-nr-host"] == "azure"
        assert client._nrouter_headers["Authorization"] == "Bearer sk-nrouter-key-one"

        client.api_key = "sk-nrouter-key-two"
        assert client._nrouter_headers["Authorization"] == "Bearer sk-nrouter-key-two"

        client.messages.create(model="claude-3-5-sonnet", messages=[{"role": "user", "content": "hi"}])
        client.videos.create(model="sora-2", prompt="ocean")
        client.nrouter_models.list()
        client.mcp.list()

    assert seen_auth == ["Bearer sk-nrouter-key-two"] * 4

    # 2. Async rotation across messages, videos, nrouter_models, mcp
    async_seen_auth: list[str | None] = []

    async def async_handler(req: httpx.Request) -> httpx.Response:
        async_seen_auth.append(req.headers.get("authorization"))
        if req.url.path == "/mcp":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"tools": []}})
        return httpx.Response(200, json={"ok": True, "data": []})

    async_client = AsyncnRouter(
        api_key="sk-nrouter-async-one",
        base_url="https://api.nrouter.ai/v1",
        host="azure",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(async_handler)),
    )
    try:
        assert async_client._nrouter_headers["x-nr-host"] == "azure"
        async_client.api_key = "sk-nrouter-async-two"
        assert async_client._nrouter_headers["Authorization"] == "Bearer sk-nrouter-async-two"

        await async_client.messages.create(
            model="claude-3-5-sonnet", messages=[{"role": "user", "content": "hi"}]
        )
        await async_client.videos.create(model="sora-2", prompt="ocean")
        await async_client.nrouter_models.list()
        await async_client.mcp.list()
    finally:
        await async_client.close()

    assert async_seen_auth == ["Bearer sk-nrouter-async-two"] * 4

    # 3. Explicit caller-supplied Authorization in default_headers is respected even after key mutation
    override_seen: list[str | None] = []
    with nRouter(
        api_key="sk-nrouter-initial",
        base_url="https://api.nrouter.ai/v1",
        default_headers={"Authorization": "Bearer caller-custom-token"},
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda req: (
                    override_seen.append(req.headers.get("authorization")),
                    httpx.Response(200, json={"data": []}),
                )[1]
            )
        ),
    ) as override_client:
        override_client.api_key = "sk-nrouter-rotated"
        assert override_client._nrouter_headers["Authorization"] == "Bearer caller-custom-token"
        override_client.nrouter_models.list()

    assert override_seen == ["Bearer caller-custom-token"]


def test_q22_twelve_new_spec_codes_sse_and_cost_safety():
    import json
    from nroutersdk import is_retryable, nRouterConfigurationError, nRouterResponseMeta
    from nroutersdk.client import parse_stream_frame
    from nroutersdk._options import build_extra_body

    cases = [
        ("body_too_large", 502, nRouterError, False),
        ("company_sign_in_required", 401, nRouterAuthenticationError, False),
        ("context_ceiling_missing", 400, nRouterRequestError, False),
        ("key_blocked", 401, nRouterAuthenticationError, False),
        ("key_model_not_allowed", 403, nRouterError, False),
        ("max_output_tokens_too_small", 400, nRouterRequestError, False),
        ("not_found", 404, nRouterError, False),
        ("org_web_search_disabled", 403, nRouterError, False),
        ("payload_too_large", 413, nRouterRequestError, False),
        ("platform_maintenance", 503, nRouterServiceError, True),
        ("timeout", 504, nRouterError, False),
        ("upstream_error", 502, nRouterServiceError, True),
    ]
    for code, status, expected_cls, expected_retry in cases:
        with pytest.raises(expected_cls) as exc_info:
            _maybe_raise_nrouter_error(status_error(status, f"msg for {code}", code=code))
        assert type(exc_info.value) is expected_cls
        assert exc_info.value.code == code
        assert is_retryable(exc_info.value) is expected_retry

    # Consolidated SSE error frame classifier handles model_not_found -> nRouterNotFoundError
    with pytest.raises(nRouterNotFoundError) as sse_exc:
        parse_stream_frame(
            "error",
            json.dumps({"error": {"code": "model_not_found", "message": "unknown model"}}),
            nRouterResponseMeta(request_id="req-sse-404"),
        )
    assert sse_exc.value.code == "model_not_found"

    # Rule #28 cost & integer safety: NaN, Infinity, -Infinity, negative, 1e-999 underflow
    for bad in ("NaN", "Infinity", "-Infinity", "-1.0", "1e-999"):
        meta = nRouterResponseMeta.from_headers(
            {"x-nr-request-cost": bad, "x-nr-cost-status": "exact", "x-nr-input-tokens": "-5"}
        )
        assert meta.cost is None
        assert meta.is_priced is False
        assert meta.input_tokens is None

    # nrouter_tags option builder validation
    assert build_extra_body(tags={"env": "prod"}) == {"nrouter_tags": {"env": "prod"}}
    assert build_extra_body(tags={}) == {}
    with pytest.raises(nRouterConfigurationError):
        build_extra_body(tags={f"k{i}": "v" for i in range(17)})
    with pytest.raises(nRouterConfigurationError):
        build_extra_body(tags={"k" * 65: "v"})
    with pytest.raises(nRouterConfigurationError):
        build_extra_body(tags={"k": "v" * 257})
