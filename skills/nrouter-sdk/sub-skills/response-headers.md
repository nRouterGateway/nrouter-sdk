# nrouter-sdk sub-skill: response-headers

Reading a gateway response: all 28 `x-nr-*` response headers, 9 request headers, and the refusal codes an SDK must surface correctly.

Parent skill: nrouter-sdk

## Source of truth

`spec/nrouter-sdk-spec.json` → `response_headers` (28), `request_headers` (9), `errors`, `error_envelope`. Each header below is a `spec.response_headers` entry — read it, don't retype it.

## Reading a response

- **`x-nr-request-cost` and `x-nr-cost-status`** (`exact` | `unpriced` | `byok` | `pending`): exact USD cost at the serving host's list price; absent when unpriced, BYOK, or credit-funded stream headers (`pending`). Every SDK must parse non-finite (`NaN`/`Inf`), negative, or underflowing (`1e-999` → `0.0`) values as absent (`null`/`None`), never `0`.
- **`x-nr-routing`** (`direct` | `fallback:<n>`, 0-based, primary = 0) and **`x-nr-attempts`** (provider calls incl. retries/failovers) are emitted; **both ABSENT on a cache hit and on every refusal** (pinned by `tracing_curl`).
- **`x-nr-guardrails`** (case-sensitive; `value_semantics` in the spec): `redacted` = the prompt was REWRITTEN before sending; `partial` = some content went uninspected (normal on audio uploads), not that anything was acted on. Absence ≠ `none` (and intentionally absent on `GET /v1/videos/{id}` and `GET /v1/videos/{id}/content`). No policy name, id or count, ever.
- **`x-nr-response-cache`**: `hit` | `miss` | `bypass` (paired with `x-nr-response-cache-age` on hits).
- **`x-nr-compression`**: `applied` | `not_requested` | `off` | `skipped` on the four text wires (exact case-sensitive match).
- **`x-nr-limit-source`** can appear on 402 or 429. Valid values include `budget`, `pot_window`, `byok_fair_use`, and `repeated_failure`. For `429 repeated_failed_request`, surface the safe reason and the wait in `Retry-After` so callers can correct the request before retrying.
- **Promo credit on a paid-credit refusal (R1):** `insufficient_credits` stays HTTP 402. Surface the gateway message to tell the customer why the model cannot use their promo balance. Classify by the code and keep the caller in control of changing models or resending. The JS `nr.chat` helper and Python `chat.completions.create` expose the text in `nRouterCreditError`. The inherited JS OpenAI resource retains its existing vendor error with the same gateway message available in `error.error.message`.
- **`x-nr-auth-reason`** carries the machine-readable auth/policy refusal reason (20 values, incl. `key_blocked`, `key_model_not_allowed`, `org_web_search_disabled`, `card_required`, `company_sign_in_required`, `platform_maintenance`). A model outside the key's access list on an inference wire is **403 `key_model_not_allowed`**; on `GET /v1/models/{model_id}`, unknown or ACL-hidden models return **404 `model_not_found`** (zero existence oracle).
- **Key default host (spec `key_default_host`):** a key can carry a default host in `prefer` or `only` mode (a key property; SDKs send nothing). On `only`: `model_not_on_key_host` (403, message names the hosts that serve the model) and `host_not_allowed_for_key` (403, a per-call `nrouter_host` / `x-nr-host` naming another host); both before any provider call, $0, no `x-nr-host`. All ten SDKs (JS/TS, Python, Java, Go, Rust, Dart, R, Swift, Kotlin, and Android via Kotlin core) name both, in the same class as `model_denied_by_*` (Python/JS base `nRouterError`; Go `ErrOther`, Rust `Other`, Swift `.other`, R `nrouter_other_error`, and the matching class in Java, Kotlin, Android, Dart); conformance pins them with no pending exemption. `x-nr-host` names the serving host on every served response.
- **No card on file:** `card_required` (402, `x-nr-auth-reason: card_required`) — every organization, BYOK included, needs a card on file; refused before any provider call.
- **Bring-your-own-key responses & errors:**
  - `x-nr-funding-source` can be `byok`; on `byok`, `x-nr-cost-status: byok` and `x-nr-request-cost` is absent.
  - `x-nr-byok-fallback` is present when a saved key attempt fails non-billably (or BYOK plan is inactive pre-provider) and credit fallback answers on credits (`x-nr-funding-source: credits`).
  - Error codes: `byok_plan_required` (402), `byok_credential_rejected` (401), `byok_credential_unavailable` (409; no usable customer key and credit fallback not enabled), and `byok_fair_use_exceeded` (429, with `x-nr-limit-source: byok_fair_use`).

## Derive the current surface

```bash
python3 - <<'PY'
import json; s = json.load(open('spec/nrouter-sdk-spec.json'))
for k in ('response_headers', 'request_headers', 'errors', 'extra_body_fields'):
    print(k, len(s[k]), sorted(s[k]))
print('supported_endpoints', len(s['supported_endpoints']), 'service_endpoints', len(s.get('service_endpoints', [])))
print('version', s['version'])
PY
```

How each SDK classifies these refusals (code → type → status): sub-skill `hardening`.
