"""nRouter request option helpers shared by the Python surfaces."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from nroutersdk._errors import nRouterConfigurationError

PROMPT_TEMPLATE_ID_FIELD = "nrouter_prompt_template_id"
PROMPT_VERSION_ID_FIELD = "nrouter_prompt_version_id"
PROMPT_VARIABLES_FIELD = "nrouter_prompt_variables"
WEB_SEARCH_FIELD = "nrouter_web_search"
CACHE_FIELD = "nrouter_cache"
FALLBACKS_FIELD = "nrouter_fallbacks"
GUARDRAILS_FIELD = "nrouter_guardrails"
OPTIMIZE_FIELD = "nrouter_optimize"
COST_BAND_FIELD = "nrouter_cost_band"
HOST_FIELD = "nrouter_host"
TAGS_FIELD = "nrouter_tags"
EXTRA_BODY_FIELDS = (
    PROMPT_TEMPLATE_ID_FIELD,
    PROMPT_VERSION_ID_FIELD,
    PROMPT_VARIABLES_FIELD,
    WEB_SEARCH_FIELD,
    CACHE_FIELD,
    FALLBACKS_FIELD,
    OPTIMIZE_FIELD,
    COST_BAND_FIELD,
    GUARDRAILS_FIELD,
    HOST_FIELD,
    TAGS_FIELD,
)

#: The three strategies ``nrouter_optimize`` accepts, for ``nrouter/auto`` only
#: (``"balanced"`` is the built-in default when unset).
OPTIMIZE_VALUES = ("quality", "balanced", "cost")

#: The three ceilings ``nrouter_cost_band`` accepts on cost-mode ``nrouter/auto``.
COST_BAND_VALUES = ("low", "mid", "high")

#: Wire header name for per-request trace detail cap (``off``, ``stages``, ``verbose``).
TRACE_HEADER = "x-nr-trace"

#: Wire header name for per-request stage-level trace emission cap (``off``, ``stages``, ``verbose``).
TRACE_STAGES_HEADER = "x-nr-trace-stages"

#: Canonical per-request trace detail cap tokens for ``x-nr-trace`` and ``x-nr-trace-stages``.
TRACE_LEVEL_VALUES = ("off", "stages", "verbose")

TraceLevel = Literal["off", "stages", "verbose"]

_VALID_TRACE_WIRE_VALUES = frozenset({"off", "stages", "verbose", "0", "1", "true", "false"})

#: Example host keys for ``nrouter_host`` / ``x-nr-host``. EXAMPLES, not the
#: set: hosts are an open set that grows without an SDK release, so the SDK
#: accepts any lowercase host key and the gateway refuses one it does not know
#: (``400 invalid_request``) or one that does not serve the model
#: (``404 model_not_found``). Each model page on nrouter.ai/models lists the
#: hosts that serve it and each host's price.
HOST_EXAMPLES = (
    "azure",
    "bedrock",
    "vertex",
    "openai",
    "anthropic",
    "deepinfra",
)

#: A lowercase host key (``"azure"``, ``"bedrock"``, ...). Open string by
#: design — see :data:`HOST_EXAMPLES`.
HostName = str

_HOST_KEY = re.compile(r"[a-z0-9][a-z0-9_-]*")

#: Published ceilings, from ``spec/nrouter-sdk-spec.json`` (``extra_body_fields``).
#:
#: Enforced HERE rather than left to the gateway. The gateway refuses an
#: over-long list with a 400 the caller pays a round trip for, and that refusal
#: names the wire field (``nrouter_fallbacks``) rather than the Python argument
#: they actually set. A local refusal costs nothing and names the argument.
MAX_FALLBACKS = 4
MAX_GUARDRAILS = 8
MAX_TAGS = 16
MAX_TAG_KEY_BYTES = 64
MAX_TAG_VALUE_BYTES = 256

_TENANCY_KEYS = {"organizationid", "orgid", "teamid", "userid", "nrouterorg"}


def _normalize_key(key: str) -> str:
    return key.lower().replace("_", "")


def _configuration_error(message: str) -> nRouterConfigurationError:
    """Every refusal in this module is CONFIGURATION kind: permanent, never
    retried, raised before anything left the process.

    It said so and then built `nRouterRequestError`, the class the gateway's
    own `invalid_request` 400s arrive as — so a caller branching on the class
    could not tell a locally refused ceiling from a billed round trip. JS
    raises `nRouterConfigurationError` here and Go returns `KindConfiguration`
    with `Status: 0`; this is the same classification in Python.
    """
    return nRouterConfigurationError(message)


def _names(value: Sequence[str], *, argument: str, ceiling: int) -> list[str]:
    """Normalize one override list, or refuse it.

    Whitespace-only entries are refused rather than trimmed away. Dropping one
    leaves the caller with a SHORTER list than they wrote and no way to know:
    for guardrails that is a safety control the request was never inspected by,
    and for fallbacks it is a chain shorter than the one they reasoned about.
    """
    out: list[str] = []
    for entry in value:
        if not isinstance(entry, str) or not entry.strip():
            raise _configuration_error(
                f"{argument} contains an empty entry. Every entry must be a "
                f"non-empty name; an entry silently dropped here is a shorter "
                f"list than you wrote, with nothing saying so."
            )
        out.append(entry.strip())
    if len(out) > ceiling:
        raise _configuration_error(
            f"{argument} carries {len(out)} entries; the gateway accepts at "
            f"most {ceiling}. Sent as-is the whole request is refused with a "
            f"400 before any provider call."
        )
    return out


def format_trace(value: TraceLevel | bool | str, option_name: str = "trace") -> str:
    """Validate and format a trace detail cap for ``x-nr-trace`` or ``x-nr-trace-stages``."""
    raw = str(value).lower() if isinstance(value, bool) else str(value).strip()
    if "\r" in raw or "\n" in raw:
        raise ValueError(f"{option_name} must not contain CRLF characters")
    if raw not in _VALID_TRACE_WIRE_VALUES:
        raise ValueError(
            f"{option_name} must be one of 'off', 'stages', or 'verbose' "
            f"(aliases: '0', '1', 'true', 'false'); got {raw!r}."
        )
    return raw


def format_host(host: str) -> str:
    """Validate the SHAPE of a host key for ``nrouter_host`` or ``x-nr-host``.

    Only the shape is checked here (a lowercase key: letters, digits, ``-`` or
    ``_``). Whether the host exists and serves the model is the gateway's
    decision, because the host set is open — a list baked into this SDK would
    refuse a host added after the release. A pinned call is charged that
    host's list price, and a pinned host that is down fails the call rather
    than moving to another host.
    """
    if not isinstance(host, str) or _HOST_KEY.fullmatch(host) is None:
        raise _configuration_error(
            "host must be a lowercase host key (letters, digits, '-' or '_'; "
            f"e.g. {', '.join(repr(h) for h in HOST_EXAMPLES)}); it maps onto "
            "the gateway field nrouter_host and header x-nr-host."
        )
    return host


def _normalize_tags(tags: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(tags, Mapping):
        raise _configuration_error(
            "tags must be a mapping of string keys to string values; it maps onto "
            "the gateway field nrouter_tags."
        )
    if len(tags) > MAX_TAGS:
        raise _configuration_error(
            f"tags carries {len(tags)} entries; the gateway accepts at most {MAX_TAGS} "
            "tag pairs for nrouter_tags."
        )
    out: dict[str, str] = {}
    for raw_key, raw_val in tags.items():
        if not isinstance(raw_key, str) or not raw_key.strip():
            raise _configuration_error(
                "tags keys must be non-empty strings for nrouter_tags."
            )
        if not isinstance(raw_val, str):
            raise _configuration_error(
                f"tags[{raw_key!r}] must be a string for nrouter_tags."
            )
        key = raw_key.strip()
        if "\r" in key or "\n" in key or "\r" in raw_val or "\n" in raw_val:
            raise _configuration_error(
                "tags must not contain carriage return or line feed characters."
            )
        if len(key.encode("utf-8")) > MAX_TAG_KEY_BYTES:
            raise _configuration_error(
                f"tags key {key!r} exceeds the {MAX_TAG_KEY_BYTES}-byte limit for nrouter_tags."
            )
        if len(raw_val.encode("utf-8")) > MAX_TAG_VALUE_BYTES:
            raise _configuration_error(
                f"tags[{key!r}] value exceeds the {MAX_TAG_VALUE_BYTES}-byte limit for nrouter_tags."
            )
        out[key] = raw_val
    return out


def build_extra_body(
    *,
    prompt_template_id: str | None = None,
    prompt_version_id: str | None = None,
    prompt_variables: Mapping[str, str] | None = None,
    web_search: bool | None = None,
    fallbacks: Sequence[str] | None = None,
    guardrails: Sequence[str] | None = None,
    cache: bool | None = None,
    optimize: Literal["quality", "balanced", "cost"] | None = None,
    cost_band: Literal["low", "mid", "high"] | None = None,
    host: HostName | None = None,
    tags: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Map Python options to the exact nRouter gateway body fields.

    The field set is CLOSED — ``extra_body_fields`` in
    ``spec/nrouter-sdk-spec.json`` is the whole of what the gateway lifts off a
    request body, and it forwards everything else to the provider verbatim. A
    field this SDK invents is therefore not an error a caller ever sees; it is a
    dead option that looks live.

    ``guardrail_ids`` USED to live here as a REFUSAL, and that was correct while
    it lasted: measured 2026-08-28, no gateway read any per-request guardrail
    field, so sending one bought the caller an opaque provider rejection. The
    gateway added real per-request overrides on 2026-09-17 —
    ``nrouter_fallbacks`` and ``nrouter_guardrails`` — so the refusal now
    inverts its own reason and is gone. The replacements are NOT renames:

    * ``fallbacks`` REPLACES the organization's fallback policy for this one
      call; it is not merged with it. ``model`` stays the primary.
    * ``guardrails`` is ADD-ONLY. It adds to what the key, team and organization
      already assign and to the platform moderation floor, and can never remove,
      relax or replace any of them. A request cannot turn a guardrail off.

    An empty list is OMITTED rather than sent. On this wire omission and
    emptiness mean different things: an empty list is a caller asking for
    something, and ``fallbacks=state.selected`` with an empty default is a
    caller asking for nothing.
    """
    extra: dict[str, Any] = {}
    if prompt_template_id is not None and not isinstance(prompt_template_id, str):
        raise _configuration_error(
            "prompt_template_id must be a UUID string; it maps onto the "
            "gateway field nrouter_prompt_template_id."
        )
    trimmed_template_id = (
        prompt_template_id.strip() if isinstance(prompt_template_id, str) else ""
    )
    if trimmed_template_id:
        extra[PROMPT_TEMPLATE_ID_FIELD] = prompt_template_id
    if prompt_version_id is not None:
        if not isinstance(prompt_version_id, str):
            raise _configuration_error(
                "prompt_version_id must be a UUID string; it maps onto the "
                "gateway field nrouter_prompt_version_id."
            )
        trimmed_version_id = prompt_version_id.strip()
        if trimmed_version_id:
            if not trimmed_template_id:
                raise _configuration_error(
                    "prompt_version_id requires prompt_template_id; the gateway "
                    "refuses nrouter_prompt_version_id without "
                    "nrouter_prompt_template_id (400 invalid_request)."
                )
            extra[PROMPT_VERSION_ID_FIELD] = trimmed_version_id
    if prompt_variables:
        extra[PROMPT_VARIABLES_FIELD] = dict(prompt_variables)
    if web_search is not None:
        if not isinstance(web_search, bool):
            raise _configuration_error(
                "web_search must be a boolean; it maps onto the gateway field "
                "nrouter_web_search."
            )
        extra[WEB_SEARCH_FIELD] = web_search
    if cache is False:
        extra[CACHE_FIELD] = False
    if fallbacks:
        extra[FALLBACKS_FIELD] = _names(
            fallbacks, argument="fallbacks", ceiling=MAX_FALLBACKS
        )
    if optimize is not None:
        # Strategy for ``nrouter/auto`` only. A bad value is refused here,
        # naming the argument; pairing it with another model is refused by the
        # gateway with 400 ``invalid_request``.
        if optimize not in OPTIMIZE_VALUES:
            raise _configuration_error(
                'optimize must be "quality", "balanced", or "cost"; it maps onto the '
                "gateway field nrouter_optimize and applies to the model "
                "nrouter/auto only."
            )
        extra[OPTIMIZE_FIELD] = optimize
    if cost_band is not None:
        if cost_band not in COST_BAND_VALUES:
            raise _configuration_error(
                'cost_band must be "low", "mid", or "high"; it maps onto the '
                "gateway field nrouter_cost_band and applies to cost-mode "
                "nrouter/auto requests only."
            )
        extra[COST_BAND_FIELD] = cost_band
    if guardrails:
        extra[GUARDRAILS_FIELD] = _names(
            guardrails, argument="guardrails", ceiling=MAX_GUARDRAILS
        )
    if host is not None:
        extra[HOST_FIELD] = format_host(host)
    if tags is not None:
        normalized_tags = _normalize_tags(tags)
        if normalized_tags:
            extra[TAGS_FIELD] = normalized_tags
    return extra


def vet_extra(extra: Mapping[str, Any]) -> None:
    """Refuse body fields that cannot be safely honored by the gateway."""
    for key in extra:
        if _normalize_key(key) in _TENANCY_KEYS:
            raise _configuration_error(
                f'extra_body must not carry the tenancy field "{key}". The '
                "gateway resolves organization, team, and user from the "
                "authenticated API key alone."
            )
        if key == "__proto__":
            raise _configuration_error('extra_body must not carry a "__proto__" key; remove it.')
