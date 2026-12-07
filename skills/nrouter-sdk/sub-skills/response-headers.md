# nrouter-sdk sub-skill: response-headers

Reading a gateway response: the `x-nr-*` headers and the refusal codes an SDK must surface correctly.

Parent skill: nrouter-sdk

## Source of truth

`spec/nrouter-sdk-spec.json` → `response_headers`, `errors`, `error_envelope`. Each header below is a `spec.response_headers` entry — read it, don't retype it.

## Reading a response

- **`x-nr-routing`** (`direct` | `fallback:<n>`, 0-based, primary = 0) and **`x-nr-attempts`** (provider calls incl. retries/failovers) are emitted; **both ABSENT on a cache hit and on every refusal** (pinned by `tracing_curl`).
- **`x-nr-guardrails`** (case-sensitive; `value_semantics` in the spec): `redacted` = the prompt was REWRITTEN before sending; `partial` = some content went uninspected (normal on audio uploads), not that anything was acted on. Absence ≠ `none`. No policy name, id or count, ever.
- **`x-nr-response-cache`**: `hit` | `miss` | `bypass`.
- **`x-nr-limit-source`** is present on 402 as well as 429; `budget` is a value.
- A model outside the key's access list is **403 `x-nr-auth-reason: key_model_not_allowed`**, not 404; `model_not_found` = alias absent or invisible to the key.
- **No card on file:** `card_required` (402, `x-nr-auth-reason: card_required`) — every organization, BYOK included, needs a card on file; refused before any provider call.
- **Bring-your-own-key responses & errors:**
  - `x-nr-funding-source` can be `byok`; on `byok`, `x-nr-cost-status: byok` and `x-nr-request-cost` is absent.
  - `x-nr-byok-fallback` is present when a saved key attempt fails non-billably and credit fallback answers on credits (`x-nr-funding-source: credits`).
  - Error codes: `byok_plan_required` (402), `byok_credential_rejected` (401), `byok_credential_unavailable` (409; no usable customer key and credit fallback not enabled), and `byok_fair_use_exceeded` (429, with `x-nr-limit-source: byok_fair_use`).

## Derive the current surface

```bash
python3 - <<'PY'
import json; s = json.load(open('spec/nrouter-sdk-spec.json'))
for k in ('response_headers', 'errors', 'extra_body_fields'):
    print(k, len(s[k]), sorted(s[k]))
print('version', s['version'])
PY
```

How each SDK classifies these refusals (code → type → status): sub-skill `hardening`.
