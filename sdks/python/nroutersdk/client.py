"""nRouter client — thin wrapper around the OpenAI SDK."""

from __future__ import annotations

import asyncio
import builtins
from functools import cached_property
import ipaddress
import json
import os
import re
import time
from typing import TYPE_CHECKING, Any, AsyncIterator, Iterator, Literal, Mapping, Sequence, cast
from urllib.parse import quote, urlparse

if TYPE_CHECKING:
    try:
        import httpx2 as httpx
    except ImportError:
        import httpx as httpx  # type: ignore[no-redef]
else:
    try:
        import openai._base_client as _oai_base
        _httpx = getattr(_oai_base, "httpx2", getattr(_oai_base, "httpx", None))
    except (ImportError, AttributeError):
        _httpx = None

    if _httpx is None:
        try:
            import httpx2 as _httpx
        except ImportError:
            import httpx as _httpx  # type: ignore[no-redef]

    httpx = _httpx
from openai import APIError, APIStatusError
from openai import AsyncOpenAI as _AsyncOpenAI
from openai import AsyncStream as _AsyncStream
from openai import OpenAI as _OpenAI
from openai import Stream as _Stream
from openai._legacy_response import LegacyAPIResponse as _LegacyAPIResponse
from openai._response import BaseAPIResponse as _BaseAPIResponse
from openai.resources.models import AsyncModels as _OpenAIAsyncModels
from openai.resources.models import Models as _OpenAIModels

from nroutersdk._errors import (
    nRouterAuthenticationError,
    nRouterBudgetExceededError,
    nRouterConfigurationError,
    nRouterCreditError,
    nRouterError,
    nRouterGuardrailBlockedError,
    nRouterNotFoundError,
    nRouterRateLimitError,
    nRouterRegionUnavailableError,
    nRouterRequestError,
    nRouterServiceError,
    parse_retry_after,
    redact_keys,
)
from nroutersdk._options import (
    TRACE_HEADER,
    TRACE_STAGES_HEADER,
    HostName,
    TraceLevel,
    build_extra_body,
    format_host,
    format_trace,
    vet_extra,
)
from nroutersdk._response import nRouterResponseMeta
from nroutersdk._unsupported import UNSUPPORTED
from nroutersdk.decisions import (
    DecisionInput,
    DecisionQuestion,
    DecisionResponse,
    build_decision_payload,
)
from nroutersdk.mcp import _AsyncMCP, _MCP
from nroutersdk.sampling import build_sampling_params

if TYPE_CHECKING:
    from typing_extensions import Self

    # Route-specific compile-time proof for the resources this hybrid client
    # inherits from the bounded OpenAI dependency. Native nRouter additions
    # (Messages and video collection) are checked separately. Mypy resolves
    # every attribute chain here; one removed vendor resource fails the build.
    def _typecheck_openai_delegation(sync: _OpenAI, asynchronous: _AsyncOpenAI) -> None:
        _ = (
            sync.chat.completions.create,
            sync.completions.create,
            sync.embeddings.create,
            sync.images.generate,
            sync.audio.speech.create,
            sync.audio.transcriptions.create,
            sync.models.list,
            sync.models.retrieve,
            sync.responses.create,
            sync.audio.translations.create,
            asynchronous.chat.completions.create,
            asynchronous.completions.create,
            asynchronous.embeddings.create,
            asynchronous.images.generate,
            asynchronous.audio.speech.create,
            asynchronous.audio.transcriptions.create,
            asynchronous.models.list,
            asynchronous.models.retrieve,
            asynchronous.responses.create,
            asynchronous.audio.translations.create,
        )

_DEFAULT_BASE_URL = "https://api.nrouter.ai/v1"
_ENV_KEY = "NROUTER_API_KEY"
_ENV_BASE_URL = "NROUTER_BASE_URL"
_KEY_PREFIX = "sk-nrouter-"

#: Default model for the convenience wrapper.
#:
#: Kept in ONE place because it was previously a literal in a keyword default,
#: which is how it drifted to `gpt-4o` and stayed there. Any surface that needs
#: a default imports this name.
#:
#: It MUST be a model the gateway serves on `/v1/chat/completions`, because that
#: is the only wire `_nRouterChat.chat()` posts to — there is no per-model wire
#: switch here. The gateway resolves a provider endpoint PER WIRE and answers
#: 404 `model_unavailable_on_route` when the provider declares none, so an
#: Anthropic id (Messages-only) was a 404 out of the box for anyone who called
#: `client.nrouter.chat(messages)` without naming a model. `gpt-5.4-mini` is the
#: Rule #14 source-of-truth default and is served on this wire. Pinned by
#: `tests/test_defaults.py` and by `conformance/source_defaults.py`.
DEFAULT_MODEL = "gpt-5.4-mini"


def uses_messages_wire(model: str, provider: str | None = None) -> bool:
    """True when a model family is served by the gateway on /v1/messages rather
    than /v1/chat/completions."""
    m = (model or "").lower()
    if any(k in m for k in ("claude", "anthropic", "haiku", "sonnet", "opus")):
        return True
    return "anthropic" in (provider or "").lower()


# ---------------------------------------------------------------------------
# Transport defaults
# ---------------------------------------------------------------------------

#: Automatic client-side retries. ZERO, deliberately.
#:
#: NO CLIENT-SIDE RETRY ON A BILLED POST. The vendor client defaults to TWO
#: automatic retries on 408, 409, 429 and every 5xx, and subclassing it without
#: saying otherwise inherited that default onto `/v1/chat/completions`,
#: `/v1/responses`, `/v1/embeddings`, `/v1/images/generations`,
#: `/v1/audio/speech`, `/v1/audio/transcriptions` and `/v1/videos` — none of
#: which are idempotent. Gateway gate 8 is explicit that a retry is a SECOND
#: CALL and a SECOND BILL: the gateway reserves credit exactly once per customer
#: request and owns retry and failover on its own side, above the provider and
#: below that reservation, so a client retrying on top of it pays twice for one
#: answer and the gateway has nothing to dedupe the second call against.
#:
#: The dangerous case is the timeout or the 5xx, not the honest refusal. The
#: gateway may have accepted, dispatched and billed the request before the
#: socket died, so the attempt that "failed" is a completed purchase and the
#: retry buys another one. A 400 is safe and is not retried by anyone.
#:
#: OVERRIDABLE: `nRouter(max_retries=3)` is honoured exactly as passed.
#:
#: NOT PER-METHOD, and that is a loss taken knowingly. The JS SDK forces 0 only
#: on the billed non-GET paths and leaves GET on the caller's setting, because
#: the vendor JS client accepts `maxRetries` as a PER-REQUEST option. The Python
#: vendor client does not expose one: no resource method takes `max_retries`
#: (measured — `chat.completions.create` and friends surface only
#: `extra_headers`, `extra_query`, `extra_body` and `timeout`), and the two
#: public levers, the constructor and `client.with_options(max_retries=n)`, are
#: both per-CLIENT and method-blind. Splitting by method would mean overriding
#: the private `request()` on the hot path of both the sync and the async
#: client, and the failure mode of that after an upstream signature change is
#: SILENT: `super()` is still called, unchanged, and billed POSTs quietly get
#: vendor retries back. A silent money defect is worse than the loss below.
#:
#: WHAT WAS GIVEN UP: the two inherited GETs, `models.list()` and
#: `models.retrieve()`, no longer retry a transient 5xx by themselves. Nothing
#: else changes, and the SDK gets MORE consistent rather than less — the
#: nRouter-native helpers (`nrouter_models.list()`, `messages`, `videos`) go
#: straight through `self._client`, a plain httpx client that has never had
#: retries at all, so every GET here now behaves one way instead of two. A
#: caller who wants it back asks per call, on the vendor's own public API, and
#: arms no POST doing so::
#:
#:     client.with_options(max_retries=2).models.list()
DEFAULT_MAX_RETRIES = 0

#: Per-attempt timeout: 600 s in total, 10 s to connect.
#:
#: EXPLICIT rather than inherited. The vendor's own default happens to be 600 s
#: with a 5 s connect today, but this number is load-bearing here in a way it is
#: not there: with retries off (above) a timeout is FINAL, so it has to be
#: generous enough for the slowest thing the gateway legitimately does rather
#: than for the typical one. 600 s covers a long reasoning completion, a
#: full-length speech synthesis and a large image or transcription response. The
#: video routes never need it — `videos.create` returns a job id and the render
#: is polled — so nothing here waits on a generation to finish.
#:
#: The connect leg is 10 s rather than 5 s for the same reason: a cold TLS
#: handshake on a slow corporate or CI network is no longer retried away, and
#: 10 s still fails fast against a genuinely unreachable host.
#:
#: OVERRIDABLE, and it does not steal a custom transport's own setting — see
#: `_apply_transport_defaults`.
DEFAULT_TIMEOUT = httpx.Timeout(600.0, connect=10.0)

#: httpx's own default, which the vendor uses as a STRUCTURAL sentinel for "this
#: custom http_client was never given a timeout". Constructed rather than
#: imported because upstream it is the private `httpx2._config`
#: `DEFAULT_TIMEOUT_CONFIG`; measured equal to it on httpx2 2.12.0.
_HTTPX_DEFAULT_TIMEOUT = httpx.Timeout(5.0)


