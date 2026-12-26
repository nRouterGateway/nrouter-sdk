"""Response metadata extracted from nRouter response headers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, ClassVar


class GuardrailStatus(str, Enum):
    """Closed-set wire tokens for the ``x-nr-guardrails`` response header."""

    NONE = "none"
    MONITOR = "monitor"
    REDACTED = "redacted"
    PASS = "pass"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    UNAVAILABLE = "unavailable"


GUARDRAIL_STATUS_VALUES: tuple[str, ...] = tuple(status.value for status in GuardrailStatus)


class CompressionStatus(str, Enum):
    """Closed-set wire tokens for the ``x-nr-compression`` response header."""

    APPLIED = "applied"
    NOT_REQUESTED = "not_requested"
    OFF = "off"
    SKIPPED = "skipped"

    @classmethod
    def from_wire(cls, value: str | None) -> CompressionStatus | None:
        """Exact case-sensitive wire parser; returns ``None`` for absent or unknown tokens."""
        if not isinstance(value, str):
            return None
        try:
            return cls(value)
        except ValueError:
            return None


COMPRESSION_STATUS_VALUES: tuple[str, ...] = tuple(status.value for status in CompressionStatus)


@dataclass(frozen=True)
class nRouterResponseMeta:
    """Metadata from the last nRouter API response.

    Extracted from response headers after each API call.

    Attributes:
        request_id: Unique request identifier, present on every response.
        latency_ms: Milliseconds the gateway measured from edge arrival to
            response headers ready. TIME TO HEADERS — on a streamed response
            the headers precede the first token, so this is never a
            total-generation figure.
        trace_id: The gateway's OpenTelemetry trace id, ``None`` when no valid
            trace exists. A caller may SEND ``x-nr-trace-id`` (and
            ``x-nr-session-id``) to correlate its own spans; the gateway
            overwrites the response value with its own, so join on this one
            rather than assuming it echoes what was sent.
        cost: Exact USD request cost, absent when the model is unpriced or
            funded by ``byok``.
        cost_status: Cost result (``exact``, ``unpriced``, ``byok``, or
            ``pending`` on a stream, whose cost arrives in the final usage chunk).
        model: Model that served the request.
        host: Lowercase key of the host that served the request
            (``x-nr-host``, e.g. ``"azure"``). Price is per host: ``cost`` is
            that host's list price for the call. ``None`` on a refusal before
            any provider call and when every attempt failed.
        input_tokens: Input token count.
        output_tokens: Output token count.
        total_tokens: Total token count, including cache tokens.
        cache_read_tokens: Tokens read from the provider cache.
        cache_write_tokens: Tokens written to the provider cache.
        limit_source: Limit source on a 429 response.
        budget_warning: Present when this request crossed a soft budget you
            configured; the request still served. ``<scope> soft_budget
            <spend>/<ceiling>``, e.g. ``org soft_budget 80.00/100.00``.
        guardrails: Posture of the PRE-CALL guardrail chain — ``none`` |
            ``monitor`` | ``redacted`` | ``pass`` | ``partial`` | ``blocked`` |
            ``unavailable``, matched exactly and case-sensitively. ``redacted``
            means an enforcing chain REWROTE part of the prompt before the
            provider saw it and the request then served; ``partial`` means only
            that some content went uninspected, never that anything was
            rewritten. ``None`` means the gateway made NO guardrail
            claim about this response, never "no guardrail applied" — that is
            the explicit ``none``. Posture only by design: policy name, policy
            id, detector family, rule count and (for ``partial``) which channel
            went uninspected are all deliberately withheld.
        auth_reason: The gateway's stable refusal reason on a 401, e.g.
            ``key_route_not_allowed``. Advertised in :attr:`HEADER_NAMES`, so it
            has to be parsed here too — a name in that list the parser ignores
            is a promise the SDK does not keep.
        response_cache: Executable nRouter response-cache outcome (``hit``,
            ``miss``, or ``bypass``), absent when caching did not participate.
        response_cache_age: Age in seconds of a response-cache hit.
        compression: Prompt compression outcome (``applied``, ``not_requested``,
            ``off``, or ``skipped`` — ``skipped`` on response-cache hits; absent
            on refusals).
        routing: Which chain entry answered (``direct`` or ``fallback:<n>``),
            absent on cache hits and refusals.
        attempts: Provider calls made for this request (>= 1), absent on cache
            hits and refusals.
        intent: Top evaluated intent category if intent routing was requested.
        model_deprecated: ``True`` when the model that served this request is
            deprecated and will be retired. The gateway sends the header only
            for a deprecated model, so ``None`` means it made no such claim —
            never "confirmed current".
        deprecation_notice: Notice and successor guidance for a deprecated
            model.
    """

    request_id: str | None = None
    latency_ms: int | None = None
    trace_id: str | None = None
    cost: float | None = None
    cost_status: str | None = None
    model: str | None = None
    host: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    limit_source: str | None = None
    budget_warning: str | None = None
    guardrails: str | None = None
    auth_reason: str | None = None
    response_cache: str | None = None
    response_cache_age: int | None = None
    compression: str | None = None
    routing: str | None = None
    attempts: int | None = None
    intent: str | None = None
    funding_source: str | None = None
    #: Why a saved provider key attempt fell back to prepaid credits when the
    #: organization enabled BYOK credit fallback (``credential_rejected``,
    #: ``permission_denied``, ``rate_limited``, ``overloaded``,
    #: ``connect_refused``, or ``plan_inactive`` when the BYOK subscription is
    #: inactive pre-provider). ``None`` on every other response.
    byok_fallback: str | None = None
    #: Why promo/hack credit did not fund a request charged to prepaid credits
    #: under the organization's paid fallback (e.g. ``pot_empty``,
    #: ``window_day``). ``None`` on every other response.
    pot_fallback: str | None = None
    allowance_reset: int | None = None
    model_deprecated: bool | None = None
    deprecation_notice: str | None = None

    #: Every response header this SDK reads, exactly as
    #: ``spec/nrouter-sdk-spec.json`` names them. Published so a caller (and the
    #: cross-SDK conformance gate) can see the set without parsing this module.
    #:
    #: ``ClassVar`` is load-bearing: without it ``dataclass`` makes this an
    #: INSTANCE FIELD, so it becomes a constructor parameter, joins ``repr``,
    #: ``==`` and ``asdict()`` — putting the whole header registry inside every
    #: serialized response — and can be overridden per instance.
    HEADER_NAMES: ClassVar[tuple[str, ...]] = (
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
        "x-nr-compression",
        "x-nr-routing",
        "x-nr-attempts",
        "x-nr-intent",
        "x-nr-funding-source",
        "x-nr-byok-fallback",
        "x-nr-pot-fallback",
        "x-nr-allowance-reset",
        "x-nr-model-deprecated",
        "x-nr-deprecation-notice",
    )

    @classmethod
    def from_headers(cls, headers: dict | Any) -> nRouterResponseMeta:
        """Parse nRouter response headers into metadata."""
        norm: dict[str, Any] = {}
        if hasattr(headers, "items"):
            for k, v in headers.items():
                if isinstance(k, str):
                    norm[k.lower()] = v
        elif isinstance(headers, dict):
            norm = {str(k).lower(): v for k, v in headers.items()}
        else:
            norm = {}

        cost_str = norm.get("x-nr-request-cost")
        cost = None
        if cost_str is not None and not isinstance(cost_str, bool):
            try:
                parsed = float(cost_str)
                if (
                    math.isfinite(parsed)
                    and parsed >= 0.0
                    and not (parsed == 0.0 and any(c in "123456789" for c in str(cost_str)))
                ):
                    cost = parsed
            except (ValueError, TypeError):
                cost = None

        def optional_int(name: str) -> int | None:
            value = norm.get(name)
            if value is None or isinstance(value, bool) or str(value).strip() == "":
                return None
            try:
                parsed_int = int(value)
                return parsed_int if parsed_int >= 0 else None
            except (ValueError, TypeError):
                return None

        def optional_bool(name: str) -> bool | None:
            # Only the two literal tokens. ``bool("false")`` is ``True``, so
            # coercing would report the opposite of what the header said; any
            # other value is unknown and stays ``None``.
            value = norm.get(name)
            if not isinstance(value, str):
                return None
            token = value.strip()
            if token == "true":
                return True
            if token == "false":
                return False
            return None

        return cls(
            request_id=norm.get("x-nr-request-id"),
            # `optional_int`, not a raw read: the gateway sends whole
            # milliseconds, so a fractional or non-numeric value is a mangled
            # header rather than a latency a caller should chart.
            latency_ms=optional_int("x-nr-latency-ms"),
            trace_id=norm.get("x-nr-trace-id"),
            cost=cost,
            cost_status=norm.get("x-nr-cost-status"),
            model=norm.get("x-nr-model"),
            host=norm.get("x-nr-host"),
            input_tokens=optional_int("x-nr-input-tokens"),
            output_tokens=optional_int("x-nr-output-tokens"),
            total_tokens=optional_int("x-nr-total-tokens"),
            cache_read_tokens=optional_int("x-nr-cache-read-tokens"),
            cache_write_tokens=optional_int("x-nr-cache-write-tokens"),
            limit_source=norm.get("x-nr-limit-source"),
            budget_warning=norm.get("x-nr-budget-warning"),
            guardrails=norm.get("x-nr-guardrails"),
            auth_reason=norm.get("x-nr-auth-reason"),
            response_cache=norm.get("x-nr-response-cache"),
            response_cache_age=optional_int("x-nr-response-cache-age"),
            compression=norm.get("x-nr-compression"),
            routing=norm.get("x-nr-routing"),
            attempts=optional_int("x-nr-attempts"),
            intent=norm.get("x-nr-intent"),
            funding_source=norm.get("x-nr-funding-source"),
            byok_fallback=norm.get("x-nr-byok-fallback"),
            pot_fallback=norm.get("x-nr-pot-fallback"),
            allowance_reset=optional_int("x-nr-allowance-reset"),
            model_deprecated=optional_bool("x-nr-model-deprecated"),
            deprecation_notice=norm.get("x-nr-deprecation-notice"),
        )

    @property
    def compression_status(self) -> CompressionStatus | None:
        """Exact case-sensitive parsed value of ``x-nr-compression``, or None."""
        return CompressionStatus.from_wire(self.compression)

    @property
    def is_priced(self) -> bool:
        """True when the gateway priced this request exactly."""
        return (
            self.cost_status == "exact"
            and self.cost is not None
            and math.isfinite(self.cost)
            and self.cost >= 0.0
        )

    @property
    def cache_age_seconds(self) -> int:
        """Age in seconds of a response-cache hit, or 0 if absent."""
        return self.response_cache_age if self.response_cache_age is not None else 0

    @property
    def is_cache_hit(self) -> bool:
        return self.response_cache == "hit"

    @property
    def is_cache_miss(self) -> bool:
        return self.response_cache == "miss"

    @property
    def is_cache_bypass(self) -> bool:
        return self.response_cache == "bypass"

    def parse_budget_warning(self) -> BudgetWarningInfo | None:
        if not self.budget_warning:
            return None
        parts = self.budget_warning.strip().split()
        if len(parts) != 3 or parts[1] != "soft_budget":
            return None
        scope = parts[0]
        amounts = parts[2].split("/")
        if len(amounts) != 2:
            return None
        try:
            spend = float(amounts[0])
            ceiling = float(amounts[1])
            if not math.isfinite(spend) or not math.isfinite(ceiling) or spend < 0 or ceiling <= 0:
                return None
            return BudgetWarningInfo(scope=scope, spend=spend, ceiling=ceiling)
        except (ValueError, TypeError):
            return None


@dataclass(frozen=True)
class BudgetWarningInfo:
    scope: str
    spend: float
    ceiling: float

