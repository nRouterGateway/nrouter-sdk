# nrouter-sdk sub-skill: request-options

The request body as a wire surface: the closed 11-field set of lifted `nrouter_*` keys and the typed option builders.

Parent skill: nrouter-sdk

## Source of truth

- `spec/nrouter-sdk-spec.json` → `extra_body_fields` (11 top-level keys, shapes, and refusals) and `message_part_fields` (`nrouter_compress`).
- `conformance/check_conformance.py` → `OPTION_BUILDERS`, `NO_OPTION_BUILDER`, `check_option_builders`.

## The request body is a wire surface

`spec.extra_body_fields` is the **closed** 11-field set of lifted `nrouter_*` keys; the gateway strips every lifted key before provider egress, forwards non-`nrouter_*` fields verbatim, and refuses any **unknown `nrouter_*` key with 400 `invalid_request`**.

| Field | Shape & Scope | Refusal |
|---|---|---|
| `nrouter_fallbacks` | 1–4 model ids in order; **REPLACES** (never merges) the org fallback policy; `model` stays primary, unlisted. Text wires (`/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`). | unroutable target (incl. alias/auto/allowance names or out-of-band target under cost mode) → `400 fallback_not_allowed`, before egress |
| `nrouter_guardrails` | 1–8 ids/names; **ADD-ONLY** — never removes, relaxes or replaces an assigned guardrail or the moderation floor. Supported on all **12 guardrail-bearing POST routes**: `/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`, `/v1/messages/count_tokens`, `/v1/decisions`, `/v1/embeddings`, `/v1/images/generations`, `/v1/videos`, `/v1/audio/speech`, `/v1/audio/transcriptions`, and `/v1/audio/translations`. | not owned by the org → `400 guardrail_not_found`; broken rule → `422 guardrail_misconfigured` |
| `nrouter_cache` | Boolean (default `true`); `false` forces provider egress for buffered text (streams never cached). Accepted and stripped on `/v1/decisions` and `/v1/embeddings` (never cached). | non-boolean → `400 invalid_request`; bypass emits `x-nr-response-cache: bypass` |
| `nrouter_optimize` | `"quality"` \| `"balanced"` \| `"cost"` for `nrouter/auto` on `/v1/chat/completions`, `/v1/messages`, `/v1/responses`. | unknown value or non-`nrouter/auto` model → `400 invalid_request`; `nrouter/auto` on `/v1/completions` → `404` |
| `nrouter_cost_band` | `"low"` \| `"mid"` (default) \| `"high"` ceiling for cost-mode `nrouter/auto` only. | wrong model/strategy/value → `400 invalid_request`; empty pool → `400 cost_band_unsatisfiable` |
| `nrouter_host` | Open lowercase host key (`^[a-z0-9][a-z0-9_-]*$`, e.g. `openai`, `anthropic`, `azure`, `vertex`, `bedrock`, `google`, `deepinfra`, `meta`, `alibaba`, `deepseek`, `mistral`, `groq`, `together`, `typesafe`); equivalent to `x-nr-host`. | unknown host or conflict with `x-nr-host` or sent with `nrouter/auto` → `400 invalid_request`; host doesn't serve model → `404 model_not_found`; conflicts with `only`-mode key default host → `403 host_not_allowed_for_key` |
| `nrouter_web_search` | Boolean; enables or disables built-in web search grounding on supported text wires. | non-boolean → `400 invalid_request`; org disabled → `403 org_web_search_disabled`; pot without paid fallback → `400 pot_route_feature_unsupported` |
| `nrouter_prompt_template_id` | UUID string overriding the org default prompt template. | malformed UUID → `400 invalid_request` |
| `nrouter_prompt_version_id` | UUID string pinning a prompt version (requires `nrouter_prompt_template_id`). | sent without template id or non-UUID → `400 invalid_request` |
| `nrouter_prompt_variables` | JSON object of Jinja2 template variables. | non-object → `400 invalid_request` |
| `nrouter_tags` | String-to-string spend tag map (up to 16 pairs, key `<= 64` bytes, value `<= 256` bytes); merged with `x-nr-tags` and string `metadata` entries (explicit tags win); stripped before provider egress. | invalid shape or limit exceeded → `400 invalid_request` |

Per-message/part exclusion marker (not a top-level `extra_body_fields` key): `"nrouter_compress": false` on an individual message or content block inside `messages[]`, `input[]`, or `system[]` on the 4 text wires excludes that part from prompt compression and is stripped before egress.

A field an SDK does not model is unreachable for its callers, not merely unsugared — a new entry in `extra_body_fields` propagates to every SDK (sub-skill `parity`).

## Typed option builders

Typed option builders exist in only some SDKs; never claim all. Derive:

```bash
python3 -c "import sys;sys.path.insert(0,'conformance');import check_conformance as c;\
print('typed:',sorted(c.OPTION_BUILDERS));print('none:',sorted(c.NO_OPTION_BUILDER))"
```

`check_option_builders` fails a builder that omits a spec field, a `NO_OPTION_BUILDER` entry that grew a builder, and a builder naming an invented `nrouter_*` key.