def _apply_transport_defaults(kwargs: dict[str, Any]) -> None:
    """Pin retries and timeout without overruling what the caller asked for.

    Both defaults are applied through `kwargs`, so an explicit `max_retries=` or
    `timeout=` wins by simply being there already.

    The `http_client` branch reproduces the vendor's own precedence rule: given
    no `timeout`, it adopts a custom client's timeout when that client carries a
    non-default one. Passing ours unconditionally would silently overrule a
    caller who had configured their transport for a corporate proxy — which is
    the README's own worked example — so in that one case the default is left
    alone and the caller's client decides.
    """
    kwargs.setdefault("max_retries", DEFAULT_MAX_RETRIES)
    if "timeout" in kwargs:
        return
    supplied = kwargs.get("http_client")
    if supplied is not None:
        supplied_timeout = getattr(supplied, "timeout", _HTTPX_DEFAULT_TIMEOUT)
        if supplied_timeout != _HTTPX_DEFAULT_TIMEOUT:
            return
    kwargs["timeout"] = DEFAULT_TIMEOUT


def _resolve_api_key(api_key: str | None) -> str:
    resolved_key = api_key or os.environ.get(_ENV_KEY)
    if not resolved_key or not resolved_key.startswith(_KEY_PREFIX):
        raise ValueError(
            f"nRouter API keys must start with {_KEY_PREFIX!r}; pass api_key or set {_ENV_KEY}."
        )
    return resolved_key


def _resolve_base_url(base_url: str | None) -> str:
    """Resolve API base URL from parameter, NROUTER_BASE_URL env, or default."""
    raw = (base_url or os.environ.get(_ENV_BASE_URL) or _DEFAULT_BASE_URL).strip()
    if any(c in raw for c in "\r\n\t"):
        raise ValueError("Base URL contains invalid control characters or whitespace")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"invalid nRouter gateway URL scheme '{parsed.scheme}'")
    if parsed.username or parsed.password:
        raise ValueError("nRouter gateway URL must not contain credentials")
    host = (parsed.hostname or "").strip("[]").lower()
    if not host:
        raise ValueError("nRouter gateway URL must include a host")
    is_loopback = host in ("localhost", "0.0.0.0") or host.endswith(".local")
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
    if parsed.scheme == "http" and not is_loopback:
        raise ValueError("nRouter gateway URL must use HTTPS; HTTP is allowed only for loopback development")
    return raw.rstrip("/")


def _prepare_default_headers(
    default_headers: Mapping[str, str] | None = None,
    trace_id: str | None = None,
    session_id: str | None = None,
    tags: Mapping[str, str] | Sequence[str] | str | None = None,
    compress: bool | str | None = None,
    host: HostName | None = None,
    trace: TraceLevel | bool | str | None = None,
    trace_stages: TraceLevel | bool | str | None = None,
) -> dict[str, str]:
    if trace_id is not None and any(c in trace_id for c in "\r\n"):
        raise ValueError("trace_id must not contain CRLF characters")
    if session_id is not None and any(c in session_id for c in "\r\n"):
        raise ValueError("session_id must not contain CRLF characters")
    headers = dict(default_headers or {})
    headers.setdefault("x-nr-client-language", "python")
    if trace_id:
        headers["x-nr-trace-id"] = trace_id
    if session_id:
        headers["x-nr-session-id"] = session_id
    if tags:
        if isinstance(tags, str):
            tag_str = tags
        elif isinstance(tags, Mapping):
            tag_str = ",".join(f"{k}={v}" for k, v in tags.items())
        else:
            tag_str = ",".join(str(t) for t in tags)
        if any(c in tag_str for c in "\r\n"):
            raise ValueError("tags must not contain CRLF characters")
        headers["x-nr-tags"] = tag_str
    if compress is not None:
        val = str(compress).lower() if isinstance(compress, bool) else str(compress).strip()
        if any(c in val for c in "\r\n"):
            raise ValueError("compress must not contain CRLF characters")
        headers["x-nr-compress"] = val
    if host is not None:
        headers["x-nr-host"] = format_host(host)
    if trace is not None:
        headers[TRACE_HEADER] = format_trace(trace, "trace")
    if trace_stages is not None:
        headers[TRACE_STAGES_HEADER] = format_trace(trace_stages, "trace_stages")
    return headers


def extract_trace_headers(meta: Any) -> dict[str, str]:
    """Extract trace routing headers from response metadata, headers mapping, or dict."""
    out: dict[str, str] = {}
    if meta is None:
        return out
    if isinstance(meta, Mapping):
        for k, v in meta.items():
            kl = str(k).lower()
            if kl in ("x-nr-request-id", "x-nr-trace-id", "x-nr-session-id"):
                out[kl] = str(v)
    elif hasattr(meta, "headers") and isinstance(meta.headers, Mapping):
        for k, v in meta.headers.items():
            kl = str(k).lower()
            if kl in ("x-nr-request-id", "x-nr-trace-id", "x-nr-session-id"):
                out[kl] = str(v)
    req_id = getattr(meta, "request_id", None)
    if req_id and isinstance(req_id, str):
        out["x-nr-request-id"] = req_id
    trace_id = getattr(meta, "trace_id", None)
    if trace_id and isinstance(trace_id, str):
        out["x-nr-trace-id"] = trace_id
    session_id = getattr(meta, "session_id", None)
    if session_id and isinstance(session_id, str):
        out["x-nr-session-id"] = session_id
    return out


def with_trace_context(
    headers: Mapping[str, str] | None = None,
    trace_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, str]:
    """Return a new dict with trace headers injected, sanitizing any CRLF characters."""
    if trace_id is not None and any(c in trace_id for c in "\r\n"):
        raise ValueError("trace_id must not contain CRLF characters")
    if session_id is not None and any(c in session_id for c in "\r\n"):
        raise ValueError("session_id must not contain CRLF characters")
    out: dict[str, str] = {}
    if headers:
        for k, v in headers.items():
            if isinstance(v, str) and not any(c in v for c in "\r\n"):
                out[k] = v
    if trace_id:
        out["x-nr-trace-id"] = trace_id
    if session_id:
        out["x-nr-session-id"] = session_id
    return out


# ---------------------------------------------------------------------------
# Helper: convert OpenAI APIStatusError into typed nRouter errors
# ---------------------------------------------------------------------------

# Every stable gateway code with a dedicated class, except the rate-limit codes
# below (they also carry `Retry-After` and the limit source).
_ERROR_CLASS_BY_CODE: dict[str, type[nRouterError]] = {
    "invalid_request": nRouterRequestError,
    "input_too_large": nRouterRequestError,
    "max_output_tokens_too_large": nRouterRequestError,
    "fallback_not_allowed": nRouterRequestError,
    "guardrail_not_found": nRouterRequestError,
    "guardrail_misconfigured": nRouterRequestError,
    "image_input_unsupported": nRouterRequestError,
    "pot_route_feature_unsupported": nRouterRequestError,
    "cost_band_unsatisfiable": nRouterRequestError,
    "waf_method_not_allowed": nRouterRequestError,
    "waf_uri_too_long": nRouterRequestError,
    "waf_malformed_path": nRouterRequestError,
    "waf_malformed_headers": nRouterRequestError,
    "waf_ambiguous_length": nRouterRequestError,
    "waf_headers_too_large": nRouterRequestError,
    "waf_unsupported_media_type": nRouterRequestError,
    "waf_body_too_large": nRouterRequestError,
    "waf_body_too_complex": nRouterRequestError,
    "waf_body_read_timeout": nRouterRequestError,
    "context_ceiling_missing": nRouterRequestError,
    "max_output_tokens_too_small": nRouterRequestError,
    "payload_too_large": nRouterRequestError,
    "guardrail_blocked": nRouterGuardrailBlockedError,
    "invalid_api_key": nRouterAuthenticationError,
    "company_sign_in_required": nRouterAuthenticationError,
    "key_blocked": nRouterAuthenticationError,
    "byok_credential_rejected": nRouterAuthenticationError,
    "insufficient_credits": nRouterCreditError,
    "plan_allowance_exhausted": nRouterCreditError,
    "plan_required": nRouterCreditError,
    "insufficient_promo_credit": nRouterCreditError,
    "insufficient_hack_credit": nRouterCreditError,
    "byok_plan_required": nRouterCreditError,
    "card_required": nRouterCreditError,
    "budget_exceeded": nRouterBudgetExceededError,
    "model_not_found": nRouterNotFoundError,
    "credit_check_failed": nRouterServiceError,
    "service_unavailable": nRouterServiceError,
    "rate_limit_unavailable": nRouterServiceError,
    "platform_maintenance": nRouterServiceError,
    "upstream_error": nRouterServiceError,
    "model_unavailable_in_region": nRouterRegionUnavailableError,
    "model_unavailable_for_organization": nRouterRegionUnavailableError,
    "organization_details_required": nRouterRegionUnavailableError,
    "nrouter_unavailable_in_region": nRouterRegionUnavailableError,
}

_RATE_LIMIT_CODES = frozenset(
    {
        "rate_limit_exceeded",
        "repeated_failed_request",
        "tpm_limit_exceeded",
        "pot_spend_limit_exceeded",
        "byok_fair_use_exceeded",
    }
)

_BASE_CLASS_CODES = frozenset(
    {
        "model_denied_by_org",
        "model_denied_by_team",
        "model_denied_by_key",
        "model_not_on_key_host",
        "host_not_allowed_for_key",
        "byok_credential_unavailable",
        "body_too_large",
        "key_model_not_allowed",
        "not_found",
        "org_web_search_disabled",
        "timeout",
    }
)

