# nRouter SDK for Go

[![Go Reference](https://pkg.go.dev/badge/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3.svg)](https://pkg.go.dev/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/nRouterGateway/nrouter-sdk/blob/main/LICENSE)

One API key for models across six provider clouds — Alibaba US, OpenAI, AWS
Bedrock, Azure Foundry, Google Vertex AI and Anthropic. The gateway serves the
OpenAI wire format and Anthropic's Messages API natively, plus embeddings,
audio, images and video.

**Documentation & Package Reference:** [pkg.go.dev/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3](https://pkg.go.dev/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3)

## Installation

```bash
go get github.com/nRouterGateway/nrouter-sdk/sdks/go/v3@v3.1.9
```

## TypeSafe Jev System One

[`demo/jev_system_one.go`](demo/jev_system_one.go) calls `POST /v1/decisions`
(`CreateDecision`) on `typesafe/jev` and prints the structured answers plus standard
nRouter metadata. See the cross-SDK [`JEV Examples`](../../examples/README.md)
index for prerequisites and feature limits.

## Authentication & Setup

The SDK automatically reads your API key from the `NROUTER_API_KEY` environment variable:

```bash
export NROUTER_API_KEY="sk-nrouter-your-api-key-here"
```

## Usage

```go
package main

import (
	"context"
	"fmt"
	"log"

	nrouter "github.com/nRouterGateway/nrouter-sdk/sdks/go/v3"
)

func main() {
	client, err := nrouter.NewFromEnv() // reads NROUTER_API_KEY
	if err != nil {
		log.Fatal(err)
	}

	res, err := client.ChatCompletions(context.Background(), map[string]any{
		"model": "gpt-5.4-mini",
		"messages": []any{
			map[string]any{"role": "user", "content": "Hello!"},
		},
	})
	if err != nil {
		log.Fatal(err)
	}

	fmt.Println(res.Body["choices"])

	if res.Meta.Cost != nil {
		fmt.Printf("cost $%v (%s)\n", *res.Meta.Cost, res.Meta.CostStatus)
	} else if res.Meta.CostStatus == "byok" {
		fmt.Println("cost byok (billed by your provider)")
	} else {
		// Unpriced is NOT free — it is unknown. Never render it as 0.
		fmt.Printf("unpriced (%s)\n", res.Meta.CostStatus)
	}
}
```

## Why not just point the OpenAI Go SDK at the gateway

You can, and [`demo/quickstart.go`](demo/quickstart.go) shows exactly that — it
keeps working and stays supported. The vendor client owns its own transport and
discards the raw response, so the `x-nr-*` metadata is out of reach without
`.WithRawResponse()` plumbing at every call site. This SDK exists for the
metadata: cost, tokens, cache outcome and limit source come back beside every
response, and the gateway's published error codes arrive as typed values.

## Response metadata

`Response.Meta` exposes the gateway's `x-nr-*` headers as typed fields. The
authoritative header set is
[`spec/gateway-response-headers.json`](../../spec/gateway-response-headers.json),
derived from the gateway and held against this SDK by
`conformance/check_conformance.py`; the table below documents what a nil MEANS
per field, which is the part the spec cannot carry. Every numeric
field is a pointer, deliberately:

| Field | Header | Nil means |
|---|---|---|
| `RequestID` | `x-nr-request-id` | — (always present) |
| `LatencyMs` | `x-nr-latency-ms` | the header was absent or unparseable; the edge stamps it on every response, and it is time-to-HEADERS, never time to the last streamed byte |
| `TraceID` | `x-nr-trace-id` | no valid trace existed for this request (gateway emits its own root trace ID and never adopts an inbound caller `x-nr-trace-id`) |
| `Cost` | `x-nr-request-cost` | **unpriced or `byok`, not free** |
| `CostStatus` | `x-nr-cost-status` | `"exact"`, `"unpriced"`, `"byok"`, or `"pending"` (stream) |
| `Model` | `x-nr-model` | the model that served it |
| `Host` | `x-nr-host` | the provider host that served the request (or empty when omitted) |
| `InputTokens` / `OutputTokens` / `TotalTokens` | `x-nr-*-tokens` | not measured |
| `CacheReadTokens` / `CacheWriteTokens` | `x-nr-cache-*-tokens` | zero, so omitted |
| `LimitSource` | `x-nr-limit-source` | the gateway did not say which limit |
| `BudgetWarning` | `x-nr-budget-warning` | no soft budget was crossed (`<scope> soft_budget <spend>/<ceiling>` when one was) |
| `Guardrails` | `x-nr-guardrails` | Closed `GuardrailStatus` posture tokens (`none`, `monitor`, `redacted`, `pass`, `partial`, `blocked`, `unavailable`); empty string means this response makes no guardrail claim — never `none`, which is an explicit token |
| `AuthReason` | `x-nr-auth-reason` | — |
| `ResponseCache` / `ResponseCacheAge` | `x-nr-response-cache`, `x-nr-response-cache-age` | `hit`, `miss`, `bypass`, and age in seconds on hits (empty when the cache did not participate) |
| `FundingSource` | `x-nr-funding-source` | funding source (`allowance`, `credits`, `promo`, `hack`, or `byok`) |
| `PotFallback` | `x-nr-pot-fallback` | no pot-to-paid fallback occurred; set only when a promotional or hackathon model fell back to prepaid credits with organization consent |

`Meta.IsPriced()` is the safe test before billing anything against `Cost`.

## Errors

Every failure is a `*nrouter.Error`. Match the condition, not a string:

```go
res, err := client.ChatCompletions(ctx, body)
switch {
case errors.Is(err, nrouter.ErrRateLimit):
    // e.RetryAfter and e.LimitSource say how long and which limit
case errors.Is(err, nrouter.ErrCredit):
    // top up the balance
case errors.Is(err, nrouter.ErrBudgetExceeded):
    // raise the budget — the OPPOSITE fix; both are 402
case err != nil:
    var e *nrouter.Error
    errors.As(err, &e)
    if e.IsRetryable() {
        // rate limit, service, or transport — nothing else
    }
}
```

`ErrBudgetExceeded` is separate from `ErrCredit` on purpose. Both arrive as 402
and their remedies are opposites; telling a customer whose budget is exhausted
to add money is a wrong answer delivered confidently.

| Condition | Code(s) | HTTP |
|---|---|---|
| `ErrRequest` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `payload_too_large`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `ErrGuardrailBlocked` | `guardrail_blocked` | 400 |
| `ErrAuthentication` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `ErrCredit` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `ErrBudgetExceeded` | `budget_exceeded` | 402 |
| `ErrNotFound` | `model_not_found` | 404 |
| `ErrRateLimit` | `rate_limit_exceeded`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded`, `repeated_failed_request` | 429 |
| `ErrService` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `ErrRegionUnavailable` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `ErrOther` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `ErrTransport` | never reached the gateway | — |

`IsRetryable()` is advisory. In general it returns true for transient rate-limit,
service and transport errors, and for HTTP 425. For `repeated_failed_request`, it
returns false. Correct the request or credential before trying again, and use
`RetryAfter` to see how long the cooldown lasts.

## Streaming

The four text wires have incremental SSE helpers. `Delta` is portable across
OpenAI-shaped chunks and native Anthropic Messages events; `Raw` preserves the
complete provider-native frame for usage and finish metadata. Always inspect
`Err` after iteration, because an output guardrail arrives as an in-band error
after the HTTP status has already been sent:

```go
stream, err := client.MessagesStream(ctx, map[string]any{
	"model": "claude-sonnet-5-5",
	"max_tokens": 256,
	"messages": []any{
		map[string]any{"role": "user", "content": "Hello!"},
	},
})
if err != nil {
	log.Fatal(err)
}
defer stream.Close()

for stream.Next() {
	fmt.Print(stream.Chunk().Delta)
}
if err := stream.Err(); err != nil {
	log.Fatal(err)
}
fmt.Printf("\nrequest %s\n", stream.Meta.RequestID)
```

`ChatCompletionsStream`, `CompletionsStream`, `MessagesStream`, and
`ResponsesStream` copy the request body and force `stream: true`; they never
mutate the caller's map. `Stream` remains the generic escape hatch.

## Binary endpoints

The JSON helpers refuse a non-JSON 2xx rather than handing back an empty body
for a request you were billed for. Use `AudioSpeech` (`/v1/audio/speech`) and
`DownloadVideoContent` (`/v1/videos/{id}/content`), or the generic `Bytes` helper:

```go
audio, err := client.AudioSpeech(ctx, map[string]any{
	"model": "gpt-4o-mini-tts", "voice": "alloy", "input": "Hello",
})
```

## Endpoints

All 16 gateway operations have named buffered helpers: `ChatCompletions`, `Completions`,
`Decisions` (`POST /v1/decisions`), `Embeddings`, `ImagesGenerations`, `Messages`,
`CountTokens`, `Responses`, `Models`, `Model`, `CreateVideo` (`POST /v1/videos`),
`RetrieveVideo`, `DownloadVideoContent`, `AudioSpeech` (`POST /v1/audio/speech`),
`AudioTranscriptions`, and `AudioTranslations`. `Post`, `Get`,
`Bytes`, `Multipart`, and `Stream` remain available as escape hatches.

## Test

```bash
cd sdks/go
gofmt -l .            # expect no output
go vet ./...
go test ./... -race
python3 ../../conformance/check_conformance.py
```

## Per-request routing and guardrail overrides

Four `FeatureOptions` fields reach the gateway's per-request overrides.
`Guardrails` (`nrouter_guardrails`) applies across all 12 guardrail-bearing POST
routes (`/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`,
`/v1/messages/count_tokens`, `/v1/decisions`, `/v1/embeddings`, `/v1/images/generations`,
`/v1/videos`, `/v1/audio/speech`, `/v1/audio/transcriptions`, `/v1/audio/translations`);
`Fallbacks` applies to the four text wires (chat completions, completions, messages,
responses); `Optimize` and `CostBand` apply to `nrouter/auto`, which is served on chat
completions, messages and responses only (legacy completions answers `404`).

| Field | Wire field | Notes |
|---|---|---|
| `Fallbacks []string` | `nrouter_fallbacks` | Up to **4** model names tried in order when the primary cannot be served. **Replaces** your org fallback policy for this one call; the primary stays whatever `model` names. On `nrouter/auto` it replaces the fallbacks nrouter/auto would choose (an empty list = none). |
| `Guardrails []string` | `nrouter_guardrails` | Up to **8** guardrail ids or names your org owns. **ADD-ONLY.** |
| `Optimize string` | `nrouter_optimize` | `nrouter/auto` only: `"balanced"` (org default, all price bands, no ceiling), `"quality"` (zero cost weight, all price bands), or `"cost"` (within `CostBand` ceiling). |
| `CostBand string` | `nrouter_cost_band` | Cost-mode `nrouter/auto` only: `"low"` (blended list rate under $1 / 1M), `"mid"` (under $7, the default) or `"high"` (every band). Any other value is refused locally; sent on a Direct model or under `"quality"` or `"balanced"` is refused with `400 invalid_request`, and a band with no eligible model is refused with `cost_band_unsatisfiable` before any spend. |

```go
extra, err := nrouter.BuildExtraBody(nrouter.FeatureOptions{
    Fallbacks:  []string{"gpt-5.4-mini"},
    Guardrails: []string{"pii-strict"},
})
```

`Guardrails` is add-only by design: the listed guardrails run **in addition to**
the ones assigned to your key, team or organization and to the platform
moderation floor. A request can never remove, relax or replace one. A name your
organization does not own is refused with `guardrail_not_found` rather than
ignored — a silently dropped guardrail is a request you believe was inspected
and was not. A fallback target your key cannot route is refused with
`fallback_not_allowed`. Both refusals happen before any provider call, so
nothing is reserved and nothing is spent; this SDK refuses an over-long slice
locally so you do not pay a round trip to learn the ceiling.

A nil or empty slice means *no selection* and is omitted rather than sent.

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Pass `Cache: &noCache` (with `noCache := false`) to `BuildExtraBody(FeatureOptions{...})` to emit `nrouter_cache: false` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `meta.ResponseCache` (`"hit"`, `"miss"`, `"bypass"`, or `""`), `meta.ResponseCacheAge` (`x-nr-response-cache-age`, seconds on hits), and `meta.IsCacheHit()` / `meta.IsCacheMiss()` / `meta.IsCacheBypass()`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `WithCompress("on")` or `WithCompress("off")` (sent via `x-nr-compress`;
  unrecognized values fail closed to `"off"`) on the four text wires, or set
  `"nrouter_compress": false` on an individual message or content block to
  exclude that part. `res.Meta.Compression` (and `ParseCompressionStatus`) reads
  `x-nr-compression` against the closed `CompressionStatus` tokens (`applied`,
  `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — cost and usage
  on billable calls (`x-nr-request-id`, `x-nr-latency-ms`, `x-nr-trace-id`,
  `x-nr-cost-status`). Configure `WithSessionID(...)` (`x-nr-session-id`: any
  string up to 256 bytes; powers Sessions tab up to 90 days; never refused,
  forwarded upstream, echoed, or used as identity), `WithTags(...)` (`x-nr-tags`)
  or `FeatureOptions{Tags: ...}` (`nrouter_tags`, up to 16 string pairs), and
  `WithTrace(nrouter.TraceLevelStages)` / `WithTraceStages(nrouter.TraceLevelOff)`
  (`x-nr-trace` / `x-nr-trace-stages`: `"off"`, `"stages"`, or `"verbose"`; may
  lower, never raise, the org trace level). Free routes are genuinely free and
  carry no `x-nr-request-cost`: `/v1/messages/count_tokens`, and video polling
  and content retrieval.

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
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [Go quickstart](https://nrouter.ai/docs/sdks/go) and the
  [API reference](https://nrouter.ai/docs/api-reference).

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/quickstart.go) — demonstrates Go client creation, streaming, and error handling.
- [Demo Documentation](demo/README.md) — run instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
