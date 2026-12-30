# nRouter SDK for Dart & Flutter

One API key for models across six provider clouds. One dependency (`http`), so
the same code runs on Flutter mobile, desktop, **web**, and the plain Dart VM.

## Installation

Add `nrouter` to your `pubspec.yaml`:

```bash
dart pub add nrouter
# or for Flutter:
flutter pub add nrouter
```

Or specify directly in `pubspec.yaml`:

```yaml
dependencies:
  nrouter: ^3.1.9
```

For development from a local repository checkout:

```yaml
dependencies:
  nrouter:
    path: ../nrouter-sdk/sdks/dart
```

## TypeSafe Jev System One

[`demo/jev_system_one.dart`](demo/jev_system_one.dart) sends a typed decision
request to `POST /v1/decisions` (`typesafe/jev`) and prints the keyed
`noul`, `choice`, and `rubric` answers plus nRouter metadata. See the cross-SDK
[`JEV Examples`](../../examples/README.md) index for prerequisites and
feature limits.

## Authentication & Setup

Pass your API key to the `NRouter` constructor:

```dart
final client = NRouter(apiKey: 'sk-nrouter-your-api-key-here');
```

> **Why explicit apiKey is required:** `Platform.environment` requires `dart:io`, which does not exist in Flutter web builds (and is empty on mobile). For Flutter apps, mint a short-lived key on your backend and pass it to the constructor. In plain Dart VM CLI tools, you can pass `Platform.environment['NROUTER_API_KEY']!`.

## Use it

```dart
import 'package:nrouter/nrouter.dart';

final client = NRouter(apiKey: myKey);

final result = await client.chatCompletions({
  'model': 'gpt-5.4-mini',
  'messages': [{'role': 'user', 'content': 'Hello!'}],
});

print(result.body['choices']);
client.close();
```

## Streaming

The four text-generation wires expose cold, cancellable SSE streams. The SDK
sets `stream: true`, accepts OpenAI `[DONE]` and native Anthropic
`message_stop` terminators, and turns in-band gateway errors into the same
typed exceptions as buffered calls.

```dart
await for (final chunk in client.messagesStream({
  'model': 'claude-haiku-5-5',
  'max_tokens': 64,
  'messages': [{'role': 'user', 'content': 'Hello!'}],
})) {
  print(chunk.delta);
}
```

Available helpers are `chatCompletionsStream`, `completionsStream`,
`messagesStream`, and `responsesStream`; `stream(path, body)` is the generic
escape hatch. Cancelling the subscription stops consuming the underlying HTTP
response.

Streaming metadata is captured from the opening response headers. The final
request cost is normally unknown there because the headers are sent before
generation completes; `cost` therefore remains `null`, never a misleading
zero.

## Why there is no environment fallback

The server-side nRouter SDKs read `NROUTER_API_KEY`. This one deliberately does
not: `Platform.environment` requires `dart:io`, which **does not exist in a
Flutter web build**, and on mobile it is empty anyway. A fallback that quietly
resolves to nothing is worse than no fallback, so `apiKey` is required.

## Do not ship a key in the app

Anything compiled into a Flutter bundle is readable by anyone who downloads it —
and on web it is served in plain text. **A shipped key is a published key**, and
an nRouter key spends real credits. Mint a short-lived key on your backend and
pass it here.

## What a call cost

```dart
final meta = result.meta;
print('request ${meta.requestId} | model ${meta.model}');

// Branch on the status, never on `cost` being null-ish. An unpriced model
// reports cost == null, and rendering that as $0 reports a free request —
// which no enabled model is.
print(meta.isPriced ? 'cost \$${meta.cost}' : 'cost unpriced');
```

`NRouterResponseMeta` carries every `x-nr-*` header the gateway emits, named
in Dart lowerCamelCase — `x-nr-request-cost` becomes `cost`, `x-nr-host`
becomes `host`, `x-nr-guardrails` becomes `guardrails`,
`x-nr-cache-read-tokens` becomes `cacheReadTokens`, `x-nr-funding-source`
becomes `fundingSource` (`allowance`, `credits`, `promo`, `hack`, or `byok`),
and `x-nr-pot-fallback` becomes `potFallback` (present only when a promotional
or hackathon model falls back to prepaid credits with organization consent). The authoritative set is
[`spec/gateway-response-headers.json`](../../spec/gateway-response-headers.json),
derived from the gateway and held against this SDK by
`conformance/check_conformance.py`. This page does not restate it: a copied
list of a set that grows is a list that goes stale, and under the word "every"
it becomes a false claim of exhaustiveness rather than a stale number.

## Errors

Every refusal is a subclass of the sealed `NRouterError`, chosen from the
gateway's stable `code` — not the HTTP status alone, which cannot separate multiple
`400`, `402` or `429` conditions. Because it is sealed, a `switch` over it is exhaustive and
the analyzer tells you when a new case appears.

```dart
try {
  await client.chatCompletions(body);
} on NRouterGuardrailBlockedError {
  // a rule denied it; changing the request is the fix
} on NRouterCreditError {
  // out of credits; topping up is the fix
} on NRouterRateLimitError catch (e) {
  // e.body?.limitSource names WHICH ceiling. null when the gateway could not
  // attribute the refusal — this SDK does not guess, because sending a
  // customer to raise the wrong limit is worse than saying nothing.
  if (e.isRetryable) await retryLater();
}
```