_WAF_EDGE_STATUSES = frozenset({400, 405, 408, 413, 414, 415, 422, 431})


def _maybe_raise_non_json_error(err: APIStatusError) -> None:
    """Classify non-JSON edge WAF and nRouter-marked error responses."""
    headers = err.response.headers
    status = err.status_code
    meta = nRouterResponseMeta.from_headers(headers)
    request_id = headers.get("x-nr-request-id") or headers.get("x-request-id")
    guardrails = headers.get("x-nr-guardrails")

    try:
        raw_text = (err.response.text or "").strip()
    except Exception:
        raw_text = ""
    excerpt = redact_keys(raw_text[:200]) if raw_text else ""
    message = excerpt or redact_keys(str(err)) or f"HTTP {status}"

    if status in _WAF_EDGE_STATUSES:
        if status == 400 and guardrails == "blocked":
            raise nRouterGuardrailBlockedError(
                message,
                request_id=request_id,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise nRouterRequestError(
            message,
            request_id=request_id,
            status_code=status,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if not any(str(k).lower().startswith("x-nr-") for k in headers):
        return

    if status == 401:
        raise nRouterAuthenticationError(
            message,
            request_id=request_id,
            auth_reason=headers.get("x-nr-auth-reason"),
            guardrails=guardrails,
            meta=meta,
        ) from err
    if status == 429:
        raise nRouterRateLimitError(
            message,
            request_id=request_id,
            limit_source=headers.get("x-nr-limit-source"),
            retry_after=parse_retry_after(headers.get("retry-after")),
            guardrails=guardrails,
            meta=meta,
        ) from err
    if status == 504:
        raise nRouterError(
            message,
            request_id=request_id,
            status_code=status,
            guardrails=guardrails,
            meta=meta,
        ) from err
    if 500 <= status < 600:
        raise nRouterServiceError(
            message,
            request_id=request_id,
            retry_after=parse_retry_after(headers.get("retry-after")),
            status_code=status,
            guardrails=guardrails,
            meta=meta,
        ) from err


def _maybe_raise_nrouter_error(err: APIStatusError) -> None:
    """Re-raise an OpenAI ``APIStatusError`` as the matching nRouter error.

    THE ENVELOPE. Measured against a live gateway on 2026-08-25, every gateway
    error body is built by `GatewayError::into_response` and looks like::

        {"error": {"type": "gateway_error", "message": "unknown model: gpt-9"}}

    Two things follow, and the pre-2.1.0 client got both wrong. There is no
    top-level ``code`` key, and the top-level ``error`` is an OBJECT, not a
    string. That client read ``body["code"]`` (always absent, so no branch ever
    matched) and ``body["error"]`` as the message (a dict, so a customer's log
    would have received a stringified mapping). It also read ``type``, which is
    the constant ``"gateway_error"`` on every single error and therefore
    classifies nothing.

    Classification is by STATUS plus the message, because status is what the
    gateway actually varies. The two 400s are separated on the message because
    that is the only signal present: a guardrail block and a malformed body
    share a status code.

    Returning ``None`` leaves the original ``APIStatusError`` to propagate,
    which is correct for anything outside this table — reclassifying an
    unrecognised failure would assert knowledge we do not have.
    """
    try:
        body = err.response.json()
    except (TypeError, ValueError):
        _maybe_raise_non_json_error(err)
        return
    if not isinstance(body, dict):
        return

    error = body.get("error")
    param = None
    error_type = None
    if isinstance(error, dict):
        message = error.get("message") or str(err)
        # The gateway names a stable code inside the error object when it can.
        # It is not the classifier — status is, per the note above — but where
        # two codes share one status it is the only thing that separates them.
        gateway_code = error.get("code") if isinstance(error.get("code"), str) else None
        param = error.get("param") if isinstance(error.get("param"), str) else None
        error_type = error.get("type") if isinstance(error.get("type"), str) else None
    elif isinstance(error, str):
        message = error
        gateway_code = None
    else:
        message = str(err)
        gateway_code = None

    headers = err.response.headers
    request_id = headers.get("x-nr-request-id") or body.get("request_id")
    status = err.status_code
    meta = nRouterResponseMeta.from_headers(headers)
    guardrails = headers.get("x-nr-guardrails")

    # A code, when the gateway sends one, is the strongest signal and the only
    # thing separating `rate_limit_exceeded` from `tpm_limit_exceeded`. The main
    # error path sends none — see the note above — so this is a preference, not
    # the primary route, and it stays forward-compatible with a gateway that
    # starts sending codes on every path.
    #
    # Every pre-egress refusal code MUST be listed. An
    # unrecognized code is deliberately NOT allowed to fall through to status
    # classification below — it raises the base ``nRouterError`` instead — so an
    # unmapped code here is a real misclassification, not merely a missing name.
    if gateway_code is None and error_type in (
        _ERROR_CLASS_BY_CODE.keys() | _RATE_LIMIT_CODES | _BASE_CLASS_CODES
    ):
        gateway_code = error_type

    if gateway_code in _ERROR_CLASS_BY_CODE:
        cls = _ERROR_CLASS_BY_CODE[gateway_code]
        if cls is nRouterAuthenticationError:
            raise nRouterAuthenticationError(
                message,
                request_id=request_id,
                auth_reason=headers.get("x-nr-auth-reason"),
                code=gateway_code,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        if cls is nRouterServiceError:
            # `credit_check_failed` and `service_unavailable` share this class.
            # Without the code the exception reports the class default, so a
            # caller branching on the stable code gets the wrong one.
            raise nRouterServiceError(
                message,
                request_id=request_id,
                retry_after=parse_retry_after(headers.get("retry-after")),
                code=gateway_code,
                status_code=status,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        if cls is nRouterRequestError:
            raise cls(
                message,
                request_id=request_id,
                code=gateway_code,
                status_code=status,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise cls(
            message,
            request_id=request_id,
            code=gateway_code,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err
    if gateway_code in _RATE_LIMIT_CODES:
        retry_after_hdr = headers.get("retry-after")
        raise nRouterRateLimitError(
            message,
            request_id=request_id,
            limit_source=headers.get("x-nr-limit-source"),
            retry_after=parse_retry_after(retry_after_hdr),
            code=gateway_code,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err
    if gateway_code in _BASE_CLASS_CODES:
        # 403/404/409/502/504 codes intentionally classified as the base nRouterError
        # (non-retryable; preserves exact code and HTTP status).
        raise nRouterError(
            message,
            request_id=request_id,
            code=gateway_code,
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err
    if gateway_code:
        # A code we do NOT know must not fall through to status classification.
        # An unknown code on a 503 would become a retryable nRouterServiceError
        # carrying the fabricated code `service_unavailable` — a confident wrong
        # answer. Keep the base class and the code the gateway actually sent,
        # which is what the other SDKs' `Other` variant does.
        raise nRouterError(
            message,
            request_id=request_id,
            code=gateway_code,
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 400:
        if guardrails == "blocked" or error_type == "guardrail_blocked" or "guardrail" in message.lower():
            raise nRouterGuardrailBlockedError(
                message,
                request_id=request_id,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise nRouterRequestError(
            message,
            request_id=request_id,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status in (405, 408, 413, 414, 415, 422, 431):
        raise nRouterRequestError(
            message,
            request_id=request_id,
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 401:
        raise nRouterAuthenticationError(
            message,
            request_id=request_id,
            auth_reason=headers.get("x-nr-auth-reason"),
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status in (403, 409):
        # A permission or credential-state refusal with no code: the base class keeps the status.
        raise nRouterError(
            message,
            request_id=request_id,
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 402:
        # THREE conditions share this status and two are budget ceilings, whose
        # fix is the opposite of a credit shortfall's: raise the budget, not top
        # up. The gateway's own wording is the only discriminator it gives us,
        # and it is stable — `GatewayError::{BudgetExceeded, ScopedBudgetExceeded}`
        # both start their Display with "budget".
        limit_source = headers.get("x-nr-limit-source")
        if limit_source in ("plan_allowance_exhausted", "plan_required"):
            raise nRouterCreditError(
                message,
                request_id=request_id,
                code=limit_source,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        if message.lstrip().lower().startswith("budget"):
            raise nRouterBudgetExceededError(
                message,
                request_id=request_id,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise nRouterCreditError(
            message,
            request_id=request_id,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 404:
        # Scoped to MODELS. A 404 is also a missing video job, an unknown MCP
        # server or an unknown agent run; calling those `model_not_found` is a
        # wrong answer with a confident stable code on it. Anything we cannot
        # identify keeps the base class rather than a fabricated one.
        if "model" in message.lower():
            raise nRouterNotFoundError(
                message,
                request_id=request_id,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise nRouterError(
            message,
            request_id=request_id,
            status_code=404,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    retry_after = headers.get("retry-after")

    if status == 429:
        raise nRouterRateLimitError(
            message,
            request_id=request_id,
            # GATE 7: read the source the gateway measured. `None` when it could
            # not attribute the refusal — never a guessed "rpm".
            limit_source=headers.get("x-nr-limit-source"),
            retry_after=parse_retry_after(retry_after),
            # `tpm_limit_exceeded` and `rate_limit_exceeded` share this status;
            # keep whichever the gateway named rather than the class default.
            code=gateway_code,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 504:
        # 504 gateway deadline expired: never classify as retryable nRouterServiceError
        # because a timed-out POST may already have been executed and billed upstream.
        raise nRouterError(
            message,
            request_id=request_id,
            status_code=504,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 502:
        # 502 is an ordinary transient upstream failure; legacy codeless "too large"
        # responses stay on the base class (non-retryable).
        if "too large" in message.lower():
            raise nRouterError(
                message,
                request_id=request_id,
                status_code=status,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            ) from err
        raise nRouterServiceError(
            message,
            request_id=request_id,
            retry_after=parse_retry_after(retry_after),
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err

    if status == 500 or status == 503:
        raise nRouterServiceError(
            message,
            request_id=request_id,
            retry_after=parse_retry_after(retry_after),
            status_code=status,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        ) from err


# ---------------------------------------------------------------------------
# nRouter-specific resource namespaces
# ---------------------------------------------------------------------------


_PERCENT_HEX_RE = re.compile(r"%([0-9A-Fa-f]{2})")


def _has_forbidden_model_chars(value: str, *, reject_slash: bool) -> bool:
    for ch in value:
        code = ord(ch)
        if code <= 0x1F or code == 0x7F or ch in ("\\", "?", "#"):
            return True
        if reject_slash and ch == "/":
            return True
    return False


def _decode_percent_once(value: str) -> str:
    return _PERCENT_HEX_RE.sub(lambda m: chr(int(m.group(1), 16)), value)


def _encode_model_id(model_id: str) -> str:
    if not isinstance(model_id, str) or not model_id.strip():
        raise nRouterConfigurationError("model_id must be a non-empty string")
    if _has_forbidden_model_chars(model_id, reject_slash=False):
        raise nRouterConfigurationError(
            "model_id contains forbidden characters (\\, ?, #, or ASCII control characters)"
        )
    encoded: list[str] = []
    for segment in model_id.split("/"):
        if not segment.strip() or segment in (".", ".."):
            raise nRouterConfigurationError("model_id contains invalid or dot-path segments")
        decoded = _decode_percent_once(segment)
        if (
            not decoded.strip()
            or decoded in (".", "..")
            or _has_forbidden_model_chars(decoded, reject_slash=True)
        ):
            raise nRouterConfigurationError(
                "model_id contains percent-encoded traversal or separator characters"
            )
        encoded.append(quote(segment, safe=""))
    return "/".join(encoded)


class _ValidatedModels(_OpenAIModels):
    """OpenAI Models resource with canonical model_id traversal validation."""

    def retrieve(self, model: str, *args: Any, **kwargs: Any):  # type: ignore[override]
        _encode_model_id(model)
        return super().retrieve(model, *args, **kwargs)


class _ValidatedAsyncModels(_OpenAIAsyncModels):
    """Async OpenAI Models resource with canonical model_id traversal validation."""

    async def retrieve(self, model: str, *args: Any, **kwargs: Any):  # type: ignore[override]
        _encode_model_id(model)
        return await super().retrieve(model, *args, **kwargs)


class _nRouterModels:
    """List and retrieve the models this key can reach."""

    def __init__(self, client) -> None:
        self._c = client

    def list(self) -> dict:
        """List all models available through nRouter."""
        return cast(dict, self._c._nrouter_get("/v1/models"))

    def retrieve(self, model_id: str) -> dict:
        """Fetch one model's descriptor from /v1/models/{model_id}."""
        encoded = _encode_model_id(model_id)
        return cast(dict, self._c._nrouter_get(f"/v1/models/{encoded}"))

    def get(self, model_id: str) -> dict:
        """Alias for :meth:`retrieve`."""
        return self.retrieve(model_id)

    def capabilities(self) -> Any:
        """Fetch the gateway's self-described capabilities from /capabilities."""
        return self._c._nrouter_get("/capabilities")

    def providers(self) -> Any:
        """List the distinct upstream providers available through this gateway."""
        res = self.capabilities()
        if asyncio.iscoroutine(res):
            async def _providers():
                caps = await res
                return caps.get("providers", []) if isinstance(caps, dict) else []
            return _providers()
        return res.get("providers", []) if isinstance(res, dict) else []


class _AsyncnRouterModels:
    """Async model discovery against /v1/models and /v1/models/{model_id}."""

    def __init__(self, client) -> None:
        self._c = client

    async def list(self) -> dict:
        """List all models available through nRouter."""
        return cast(dict, await self._c._nrouter_get("/v1/models"))

    async def retrieve(self, model_id: str) -> dict:
        """Fetch one model's descriptor from /v1/models/{model_id}."""
        encoded = _encode_model_id(model_id)
        return cast(dict, await self._c._nrouter_get(f"/v1/models/{encoded}"))

    async def get(self, model_id: str) -> dict:
        """Alias for :meth:`retrieve`."""
        return await self.retrieve(model_id)

    async def capabilities(self) -> dict:
        """Fetch the gateway's self-described capabilities from /capabilities."""
        return cast(dict, await self._c._nrouter_get("/capabilities"))

    async def providers(self) -> builtins.list[str]:
        """List the distinct upstream providers available through this gateway."""
        caps = await self.capabilities()
        raw = caps.get("providers", []) if isinstance(caps, dict) else []
        return [str(p) for p in raw] if isinstance(raw, list) else []


def _messages_payload(
    *,
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int | None = None,
    prompt_template_id: str | None,
    prompt_version_id: str | None = None,
    prompt_variables: dict[str, str] | None,
    web_search: bool | None = None,
    host: HostName | None = None,
    kwargs: dict[str, Any],
) -> dict[str, Any]:
    """Build one `/v1/messages` body, vetting the caller's escape hatch.

    THE MESSAGES WIRE IS THE ONLY ROUTE TO A MANAGED PROMPT FOR CLAUDE. The
    gateway resolves a provider endpoint per WIRE and answers 404
    `model_unavailable_on_route` for an Anthropic-family model on
    `/v1/chat/completions` (see `DEFAULT_MODEL` above and `tests/test_defaults.py`),
    and `_nRouterChat.chat()` posts only to chat-completions. So the named
    prompt options that path already had were unreachable for exactly the
    provider family this endpoint exists to serve; a Claude caller had to type
    the wire field names into `**kwargs` themselves.

    That also meant `**kwargs` was an UNVETTED body hatch on the one path they
    could use. `vet_extra` refuses two shapes here, both broken rather than
    merely unmodelled — a tenancy key (gateway §4f gate 5: tenancy comes from
    the authenticated virtual key alone, and a body-supplied identifier
    attributes no spend while reaching the provider as an unrecognized
    argument) and `__proto__`. Refused, never stripped: stripping leaves the
    caller believing they attributed spend somewhere, and that belief is wrong
    forever and silently. Everything else still passes straight through, which
    is what keeps an option this SDK does not model yet from being a blocker.

    Ordering mirrors the JS SDK's `buildFeatureBody`
    (`{...body, ...buildExtraBody(opts)}`, `sdks/js/src/client.ts` ->
    `sdks/js/src/options.ts`): the named option wins over a raw kwarg of the
    same wire name, so the two SDKs resolve that collision identically.

    `build_extra_body` is the ONE mapper to the spec's `extra_body_fields`
    (Rule #14) and OMITS what the caller did not set — omission and emptiness
    mean different things on this wire.
    """
    vet_extra(kwargs)

    # Normalize messages and extract system/developer prompt into top-level system field
    cleaned_messages: list[dict[str, Any]] = []
    system_chunks: list[str] = []
    existing_system = kwargs.pop("system", None)
    if isinstance(existing_system, str) and existing_system:
        system_chunks.append(existing_system)
    elif isinstance(existing_system, list):
        for part in existing_system:
            if isinstance(part, str) and part:
                system_chunks.append(part)
            elif isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                system_chunks.append(part["text"])

    for msg in messages:
        if isinstance(msg, dict):
            role = msg.get("role", "")
            if role in ("system", "developer"):
                content = msg.get("content", "")
                if isinstance(content, str) and content:
                    system_chunks.append(content)
                elif isinstance(content, list):
                    for part in content:
                        if isinstance(part, str) and part:
                            system_chunks.append(part)
                        elif isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                            system_chunks.append(part["text"])
                continue
        cleaned_messages.append(msg)

    # Normalize max_completion_tokens if present in kwargs
    max_comp_tokens = kwargs.pop("max_completion_tokens", None)
    if max_tokens is not None and max_tokens > 0:
        effective_max_tokens = max_tokens
    elif isinstance(max_comp_tokens, int) and max_comp_tokens > 0:
        effective_max_tokens = max_comp_tokens
    else:
        effective_max_tokens = 4096

    # Normalize stop vs stop_sequences
    stop_raw = kwargs.pop("stop", None)
    if stop_raw is not None and "stop_sequences" not in kwargs:
        if isinstance(stop_raw, str) and stop_raw:
            kwargs["stop_sequences"] = [stop_raw]
        elif isinstance(stop_raw, list):
            valid_stops = [s for s in stop_raw if isinstance(s, str) and s]
            if valid_stops:
                kwargs["stop_sequences"] = valid_stops
    elif isinstance(kwargs.get("stop_sequences"), list):
        kwargs["stop_sequences"] = [s for s in kwargs["stop_sequences"] if isinstance(s, str) and s]

    payload: dict[str, Any] = {
        "model": model,
        "messages": cleaned_messages,
        "max_tokens": effective_max_tokens,
        "stream": False,
        **kwargs,
    }
    if system_chunks:
        payload["system"] = "\n\n".join(system_chunks)

    payload.update(
        build_extra_body(
            prompt_template_id=prompt_template_id,
            prompt_version_id=prompt_version_id,
            prompt_variables=prompt_variables,
            web_search=web_search,
            host=host,
        )
    )
    return payload


class _Messages:
    """Anthropic-compatible Messages API.

    The buffered call is the reference provider slice. Streaming is refused
    explicitly until the SDK owns and tests an SSE parser; returning a JSON
    response while silently ignoring ``stream=True`` would be worse than a
    loud, actionable refusal.
    """

    def __init__(self, client) -> None:
        self._c = client

    def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int | None = None,
        stream: bool = False,
        prompt_template_id: str | None = None,
        prompt_version_id: str | None = None,
        prompt_variables: dict[str, str] | None = None,
        web_search: bool | None = None,
        host: HostName | None = None,
        **kwargs,
    ) -> dict:
        """Send a buffered Messages request, optionally with a managed prompt.

        Args:
            model: Model id served on `/v1/messages`.
            messages: Anthropic-shaped turns.
            max_tokens: Required by this wire (defaults to 4096).
            stream: Refused; see the class docstring.
            prompt_template_id: Override the org/team/key prompt assignment.
            prompt_version_id: Pin a specific prompt version UUID (requires prompt_template_id).
            prompt_variables: Jinja2 variables. Meaningful WITHOUT a template
                id too — the gateway then renders the assigned template with
                them.
            web_search: Enable or disable built-in web search grounding (``nrouter_web_search``).
            host: Optional host pin (``nrouter_host``), a lowercase host key
                such as ``"azure"``. The call is charged that host's list
                price; a pinned host that is down fails the call.
            **kwargs: Any other body field, vetted by `vet_extra`.
        """
        if stream:
            raise NotImplementedError(
                "messages.create(stream=True) is not available until the SDK SSE stream contract is tested"
            )
        payload = _messages_payload(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            prompt_template_id=prompt_template_id,
            prompt_version_id=prompt_version_id,
            prompt_variables=prompt_variables,
            web_search=web_search,
            host=host,
            kwargs=kwargs,
        )
        return cast(dict, self._c._nrouter_post("/v1/messages", json=payload))

    def count_tokens(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs,
    ) -> dict:
        """Count input tokens without generating a response."""
        return cast(
            dict,
            self._c._nrouter_post(
                "/v1/messages/count_tokens",
                json={"model": model, "messages": messages, **kwargs},
            ),
        )


class _AsyncMessages:
    """Async Anthropic-compatible Messages API."""

    def __init__(self, client) -> None:
        self._c = client

    async def create(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int | None = None,
        stream: bool = False,
        prompt_template_id: str | None = None,
        prompt_version_id: str | None = None,
        prompt_variables: dict[str, str] | None = None,
        web_search: bool | None = None,
        host: HostName | None = None,
        **kwargs,
    ) -> dict:
        """See :meth:`_Messages.create`. Same surface, same vetting."""
        if stream:
            raise NotImplementedError(
                "messages.create(stream=True) is not available until the SDK SSE stream contract is tested"
            )
        payload = _messages_payload(
            model=model,
            messages=messages,
            max_tokens=max_tokens,
            prompt_template_id=prompt_template_id,
            prompt_version_id=prompt_version_id,
            prompt_variables=prompt_variables,
            web_search=web_search,
            host=host,
            kwargs=kwargs,
        )
        return cast(dict, await self._c._nrouter_post("/v1/messages", json=payload))

    async def count_tokens(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        **kwargs,
    ) -> dict:
        """Count input tokens without generating a response."""
        return cast(
            dict,
            await self._c._nrouter_post(
                "/v1/messages/count_tokens",
                json={"model": model, "messages": messages, **kwargs},
            ),
        )


class _Decisions:
    """Closed-set System 1 decisions API (``POST /v1/decisions``)."""

    def __init__(self, client) -> None:
        self._c = client

    def create(
        self,
        *,
        model: str,
        questions: Mapping[str, DecisionQuestion],
        input: DecisionInput | None = None,
        state: DecisionInput | None = None,
        user: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        host: HostName | None = None,
        guardrails: Sequence[str] | None = None,
        **kwargs,
    ) -> DecisionResponse:
        """Evaluate closed-set ``noul``, ``choice``, and ``rubric`` questions."""
        payload = build_decision_payload(
            model=model,
            input=input,
            state=state,
            questions=questions,
            user=user,
            metadata=metadata,
            host=host,
            guardrails=guardrails,
            kwargs=kwargs,
        )
        return cast(DecisionResponse, self._c._nrouter_post("/v1/decisions", json=payload))


class _AsyncDecisions:
    """Async closed-set System 1 decisions API (``POST /v1/decisions``)."""

    def __init__(self, client) -> None:
        self._c = client

    async def create(
        self,
        *,
        model: str,
        questions: Mapping[str, DecisionQuestion],
        input: DecisionInput | None = None,
        state: DecisionInput | None = None,
        user: str | None = None,
        metadata: Mapping[str, Any] | None = None,
        host: HostName | None = None,
        guardrails: Sequence[str] | None = None,
        **kwargs,
    ) -> DecisionResponse:
        """See :meth:`_Decisions.create`. Same surface, same pre-egress validation."""
        payload = build_decision_payload(
            model=model,
            input=input,
            state=state,
            questions=questions,
            user=user,
            metadata=metadata,
            host=host,
            guardrails=guardrails,
            kwargs=kwargs,
        )
        return cast(
            DecisionResponse,
            await self._c._nrouter_post("/v1/decisions", json=payload),
        )


class _Videos:
    """Create, inspect, and download video generation jobs."""

    def __init__(self, client) -> None:
        self._c = client

    def create(self, *, model: str, prompt: str, **kwargs) -> dict:
        return cast(
            dict,
            self._c._nrouter_post(
                "/v1/videos",
                json={"model": model, "prompt": prompt, **kwargs},
            ),
        )

    def retrieve(self, video_id: str) -> dict:
        return cast(dict, self._c._nrouter_get(f"/v1/videos/{quote(video_id, safe='')}"))

    def download_content(self, video_id: str) -> bytes:
        return cast(
            bytes,
            self._c._nrouter_get_bytes(f"/v1/videos/{quote(video_id, safe='')}/content"),
        )

    def wait_for(
        self,
        video_id: str,
        poll_interval: float = 0.5,
        timeout: float = 60.0,
    ) -> dict:
        video_id = (video_id or "").strip()
        if not video_id:
            raise nRouterRequestError("video_id must not be empty")
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            resp = self.retrieve(video_id)
            status = getattr(resp, "status", None)
            if status is None and isinstance(resp, dict):
                status = resp.get("status")
            status_str = str(status or "").lower()
            if status_str in ("completed", "succeeded"):
                return resp
            if status_str in ("failed", "cancelled"):
                raise nRouterServiceError(
                    f"Video job {video_id} ended with status: {status_str}",
                    status_code=500,
                    code="video_failed",
                )
            time.sleep(poll_interval)
        raise nRouterError(f"Timeout waiting for video job {video_id}")


class _AsyncVideos:
    """Async video generation collection."""

    def __init__(self, client) -> None:
        self._c = client

    async def create(self, *, model: str, prompt: str, **kwargs) -> dict:
        return cast(
            dict,
            await self._c._nrouter_post(
                "/v1/videos",
                json={"model": model, "prompt": prompt, **kwargs},
            ),
        )

    async def retrieve(self, video_id: str) -> dict:
        return cast(
            dict,
            await self._c._nrouter_get(f"/v1/videos/{quote(video_id, safe='')}"),
        )

    async def download_content(self, video_id: str) -> bytes:
        return cast(
            bytes,
            await self._c._nrouter_get_bytes(f"/v1/videos/{quote(video_id, safe='')}/content"),
        )

    async def wait_for(
        self,
        video_id: str,
        poll_interval: float = 0.5,
        timeout: float = 60.0,
    ) -> dict:
        video_id = (video_id or "").strip()
        if not video_id:
            raise nRouterRequestError("video_id must not be empty")
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            resp = await self.retrieve(video_id)
            status = getattr(resp, "status", None)
            if status is None and isinstance(resp, dict):
                status = resp.get("status")
            status_str = str(status or "").lower()
            if status_str in ("completed", "succeeded"):
                return resp
            if status_str in ("failed", "cancelled"):
                raise nRouterServiceError(
                    f"Video job {video_id} ended with status: {status_str}",
                    status_code=500,
                    code="video_failed",
                )
            await asyncio.sleep(poll_interval)
        raise nRouterError(f"Timeout waiting for video job {video_id}")


# ---------------------------------------------------------------------------
# Chat wrapper with nRouter features
# ---------------------------------------------------------------------------


class _nRouterChat:
    """Extended chat with prompt template support + response metadata."""

    def __init__(self, client) -> None:
        self._c = client

    def chat(
        self,
        messages: list[dict[str, Any]],
        model: str = DEFAULT_MODEL,
        *,
        prompt_template_id: str | None = None,
        prompt_version_id: str | None = None,
        prompt_variables: dict[str, str] | None = None,
        web_search: bool | None = None,
        fallbacks: list[str] | None = None,
        guardrails: list[str] | None = None,
        cache: bool | None = None,
        optimize: Literal["quality", "balanced", "cost"] | None = None,
        cost_band: Literal["low", "mid", "high"] | None = None,
        host: HostName | None = None,
        advanced_sampling: bool = False,
        temperature: float | None = None,
        top_p: float | None = None,
        model_provider: str | None = None,
        stream: bool = False,
        **kwargs,
    ):
        """Send a chat completion with optional prompt template.

        Args:
            messages: Standard OpenAI messages list.
            model: Model name.
            prompt_template_id: Override org default prompt template.
            prompt_variables: Jinja2 variables for the template.
            fallbacks: Up to 4 model names tried in order when the primary
                cannot be served. REPLACES the org fallback policy for this
                call; ``model`` stays the primary.
            guardrails: Up to 8 guardrail ids or names owned by this org.
                ADD-ONLY — they run in addition to the guardrails already
                assigned, and a request can never remove or relax one.
            cache: Set false to force provider egress.
            optimize: ``"balanced"`` (org default across all price bands, no
                ceiling), ``"quality"`` (zero cost weight across all price
                bands), or ``"cost"`` (within ``cost_band`` ceiling), for
                ``nrouter/auto`` only. Overrides the organization's saved
                strategy for this call; any other model is refused with 400
                ``invalid_request``.
            cost_band: ``"low"``, ``"mid"``, or ``"high"``, for cost-mode
                ``nrouter/auto`` only (default ``"mid"``). Refused with 400
                ``invalid_request`` on Direct models or under ``"quality"`` or
                ``"balanced"``.
            advanced_sampling: When true, send validated temperature/top_p.
            stream: Stream the response.
            **kwargs: All OpenAI chat.completions.create() params.

        Returns:
            ChatCompletion. After the call, ``client.last_response`` has
            cost, cost status, model, token counts, and request ID.
        """
        extra_body: dict[str, Any] = kwargs.pop("extra_body", {}) or {}
        vet_extra(extra_body)

        extra_body.update(
            build_extra_body(
                prompt_template_id=prompt_template_id,
                prompt_version_id=prompt_version_id,
                prompt_variables=prompt_variables,
                web_search=web_search,
                fallbacks=fallbacks,
                guardrails=guardrails,
                cache=cache,
                optimize=optimize,
                cost_band=cost_band,
                host=host,
            )
        )
        if host is not None:
            extra_headers = dict(kwargs.pop("extra_headers", None) or {})
            extra_headers.setdefault("x-nr-host", format_host(host))
            kwargs["extra_headers"] = extra_headers
        kwargs.update(
            build_sampling_params(
                advanced=advanced_sampling,
                model=model,
                provider=model_provider,
                temperature=temperature,
                top_p=top_p,
            )
        )

        return self._c.chat.completions.create(
            model=model,
            messages=messages,
            stream=stream,
            extra_body=extra_body if extra_body else None,
            **kwargs,
        )


# ---------------------------------------------------------------------------
# Sync client
# ---------------------------------------------------------------------------


class nRouter(_OpenAI):
    """OpenAI-compatible client pre-configured for nRouter.

    Every API call automatically captures response metadata in
    ``client.last_response`` — cost status, request ID, served model, token
    counts, and the source of a rate-limit response.

    Supported:
        ``chat.completions``, ``completions``, ``embeddings``,
        ``images``, ``audio``, ``responses``, ``models``, ``videos``,
        buffered ``messages.create`` and ``messages.count_tokens``

    nRouter extras:
        ``nrouter.chat()``, ``nrouter_models``, ``messages``, ``videos``,
        ``last_response``

    Args:
        api_key: nRouter API key (or ``NROUTER_API_KEY`` env var).
        base_url: Override default ``https://api.nrouter.ai/v1``.
    """

    # Block only resources the Rust gateway does not mount.
    files = UNSUPPORTED["files"]  # type: ignore[assignment]
    fine_tuning = UNSUPPORTED["fine_tuning"]  # type: ignore[assignment]
    batches = UNSUPPORTED["batches"]  # type: ignore[assignment]
    beta = UNSUPPORTED["beta"]  # type: ignore[assignment]
    vector_stores = UNSUPPORTED["vector_stores"]  # type: ignore[assignment]
    uploads = UNSUPPORTED["uploads"]  # type: ignore[assignment]
    containers = UNSUPPORTED["containers"]  # type: ignore[assignment]
    conversations = UNSUPPORTED["conversations"]  # type: ignore[assignment]
    evals = UNSUPPORTED["evals"]  # type: ignore[assignment]
    webhooks = UNSUPPORTED["webhooks"]  # type: ignore[assignment]

    nrouter_models: _nRouterModels
    decisions: _Decisions  # type: ignore[assignment]
    messages: _Messages
    videos: _Videos  # type: ignore[assignment]
    nrouter: _nRouterChat
    mcp: _MCP
    last_response: nRouterResponseMeta | None

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        trace_id: str | None = None,
        session_id: str | None = None,
        tags: Mapping[str, str] | Sequence[str] | str | None = None,
        compress: bool | str | None = None,
        host: HostName | None = None,
        trace: TraceLevel | bool | str | None = None,
        trace_stages: TraceLevel | bool | str | None = None,
        **kwargs,
    ) -> None:
        """Initialize the nRouter client.

        Args:
            api_key: nRouter API key starting with 'sk-nrouter-'. Defaults to
                the NROUTER_API_KEY environment variable.
            base_url: Optional gateway base URL. Defaults to the NROUTER_BASE_URL
                environment variable or 'https://api.nrouter.ai/v1'.
            trace_id: Optional client-side trace ID for sub-agent propagation only
                (the gateway never adopts inbound x-nr-trace-id and emits its own).
            session_id: Optional multi-turn session ID (any string up to 256 bytes;
                powers Sessions tab, never refused, forwarded, echoed, or used as identity).
            tags: Optional request tags mapping or string.
            compress: Optional compression instruction.
            host: Optional lowercase host pin forwarded via x-nr-host.
            trace: Optional per-request trace detail cap forwarded via x-nr-trace
                ('off', 'stages', or 'verbose').
            trace_stages: Optional per-request stage-level trace emission cap
                forwarded via x-nr-trace-stages ('off', 'stages', or 'verbose').
            **kwargs: Extra arguments passed directly to OpenAI client constructor
                (e.g. timeout, max_retries, http_client). `max_retries` defaults
                to `DEFAULT_MAX_RETRIES` (0 — see the note there: a retry of a
                billed POST is a second bill) and `timeout` to `DEFAULT_TIMEOUT`
                (600 s, 10 s connect); passing either overrides the default.
        """
        resolved_key = _resolve_api_key(api_key)
        resolved_base = _resolve_base_url(base_url)
        _apply_transport_defaults(kwargs)
        default_headers = _prepare_default_headers(
            kwargs.pop("default_headers", None),
            trace_id=trace_id,
            session_id=session_id,
            tags=tags,
            compress=compress,
            host=host,
            trace=trace,
            trace_stages=trace_stages,
        )

        super().__init__(
            api_key=resolved_key,
            base_url=resolved_base,
            default_headers=default_headers,
            **kwargs,
        )

        self._nrouter_base = resolved_base.rstrip("/").removesuffix("/v1")
        self._nrouter_extra_headers: dict[str, str] = {
            "Content-Type": "application/json",
            **default_headers,
        }
        self.trace_id = trace_id
        self.session_id = session_id

        # Attach nRouter namespaces
        self.nrouter_models = _nRouterModels(self)
        self.decisions = _Decisions(self)  # type: ignore[assignment]
        self.messages = _Messages(self)
        self.videos = _Videos(self)  # type: ignore[assignment]
        self.nrouter = _nRouterChat(self)
        self.mcp = _MCP(self)

        # Response metadata — updated after every API call
        self.last_response = None

        # Hook into httpx to capture response headers automatically
        self._client.event_hooks["response"].append(self._capture_nrouter_headers)

    @property
    def _nrouter_headers(self) -> dict[str, str]:
        """Build per-call headers dynamically so `client.api_key` rotation applies to native helpers."""
        headers: dict[str, str] = {}
        if not any(k.lower() == "authorization" for k in self._nrouter_extra_headers):
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self._nrouter_extra_headers)
        return headers

    @cached_property
    def models(self) -> _ValidatedModels:
        return _ValidatedModels(self)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def __repr__(self) -> str:
        key = getattr(self, "api_key", "") or ""
        tail = key[-4:] if len(key) >= 4 else "..."
        return f"{self.__class__.__name__}(apiKey='sk-nrouter-...{tail}', baseURL='{self.base_url}')"

    def __str__(self) -> str:
        return self.__repr__()

    def _capture_nrouter_headers(self, response: httpx.Response) -> None:
        """Capture canonical x-nr-* headers from every response."""
        headers = dict(response.headers)
        if any(k.startswith("x-nr-") for k in headers):
            self.last_response = nRouterResponseMeta.from_headers(headers)

    # -- error typing ------------------------------------------------------

    def _make_status_error(self, err_msg: str, *, body: object, response: httpx.Response):
        """Return the nRouter error for a failed response, else OpenAI's.

        THIS IS THE WIRING. Until 2.1.0 `_maybe_raise_nrouter_error` existed,
        was documented, was exported through the error classes — and was called
        from nowhere at all. Every typed error the README promised was
        unreachable; customers got a raw `openai.APIStatusError` and had to
        string-match it.

        `_make_status_error` is the correct seam rather than an httpx event
        hook, and it stays the correct one now that retries default to 0
        (`DEFAULT_MAX_RETRIES`). It is the ONE place the vendor client turns a
        non-2xx into an exception, so overriding it once covers every inherited
        resource. A response hook would instead raise from INSIDE the transport,
        where the vendor wraps whatever escapes into a connection error — making
        a permanent 402 look like a transient network failure to any caller
        branching on the type.

        The retry argument that used to be the whole of this note still holds
        wherever a caller re-arms retries — `nRouter(max_retries=3)`, or
        `with_options(max_retries=2)` on a GET. There, the vendor exhausts its
        retries BEFORE constructing the error, so a 429 that succeeds on a later
        attempt never reaches this method, while a hook would raise on the first
        attempt and defeat the retry the caller explicitly asked for. Under the
        default of 0 there is no retry to defeat; that changes how much work the
        argument is doing, not whether it is true.
        """
        try:
            _maybe_raise_nrouter_error(
                super()._make_status_error(err_msg, body=body, response=response)
            )
        except nRouterError as typed:
            return typed
        return super()._make_status_error(err_msg, body=body, response=response)

    def _process_response(self, *args: Any, **kwargs: Any) -> Any:
        """Type an in-band error frame on every stream this client returns.

        The vendor resources pass their own stream class explicitly, so a
        client-level default stream class is never consulted for
        ``chat.completions.create(stream=True)`` or
        ``responses.create(stream=True)``. Every one of those streams is built
        here, so wrapping its iterator once covers each inherited stream route.
        The ``.with_raw_response`` and ``.with_streaming_response`` wrappers
        build their stream later, in ``.parse()``; ``_type_streams`` covers
        that path too.
        """
        return _type_streams(super()._process_response(*args, **kwargs))

    # -- internal helpers --------------------------------------------------

    def _raise_for_status(self, r: httpx.Response) -> None:
        """Type a failure from the nRouter-native helpers.

        These calls bypass the OpenAI SDK's transport, so nothing else converts
        their failures. Before 2.1.0 they raised a bare
        `httpx.HTTPStatusError`, which is neither an OpenAI error nor an
        nRouter one — a third exception type from the same client object.
        """
        if r.is_success:
            return
        raise self._make_status_error_from_response(r)

    def _nrouter_get(self, path: str) -> dict:
        r = self._client.get(f"{self._nrouter_base}{path}", headers=self._nrouter_headers)
        self._raise_for_status(r)
        return cast(dict, r.json())

    def _nrouter_post(self, path: str, json: dict | None = None) -> dict:
        r = self._client.post(
            f"{self._nrouter_base}{path}",
            headers=self._nrouter_headers,
            json=json,
        )
        self._raise_for_status(r)
        return cast(dict, r.json())

    def _nrouter_get_bytes(self, path: str) -> bytes:
        r = self._client.get(f"{self._nrouter_base}{path}", headers=self._nrouter_headers)
        self._raise_for_status(r)
        return r.content

    def wait_for_video(
        self,
        video_id: str,
        poll_interval: float = 0.5,
        timeout: float = 60.0,
    ) -> dict:
        """Poll a video generation job until completed or failed."""
        return self.videos.wait_for(video_id, poll_interval=poll_interval, timeout=timeout)

    def capabilities(self) -> dict:
        """Fetch gateway capabilities and served endpoints."""
        # The delegate is deliberately -> Any: it serves both the sync and async
        # clients and returns a coroutine for the latter. This wrapper is the
        # sync half, so the concrete type is known here and nowhere above.
        return cast(dict, self.nrouter_models.capabilities())

    def providers(self) -> list[str]:
        """List the distinct upstream providers available through this gateway."""
        return cast("list[str]", self.nrouter_models.providers())


# ---------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------


class AsyncnRouter(_AsyncOpenAI):
    """Async version of :class:`nRouter`. Same API surface."""

    # Block only resources the Rust gateway does not mount.
    files = UNSUPPORTED["files"]  # type: ignore[assignment]
    fine_tuning = UNSUPPORTED["fine_tuning"]  # type: ignore[assignment]
    batches = UNSUPPORTED["batches"]  # type: ignore[assignment]
    beta = UNSUPPORTED["beta"]  # type: ignore[assignment]
    vector_stores = UNSUPPORTED["vector_stores"]  # type: ignore[assignment]
    uploads = UNSUPPORTED["uploads"]  # type: ignore[assignment]
    containers = UNSUPPORTED["containers"]  # type: ignore[assignment]
    conversations = UNSUPPORTED["conversations"]  # type: ignore[assignment]
    evals = UNSUPPORTED["evals"]  # type: ignore[assignment]
    webhooks = UNSUPPORTED["webhooks"]  # type: ignore[assignment]

    nrouter_models: _AsyncnRouterModels
    decisions: _AsyncDecisions  # type: ignore[assignment]
    messages: _AsyncMessages
    videos: _AsyncVideos  # type: ignore[assignment]
    nrouter: _nRouterChat
    mcp: _AsyncMCP
    last_response: nRouterResponseMeta | None

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        *,
        trace_id: str | None = None,
        session_id: str | None = None,
        tags: Mapping[str, str] | Sequence[str] | str | None = None,
        compress: bool | str | None = None,
        host: HostName | None = None,
        trace: TraceLevel | bool | str | None = None,
        trace_stages: TraceLevel | bool | str | None = None,
        **kwargs,
    ) -> None:
        """Initialize the AsyncnRouter client.

        Args:
            api_key: nRouter API key starting with 'sk-nrouter-'. Defaults to
                the NROUTER_API_KEY environment variable.
            base_url: Optional gateway base URL. Defaults to the NROUTER_BASE_URL
                environment variable or 'https://api.nrouter.ai/v1'.
            trace_id: Optional client-side trace ID for sub-agent propagation only
                (the gateway never adopts inbound x-nr-trace-id and emits its own).
            session_id: Optional multi-turn session ID (any string up to 256 bytes;
                powers Sessions tab, never refused, forwarded, echoed, or used as identity).
            tags: Optional request tags mapping or string.
            compress: Optional compression instruction.
            host: Optional lowercase host pin forwarded via x-nr-host.
            trace: Optional per-request trace detail cap forwarded via x-nr-trace
                ('off', 'stages', or 'verbose').
            trace_stages: Optional per-request stage-level trace emission cap
                forwarded via x-nr-trace-stages ('off', 'stages', or 'verbose').
            **kwargs: Extra arguments passed directly to AsyncOpenAI client constructor
                (e.g. timeout, max_retries, http_client). `max_retries` defaults
                to `DEFAULT_MAX_RETRIES` (0 — see the note there: a retry of a
                billed POST is a second bill) and `timeout` to `DEFAULT_TIMEOUT`
                (600 s, 10 s connect); passing either overrides the default.
        """
        resolved_key = _resolve_api_key(api_key)
        resolved_base = _resolve_base_url(base_url)
        _apply_transport_defaults(kwargs)
        default_headers = _prepare_default_headers(
            kwargs.pop("default_headers", None),
            trace_id=trace_id,
            session_id=session_id,
            tags=tags,
            compress=compress,
            host=host,
            trace=trace,
            trace_stages=trace_stages,
        )

        super().__init__(
            api_key=resolved_key,
            base_url=resolved_base,
            default_headers=default_headers,
            **kwargs,
        )

        self._nrouter_base = resolved_base.rstrip("/").removesuffix("/v1")
        self._nrouter_extra_headers: dict[str, str] = {
            "Content-Type": "application/json",
            **default_headers,
        }
        self.trace_id = trace_id
        self.session_id = session_id

        self.nrouter_models = _AsyncnRouterModels(self)
        self.decisions = _AsyncDecisions(self)  # type: ignore[assignment]
        self.messages = _AsyncMessages(self)
        self.videos = _AsyncVideos(self)  # type: ignore[assignment]
        self.nrouter = _nRouterChat(self)
        self.mcp = _AsyncMCP(self)
        self.last_response = None

        # Hook into httpx to capture response headers automatically
        self._client.event_hooks["response"].append(self._capture_nrouter_headers)

    @property
    def _nrouter_headers(self) -> dict[str, str]:
        """Build per-call headers dynamically so `client.api_key` rotation applies to native helpers."""
        headers: dict[str, str] = {}
        if not any(k.lower() == "authorization" for k in self._nrouter_extra_headers):
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self._nrouter_extra_headers)
        return headers

    @cached_property
    def models(self) -> _ValidatedAsyncModels:
        return _ValidatedAsyncModels(self)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    def __repr__(self) -> str:
        key = getattr(self, "api_key", "") or ""
        tail = key[-4:] if len(key) >= 4 else "..."
        return f"{self.__class__.__name__}(apiKey='sk-nrouter-...{tail}', baseURL='{self.base_url}')"

    def __str__(self) -> str:
        return self.__repr__()

    async def _capture_nrouter_headers(self, response: httpx.Response) -> None:
        """Capture canonical x-nr-* headers from every response."""
        headers = dict(response.headers)
        if any(k.startswith("x-nr-") for k in headers):
            self.last_response = nRouterResponseMeta.from_headers(headers)

    # -- error typing ------------------------------------------------------

    def _make_status_error(self, err_msg: str, *, body: object, response: httpx.Response):
        """Return the nRouter error for a failed response, else OpenAI's.

        THIS IS THE WIRING. Until 2.1.0 `_maybe_raise_nrouter_error` existed,
        was documented, was exported through the error classes — and was called
        from nowhere at all. Every typed error the README promised was
        unreachable; customers got a raw `openai.APIStatusError` and had to
        string-match it.

        `_make_status_error` is the correct seam rather than an httpx event
        hook, and it stays the correct one now that retries default to 0
        (`DEFAULT_MAX_RETRIES`). It is the ONE place the vendor client turns a
        non-2xx into an exception, so overriding it once covers every inherited
        resource. A response hook would instead raise from INSIDE the transport,
        where the vendor wraps whatever escapes into a connection error — making
        a permanent 402 look like a transient network failure to any caller
        branching on the type.

        The retry argument that used to be the whole of this note still holds
        wherever a caller re-arms retries — `nRouter(max_retries=3)`, or
        `with_options(max_retries=2)` on a GET. There, the vendor exhausts its
        retries BEFORE constructing the error, so a 429 that succeeds on a later
        attempt never reaches this method, while a hook would raise on the first
        attempt and defeat the retry the caller explicitly asked for. Under the
        default of 0 there is no retry to defeat; that changes how much work the
        argument is doing, not whether it is true.
        """
        try:
            _maybe_raise_nrouter_error(
                super()._make_status_error(err_msg, body=body, response=response)
            )
        except nRouterError as typed:
            return typed
        return super()._make_status_error(err_msg, body=body, response=response)

    async def _process_response(self, *args: Any, **kwargs: Any) -> Any:
        """See `nRouter._process_response`."""
        return _type_streams(await super()._process_response(*args, **kwargs))

    def _raise_for_status(self, r: httpx.Response) -> None:
        """See `nRouter._raise_for_status`."""
        if r.is_success:
            return
        raise self._make_status_error_from_response(r)

    async def _nrouter_get(self, path: str) -> dict:
        r = await self._client.get(f"{self._nrouter_base}{path}", headers=self._nrouter_headers)
        self._raise_for_status(r)
        return cast(dict, r.json())

    async def _nrouter_post(self, path: str, json: dict | None = None) -> dict:
        r = await self._client.post(
            f"{self._nrouter_base}{path}",
            headers=self._nrouter_headers,
            json=json,
        )
        self._raise_for_status(r)
        return cast(dict, r.json())

    async def _nrouter_get_bytes(self, path: str) -> bytes:
        r = await self._client.get(f"{self._nrouter_base}{path}", headers=self._nrouter_headers)
        self._raise_for_status(r)
        return r.content

    async def wait_for_video(
        self,
        video_id: str,
        poll_interval: float = 0.5,
        timeout: float = 60.0,
    ) -> dict:
        """Poll a video generation job until completed or failed."""
        return await self.videos.wait_for(video_id, poll_interval=poll_interval, timeout=timeout)

    async def capabilities(self) -> dict:
        """Fetch gateway capabilities and served endpoints."""
        # See the sync twin: the delegate is -> Any because it serves both
        # clients; awaiting it here is what fixes the type.
        return cast(dict, await self.nrouter_models.capabilities())

    async def providers(self) -> builtins.list[str]:
        """List the distinct upstream providers available through this gateway."""
        return cast("list[str]", await self.nrouter_models.providers())


def _typed_stream_error(err: APIError, response: httpx.Response) -> nRouterError | None:
    """Map an error frame raised while iterating a stream to its typed error.

    A guardrail cut arrives inside a 200 as a terminal ``event: error`` frame;
    the vendor stream raises a bare ``openai.APIError`` carrying the frame's
    ``error`` object as ``body``. The frame goes through ``parse_stream_frame``,
    the one stream-frame mapping, so a buffered refusal and a streamed one land
    on the same class. Connection and timeout errors carry no body and are
    returned unchanged.
    """
    if isinstance(err, APIStatusError) or not isinstance(err.body, Mapping):
        return None
    meta = nRouterResponseMeta.from_headers(response.headers)
    try:
        parse_stream_frame("error", json.dumps({"error": dict(err.body)}), meta)
    except nRouterError as typed:
        return typed
    return None


def _typed_stream(iterator: Iterator[Any], response: httpx.Response) -> Iterator[Any]:
    try:
        yield from iterator
    except APIError as err:
        typed = _typed_stream_error(err, response)
        if typed is None:
            raise
        raise typed from err


def _type_streams(result: Any) -> Any:
    """Type in-band error frames on a stream, now or when it is parsed.

    A stream returned directly has its iterator wrapped here. A raw or
    streaming response wrapper (``.with_raw_response``,
    ``.with_streaming_response``) builds its stream inside ``_parse``, which
    both the sync and the async ``parse()`` call; that hook is wrapped so the
    stream it builds is typed the same way. ``parse()`` caches the wrapped
    result, so a stream is wrapped once.
    """
    if isinstance(result, _Stream):
        result._iterator = _typed_stream(result._iterator, result.response)
    elif isinstance(result, _AsyncStream):
        result._iterator = _typed_async_stream(result._iterator, result.response)
    elif isinstance(result, (_BaseAPIResponse, _LegacyAPIResponse)):
        build = result._parse

        def _parse(*, to: Any = None) -> Any:
            return _type_streams(build(to=to))

        setattr(result, "_parse", _parse)
    return result


async def _typed_async_stream(
    iterator: AsyncIterator[Any], response: httpx.Response
) -> AsyncIterator[Any]:
    try:
        async for item in iterator:
            yield item
    except APIError as err:
        typed = _typed_stream_error(err, response)
        if typed is None:
            raise
        raise typed from err


def parse_sse(raw: str) -> list[dict[str, str]]:
    """Parse a block of SSE text into its events.

    - Handles \\r\\n, \\n, and \\r line endings and event boundaries (\\r\\n\\r\\n, \\n\\n, \\r\\r).
    - Drops comments (: keep-alive) and unhandled fields (id:, retry:).
    - Joins multi-line data: fields with \\n.
    - Strips exactly one leading space after the colon, preserving code indentation.
    - Preserves trailing events if input ends without a trailing blank line.
    """
    clean = re.split(r"\r\n\r\n|\n\n|\r\r", raw)
    events: list[dict[str, str]] = []
    for block in clean:
        lines = re.split(r"\r\n|\n|\r", block)
        event_type: str | None = None
        data_lines: list[str] = []
        for line in lines:
            if not line or line.startswith(":"):
                continue
            if ":" in line:
                field, value = line.split(":", 1)
            else:
                field, value = line, ""
            value = value.removeprefix(" ")
            if field == "data":
                data_lines.append(value)
            elif field == "event":
                event_type = value
        if not data_lines:
            continue
        data = "\n".join(data_lines)
        if event_type:
            events.append({"event": event_type, "data": data})
        else:
            events.append({"data": data})
    return events


def parse_stream_frame(
    event: str | None,
    data: str,
    meta: nRouterResponseMeta | None = None,
) -> dict[str, Any] | None:
    """Parse one SSE frame and raise nRouterGuardrailBlockedError on in-band guardrail errors.

    When streaming, an output guardrail cut arrives inside a 200 response as a
    terminal `event: error` SSE frame whose data is {"error":{"type":"guardrail_blocked",...}}.
    If this frame is encountered, this function raises the corresponding
    nRouterGuardrailBlockedError instead of letting the caller read an empty or truncated
    response as a success.

    Returns the parsed JSON dictionary, or None for empty frames / [DONE].
    """
    trimmed = data.strip()
    if not trimmed or trimmed == "[DONE]":
        return None

    try:
        raw = json.loads(trimmed)
    except Exception:
        if event == "error":
            request_id = meta.request_id if meta else None
            guardrails = meta.guardrails if meta else None
            if guardrails == "blocked" or "guardrail" in trimmed.lower():
                raise nRouterGuardrailBlockedError(
                    trimmed,
                    request_id=request_id,
                    guardrails=guardrails,
                    meta=meta,
                )
            raise nRouterError(trimmed, request_id=request_id, status_code=200, meta=meta)
        return None

    if not isinstance(raw, dict):
        return None

    if event == "error" or "error" in raw:
        err_val = raw.get("error")
        node: dict[str, Any] = err_val if isinstance(err_val, dict) else raw
        explicit_code = node.get("code")
        error_type = node.get("type")
        message = node.get("message") or trimmed
        param = node.get("param")
        request_id = meta.request_id if meta else None
        guardrails = meta.guardrails if meta else None

        code = explicit_code or error_type
        if not code and guardrails == "blocked":
            code = "guardrail_blocked"

        # A named code wins: `guardrail_not_found` and `guardrail_misconfigured`
        # messages mention a guardrail, and neither is a content refusal. The
        # gateway may name the code in `type` alone, so a stable code there
        # counts too. The header and message arms apply only to a frame that
        # names no stable code.
        named = bool(explicit_code) or (
            error_type in _ERROR_CLASS_BY_CODE
            or error_type in _RATE_LIMIT_CODES
            or error_type in _BASE_CLASS_CODES
        )
        if (
            code == "guardrail_blocked"
            or error_type == "guardrail_blocked"
            or (not named and (guardrails == "blocked" or "guardrail" in str(message).lower()))
        ):
            raise nRouterGuardrailBlockedError(
                str(message),
                request_id=request_id,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            )

        if code in _RATE_LIMIT_CODES:
            raise nRouterRateLimitError(
                str(message),
                request_id=request_id,
                code=code,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            )
        if code in _ERROR_CLASS_BY_CODE:
            cls = _ERROR_CLASS_BY_CODE[code]
            raise cls(
                str(message),
                request_id=request_id,
                code=code,
                param=param,
                type=error_type,
                guardrails=guardrails,
                meta=meta,
            )
        raise nRouterError(
            str(message),
            request_id=request_id,
            code=code,
            status_code=200,
            param=param,
            type=error_type,
            guardrails=guardrails,
            meta=meta,
        )

    return raw
