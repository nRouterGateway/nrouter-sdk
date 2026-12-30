# nRouter SDK for R

[![R-universe version](https://nroutergateway.r-universe.dev/nrouter/badges/version)](https://nroutergateway.r-universe.dev/nrouter)
[![R-universe checks](https://nroutergateway.r-universe.dev/nrouter/badges/checks)](https://nroutergateway.r-universe.dev/nrouter)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/nRouterGateway/nrouter-sdk/blob/main/LICENSE)

One API key for models across six provider clouds. There is no official OpenAI
SDK for R, so this package calls the gateway's HTTP API directly via `httr`.

**Registry & Package URL:** [https://nroutergateway.r-universe.dev/nrouter](https://nroutergateway.r-universe.dev/nrouter)  
**Registry Status:** 🧪 Public Preview on R-universe (Package `nrouter` v3.1.9)

```r
# Public preview from R-universe.
install.packages(
  "nrouter",
  repos = c(
    nroutergateway = "https://nroutergateway.r-universe.dev",
    CRAN = "https://cloud.r-project.org"
  )
)
```

For a development install directly from the monorepo:

```r
remotes::install_github("nRouterGateway/nrouter-sdk", subdir = "sdks/r")
```

## TypeSafe Jev System One

[`demo/jev_system_one.R`](demo/jev_system_one.R) sends a typed decision
request to `POST /v1/decisions` (`typesafe/jev`) and prints the keyed
`noul`, `choice`, and `rubric` answers plus nRouter metadata. See the cross-SDK
[`JEV Examples`](../../examples/README.md) index for prerequisites and
feature limits.

## Authentication & Setup

Set your API key in your environment or `.Renviron`:

```r
Sys.setenv(NROUTER_API_KEY = "sk-nrouter-your-api-key-here")
```

## Use it

```r
library(nrouter)

client <- nrouter_client()                  # reads NROUTER_API_KEY

result <- nrouter_chat_completions(client, list(
  model = "gpt-5.4-mini",
  messages = list(list(role = "user", content = "Hello!"))
))

result$body$choices[[1]]$message$content
```

## Streaming

The four text-generation wires invoke a callback as each SSE event arrives.
The parser accepts OpenAI `[DONE]` and native Anthropic `message_stop`
terminators, and raises the same classed conditions for in-band gateway errors.

```r
nrouter_messages_stream(client, list(
  model = "claude-haiku-5-5",
  max_tokens = 64,
  messages = list(list(role = "user", content = "Hello!"))
), function(chunk) {
  cat(chunk$delta)
})
```

The other helpers are `nrouter_chat_completions_stream()`,
`nrouter_completions_stream()`, and `nrouter_responses_stream()`;
`nrouter_stream()` is the generic escape hatch. Return `FALSE` from the callback
to cancel early. Opening response headers carry the request ID, while final
cost normally remains unknown because headers are committed before generation
finishes; unknown stays `NULL`, never zero.

One-call form, when you do not need the metadata:

```r
nrouter_chat(list(list(role = "user", content = "Hello!")))
```

## What a call cost

```r
print(result$meta)
#> <nrouter_meta>
#>   request_id: nrouter-a1b2c3d4
#>   model:      gpt-5.4-mini
#>   cost:       $0.00042

# Branch on the status, never on `cost` being falsy. An unpriced model reports
# cost = NULL, and rendering that as 0 reports a free request — which no
# enabled model is.
if (nrouter_is_priced(result$meta)) {
  sprintf("$%f", result$meta$cost)
} else {
  "unpriced"
}
```

`nrouter_meta` carries every `x-nr-*` header the gateway emits, named in
snake_case — `x-nr-request-cost` becomes `cost`, `x-nr-host` becomes `host`,
`x-nr-guardrails` becomes `guardrails`,
`x-nr-cache-read-tokens` becomes `cache_read_tokens`, `x-nr-funding-source`
becomes `funding_source` (`allowance`, `credits`, `promo`, `hack`, or `byok`),
and `x-nr-pot-fallback` becomes `pot_fallback` (present only when a promotional
or hackathon model falls back to prepaid credits with organization consent). Any element is `NULL`
when the gateway did not send that header. The authoritative set is
[`spec/gateway-response-headers.json`](../../spec/gateway-response-headers.json),
derived from the gateway and held against this SDK by
`conformance/check_conformance.py`. This page does not restate it: a copied
list of a set that grows is a list that goes stale, and under the word "every"
it becomes a false claim of exhaustiveness rather than a stale number.

## Errors are classed conditions

Every refusal is raised as an R condition whose class vector runs
specific-to-general, so you can catch a family or one kind:

```r
tryCatch(
  nrouter_chat_completions(client, body),

  # One kind.
  nrouter_guardrail_blocked_error = function(e) message("blocked: ", conditionMessage(e)),
  nrouter_credit_error            = function(e) message("out of credits"),

  nrouter_rate_limit_error = function(e) {
    # e$limit_source names WHICH ceiling refused. NULL when the gateway could
    # not attribute it — this SDK does not guess, because sending a customer to
    # raise the wrong limit is worse than saying nothing.
    if (nrouter_is_retryable(e)) retry_later()
  },

  # Or the whole family.
  nrouter_error = function(e) message("nRouter refused: ", conditionMessage(e))
)
```

| Class | Code(s) | HTTP |
|---|---|---|
| `nrouter_request_error` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `payload_too_large`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `nrouter_guardrail_blocked_error` | `guardrail_blocked` | 400 |
| `nrouter_authentication_error` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `nrouter_credit_error` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `nrouter_budget_exceeded_error` | `budget_exceeded` | 402 |
| `nrouter_not_found_error` | `model_not_found` | 404 |
| `nrouter_rate_limit_error` | `rate_limit_exceeded`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded`, `repeated_failed_request` | 429 |
| `nrouter_service_error` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `nrouter_region_unavailable_error` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `nrouter_other_error` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `nrouter_transport_error` | never reached the gateway | — |

Every one also carries `nrouter_error`, `error` and `condition`.
`nrouter_is_retryable()` is true only for rate-limit, service and transport
failures.

## Configuration

```r
nrouter_client(
  api_key  = my_key,                              # else NROUTER_API_KEY
  base_url = "https://api-stage.nrouter.ai/v1"    # stage
)
```

## Endpoints

All 16 gateway operations have named helpers: `nrouter_chat_completions()`,
`nrouter_completions()`, `nrouter_decisions()` (`POST /v1/decisions`),
`nrouter_embeddings()`, `nrouter_images_generations()`, `nrouter_messages()`,
`nrouter_count_tokens()`, `nrouter_responses()`, `nrouter_models()`,
`nrouter_model()`, `nrouter_create_video()` (`POST /v1/videos`),
`nrouter_retrieve_video()`, `nrouter_download_video_content()`,
`nrouter_audio_speech()` (`POST /v1/audio/speech`),
`nrouter_audio_transcriptions()`, and `nrouter_audio_translations()`.
`nrouter_request()`, `nrouter_bytes()`, and `nrouter_multipart()` remain
available as escape hatches.

**Not JSON:** `nrouter_audio_transcriptions()` and `nrouter_audio_translations()`
send multipart/form-data (the gateway requires a binary `file` part, so the JSON
helpers cannot reach them). `nrouter_audio_speech()` and
`nrouter_download_video_content()` return raw bytes plus metadata;
`nrouter_bytes()` remains available for other non-JSON responses. The JSON
helpers refuse a non-JSON response rather than handing back an empty body for a
request you were billed for.

## Build and test

```bash
cd sdks
R CMD build r && R CMD check nrouter_3.1.9.tar.gz --as-cran   # Status: OK
```

Publishing: [PUBLISHING.md](PUBLISHING.md).

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache = TRUE`). Build typed request options via `nrouter_build_extra_body(cache = FALSE)` to emit `nrouter_cache = FALSE` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `res$meta$response_cache` (`x-nr-response-cache`: `"hit"`, `"miss"`, `"bypass"`, or `NULL`), `res$meta$response_cache_age` (`x-nr-response-cache-age`, seconds on hits), and `nrouter_is_cache_hit(meta)` / `nrouter_is_cache_miss(meta)` / `nrouter_is_cache_bypass(meta)`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  `res$meta$guardrails` reads `x-nr-guardrails` against the closed
  `NROUTER_GUARDRAIL_STATUS` tokens (`none`, `monitor`, `redacted`, `pass`,
  `partial`, `blocked`, `unavailable`; `NULL` means no guardrail claim, never
  `none`). Pass per-request add-only `nrouter_guardrails` (up to 8 org-owned
  ids or names across all 12 guardrail-bearing POST routes) via
  `nrouter_build_extra_body(guardrails = c("pii-strict"))`.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `compress = "on"` or `compress = "off"` (sent via `x-nr-compress`;
  unrecognized values fail closed to `"off"`) on the four text wires, or set
  `"nrouter_compress": false` on an individual message or content block to
  exclude that part. `res$meta$compression` (and
  `nrouter_parse_compression_status(res$meta$compression)`) reads
  `x-nr-compression` against the closed `NROUTER_COMPRESSION_STATUS` tokens
  (`applied`, `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — read
  `res$meta$request_id` (`x-nr-request-id`), `res$meta$latency_ms`
  (`x-nr-latency-ms`, edge-to-headers ms), `res$meta$trace_id` (`x-nr-trace-id`,
  the gateway's own root trace ID — inbound caller `x-nr-trace-id` is never
  adopted), and `res$meta$cost` / `res$meta$cost_status` (`x-nr-cost-status`:
  `"exact"`, `"unpriced"`, `"byok"`, or `"pending"` on streams). Pass
  `session_id` (`x-nr-session-id`: any string up to 256 bytes; powers the
  Sessions tab up to 90 days; never refused, forwarded upstream, echoed, or used
  as identity), `tags` (`x-nr-tags`) or `nrouter_build_extra_body(tags = ...)`
  (`nrouter_tags`, up to 16 string pairs), and
  `trace = NROUTER_TRACE_LEVEL$STAGES` /
  `trace_stages = NROUTER_TRACE_LEVEL$OFF` (`x-nr-trace` /
  `x-nr-trace-stages`: `"off"`, `"stages"`, or `"verbose"`; may lower, never
  raise, the org trace level). Free routes carry no `x-nr-request-cost`:
  `/v1/messages/count_tokens`, and video polling and content retrieval.

[Routing and fallbacks](https://nrouter.ai/docs/guides/router-settings)
carry two conditions worth knowing before you rely on failover you have not
enabled:

- **Two ways to ask for a model, chosen by what you put in `model`.**
  *Direct*: name the model; nRouter never swaps it for another. A concrete
  model is never re-routed and inherits no hidden fallback — a different model
  answers only through a fallback you configured yourself (Router Settings, or
  `nrouter_fallbacks` on the request). *`nrouter/auto`*: nRouter chooses an
  eligible model for you. Either way you pay the served model's list price,
  and `x-nr-model` names it.
- **Selection strategies on `nrouter/auto`.** Pass `nrouter_optimize` as
  `"balanced"` (org default, all price bands, no ceiling), `"quality"` (small
  cost weight, all price bands), or `"cost"`. For cost mode, add `nrouter_optimize = "cost"` and
  `nrouter_cost_band = "low"` (or `"mid"`, the default, or `"high"`) to the
  request body list. The band caps each model's blended list rate
  `(3 * input + 1 * output) / 4` per 1M tokens: `low` under $1, `mid` under $7
  (low included), `high` every band. `nrouter_cost_band` on a Direct model or
  under `"quality"` or `"balanced"` is refused with `400 invalid_request`; a
  band with no eligible model is refused with `400 cost_band_unsatisfiable`
  before any spend.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [API reference](https://nrouter.ai/docs/api-reference) — the wire
  contract every SDK here implements.

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/quickstart.R) — demonstrates R client initialization, chat completions, streaming, and metadata inspection.
- [Demo Documentation](demo/README.md) — R execution instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