| Type | Code(s) | HTTP |
|---|---|---|
| `NRouterRequestError` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `payload_too_large`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `NRouterGuardrailBlockedError` | `guardrail_blocked` | 400 |
| `NRouterAuthenticationError` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `NRouterCreditError` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `NRouterBudgetExceededError` | `budget_exceeded` | 402 |
| `NRouterNotFoundError` | `model_not_found` | 404 |
| `NRouterRateLimitError` | `rate_limit_exceeded`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded`, `repeated_failed_request` | 429 |
| `NRouterServiceError` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `NRouterRegionUnavailableError` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `NRouterOtherError` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `NRouterTransportError` | never reached the gateway | — |

`isRetryable` is true only for rate-limit, service and transport failures (never for HTTP `408` / `waf_body_read_timeout`, HTTP `504` / `timeout`, or `body_too_large`).

## Configuration

```dart
NRouter(
  apiKey: myKey,
  baseUrl: 'https://api-stage.nrouter.ai/v1',
  httpClient: myClient,        // your own http.Client — proxy, retries, mocks
);
```

Pass your own `http.Client` and this SDK will not close it; the one it creates
itself is released by `close()`.

## Endpoints

All 16 gateway operations have named helpers: `chatCompletions`, `completions`,
`decisions` (`POST /v1/decisions`), `embeddings`, `imagesGenerations`, `messages`,
`countTokens`, `responses`, `models`, `model`, `createVideo` (`POST /v1/videos`),
`retrieveVideo`, `downloadVideoContent`, `audioSpeech` (`POST /v1/audio/speech`),
`audioTranscriptions`, and `audioTranslations`. `post`, `get`,
`bytes`, and `multipart` remain available as escape hatches.

**Not JSON:** `audioTranscriptions` and `audioTranslations` send multipart/form-data
(the gateway requires a binary `file` part, so the JSON helpers cannot reach them);
`audioSpeech()` and `downloadVideoContent()` return raw bytes plus metadata;
`bytes(path, body)` remains available for other non-JSON responses. The JSON
helpers refuse a non-JSON response rather than handing back an empty body for a
request you were billed for.

## Build and test

```bash
dart pub get
dart analyze
dart test
```

Publishing: [PUBLISHING.md](PUBLISHING.md).

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Build typed request options via `buildExtraBody(const NRouterFeatureOptions(cache: false))` to emit `nrouter_cache: false` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `result.meta.responseCache` (`x-nr-response-cache`: `'hit'`, `'miss'`, `'bypass'`, or `null`), `result.meta.responseCacheAge` (`x-nr-response-cache-age`, seconds on hits), and `meta.isCacheHit` / `meta.isCacheMiss` / `meta.isCacheBypass`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  `result.meta.guardrails` reads `x-nr-guardrails` against the closed
  `GuardrailStatus` tokens (`none`, `monitor`, `redacted`, `pass`, `partial`,
  `blocked`, `unavailable`; `null` means no guardrail claim, never `none`).
  Pass per-request add-only `nrouter_guardrails` (up to 8 org-owned ids or
  names across all 12 guardrail-bearing POST routes) via
  `buildExtraBody(const NRouterFeatureOptions(guardrails: ['pii-strict']))`.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `compress: 'on'` or `compress: 'off'` (sent via `x-nr-compress`;
  unrecognized values fail closed to `'off'`) on the four text wires, or set
  `"nrouter_compress": false` on an individual message or content block to
  exclude that part. `result.meta.compression` (and `result.meta.compressionStatus`)
  reads `x-nr-compression` against the closed `CompressionStatus` tokens
  (`applied`, `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — read
  `result.meta.requestId` (`x-nr-request-id`), `result.meta.latencyMs`
  (`x-nr-latency-ms`, edge-to-headers ms), `result.meta.traceId`
  (`x-nr-trace-id`, the gateway's own root trace ID — inbound caller
  `x-nr-trace-id` is never adopted), and `result.meta.cost` /
  `result.meta.costStatus` (`x-nr-cost-status`: `'exact'`, `'unpriced'`,
  `'byok'`, or `'pending'` on streams). Pass `sessionId:` (`x-nr-session-id`:
  any string up to 256 bytes; powers the Sessions tab up to 90 days; never
  refused, forwarded upstream, echoed, or used as identity), `tags:`
  (`x-nr-tags`) or `buildExtraBody(const NRouterFeatureOptions(tags: ...))`
  (`nrouter_tags`, up to 16 string pairs), and `trace: TraceLevel.stages` /
  `traceStages: TraceLevel.off` (`x-nr-trace` / `x-nr-trace-stages`: `'off'`,
  `'stages'`, or `'verbose'`; may lower, never raise, the org trace level). Free
  routes carry no `x-nr-request-cost`: `/v1/messages/count_tokens`, and video
  polling and content retrieval.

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
- **Selection strategies on `nrouter/auto`.** Pass `'nrouter_optimize'` as
  `'balanced'` (org default, all price bands, no ceiling), `'quality'` (small
  cost weight, all price bands), or `'cost'` (`'quality' | 'balanced' | 'cost'`). For cost mode, add
  `'nrouter_optimize': 'cost'` and `'nrouter_cost_band': 'low'` (or `'mid'`,
  the default, or `'high'`) to the request body map. The band caps each model's
  blended list rate `(3 * input + 1 * output) / 4` per 1M tokens: `low` under
  $1, `mid` under $7 (low included), `high` every band. `nrouter_cost_band` on
  a Direct model or under `'quality'` or `'balanced'` is refused with
  `400 invalid_request`; a band with no eligible model is refused with
  `400 cost_band_unsatisfiable` before any spend.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [API reference](https://nrouter.ai/docs/api-reference) — the wire
  contract every SDK here implements.

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/quickstart.dart) — demonstrates Dart client initialization, chat completions, streaming, and metadata.
- [Demo Documentation](demo/README.md) — run instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](doc/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
