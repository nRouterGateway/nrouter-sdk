# nrouter-sdk sub-skill: request-options

The request body as a wire surface: the closed set of lifted `nrouter_*` keys and the typed option builders.

Parent skill: nrouter-sdk

## Source of truth

- `spec/nrouter-sdk-spec.json` → `extra_body_fields` (shape and refusals).
- `conformance/check_conformance.py` → `OPTION_BUILDERS`, `NO_OPTION_BUILDER`, `check_option_builders`.

## The request body is a wire surface

`spec.extra_body_fields` is the **closed** set of lifted `nrouter_*` keys; the rest is forwarded verbatim; an **unknown `nrouter_*` key is 400**. The three most mis-modelled:

| Field | Shape | Refusal |
|---|---|---|
| `nrouter_fallbacks` | 1–4 model ids in order; **REPLACES** (never merges) the org fallback policy; `model` stays primary, unlisted. Text wires. | unroutable target (incl. alias/auto/allowance names) → `400 fallback_not_allowed`, before egress |
| `nrouter_guardrails` | 1–8 ids/names; **ADD-ONLY** — never removes, relaxes or replaces an assigned guardrail or the moderation floor. Text wires. | not owned by the org → `400 guardrail_not_found` |
| `nrouter_cache` | Boolean; `false` forces egress for buffered text (streams never cached). | none; `x-nr-response-cache: bypass` |

A field an SDK does not model is unreachable for its callers, not merely unsugared — a new entry in `extra_body_fields` propagates to every SDK (sub-skill `parity`).

## Typed option builders

Typed option builders exist in only some SDKs; never claim all. Derive:

```bash
python3 -c "import sys;sys.path.insert(0,'conformance');import check_conformance as c;\
print('typed:',sorted(c.OPTION_BUILDERS));print('none:',sorted(c.NO_OPTION_BUILDER))"
```

`check_option_builders` fails a builder that omits a spec field, a `NO_OPTION_BUILDER` entry that grew a builder, and a builder naming an invented `nrouter_*` key.
