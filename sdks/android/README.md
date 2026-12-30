# nRouter SDK for Android

One API key for models across six provider clouds, packaged as an AAR.

## Source installation

Android is a source preview, not a Maven Central release. Build the same-version
Kotlin core and Android AAR into your local Maven cache first:

```bash
cd sdks/kotlin && ./gradlew clean check publishToMavenLocal
cd ../android && ./gradlew clean build publishToMavenLocal
```

```kotlin
// app/build.gradle.kts
repositories { mavenLocal() }
dependencies {
    implementation("ai.nrouter:nrouter-sdk-android:3.1.9")
}
```

## TypeSafe Jev System One

[`demo/JevSystemOneDemo.kt`](demo/JevSystemOneDemo.kt) sends the same typed
decision request to `POST /v1/decisions` (`typesafe/jev`) from an Android
coroutine. Pass a short-lived key from your backend. See the cross-SDK
[`JEV Examples`](../../examples/README.md) index for feature limits.

## Authentication & Setup

Pass your API key directly to `NRouterAndroid.create(...)`:

```kotlin
val client = NRouterAndroid.create(context, "sk-nrouter-your-api-key-here")
```

The wire behaviour is the shared [`sdks/kotlin`](../kotlin) artifact — this is
not a second client. Read that README for the response metadata and the error
table; its cold, cancellable streaming helpers also apply here unchanged. This
module adds the Android-specific parts.

## Why this module exists

**`System.getenv` does not work on Android.** It returns `null` for anything an
app did not inherit from a shell, so the core's `NROUTER_API_KEY` fallback
silently resolves to nothing on-device. Code that passes a unit test then throws
on a handset, with an error telling you to set an environment variable that
cannot help. `NRouterAndroid.create()` takes the key from somewhere Android
actually has it, and says so when it cannot.

The module also declares `android.permission.INTERNET` so a consumer cannot ship
an app that builds cleanly and fails every call at runtime, and ships consumer
ProGuard rules so no R8 configuration is needed.

## Use it

```kotlin
import ai.nrouter.sdk.android.NRouterAndroid
import org.json.JSONObject

class ChatViewModel(app: Application) : AndroidViewModel(app) {
    // In production, `key` is one your backend minted — see below.
    private val client = NRouterAndroid.create(app, apiKey = key)

    fun send(prompt: String) = viewModelScope.launch {
        val result = client.chatCompletions(
            JSONObject()
                .put("model", "gpt-5.4-mini")
                .put("messages", listOf(mapOf("role" to "user", "content" to prompt)))
        )
        // The SDK hops to Dispatchers.IO itself — main-thread safe.
        val text = result.body
            .getJSONArray("choices").getJSONObject(0)
            .getJSONObject("message").getString("content")

        // Unpriced is unknown, not free.
        val cost = if (result.meta.isPriced) "$${result.meta.cost}" else "unpriced"
    }
}
```

## Do not ship a customer key in the APK

Anything compiled into an app — `BuildConfig`, a manifest `meta-data` entry, a
string resource — is readable by anyone who downloads it. **A shipped key is a
published key**, and an nRouter key spends real credits.

For a production app, mint a short-lived key on your own backend and pass it to
`create()`. The manifest path exists for internal builds and prototypes:

```xml
<application>
    <meta-data android:name="ai.nrouter.sdk.API_KEY" android:value="sk-nrouter-..." />
</application>
```

```kotlin
NRouterAndroid.create(context)            // falls back to that meta-data
NRouterAndroid.manifestKey(context)       // null when absent — not an error
```

> An `android:value` that looks numeric is coerced by the toolchain and reads
> back as `null`. That is a real way to "set" a key and still get nothing; keys
> start with `sk-nrouter-` so this is unlikely, but it is why `manifestKey`
> returns `null` rather than throwing.

## Endpoints (delegated to Kotlin core)

`NRouterAndroid.create(...)` returns an `ai.nrouter.sdk.NRouter` client with all
16 gateway helpers delegated directly to [`sdks/kotlin`](../kotlin):
`chatCompletions`, `completions`, `decisions` (`POST /v1/decisions`),
`embeddings`, `imagesGenerations`, `messages`, `countTokens`, `responses`,
`models`, `model`, `createVideo` (`POST /v1/videos`), `retrieveVideo`,
`downloadVideoContent`, `audioSpeech` (`POST /v1/audio/speech`),
`audioTranscriptions` (`POST /v1/audio/transcriptions`), and
`audioTranslations` (`POST /v1/audio/translations`).

## Errors

Every response also carries typed `NRouterResponseMeta` (delegated from the shared Kotlin module), including `host` (`x-nr-host`), `guardrails` (`x-nr-guardrails`), `fundingSource` (`x-nr-funding-source`: `allowance`, `credits`, `promo`, `hack`, or `byok`) and `potFallback` (`x-nr-pot-fallback`, present only when a promotional or hackathon model falls back to prepaid credits with organization consent).

Every refusal is a typed subclass of `NRouterError`, chosen from the gateway's
stable `code` — not the HTTP status alone, which cannot separate multiple `400`, `402`
or `429` conditions.

```kotlin
try {
    client.chatCompletions(body)
} catch (e: NRouterError.GuardrailBlocked) {
    // a rule denied it — changing the request is the fix
} catch (e: NRouterError.Credit) {
    // out of credits — topping up is the fix
} catch (e: NRouterError.RateLimit) {
    // e.body?.limitSource names WHICH ceiling. It is null when the gateway
    // could not attribute the refusal, and this SDK does not guess: sending a
    // customer to raise the wrong limit is worse than saying nothing.
    if (e.isRetryable) retryLater()
} catch (e: NRouterError) {
    // Format a user-friendly, UI-safe message for mobile presentation (never leaks keys/tokens)
    val userMsg = NRouterAndroid.formatUserMessage(e)
}
```

| Class | Code(s) | HTTP |
|---|---|---|
| `NRouterError.Request` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `payload_too_large`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `NRouterError.GuardrailBlocked` | `guardrail_blocked` | 400 |
| `NRouterError.Authentication` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `NRouterError.Credit` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `NRouterError.BudgetExceeded` | `budget_exceeded` | 402 |
| `NRouterError.NotFound` | `model_not_found` | 404 |
| `NRouterError.RateLimit` | `rate_limit_exceeded`, `repeated_failed_request`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded` | 429 |
| `NRouterError.Service` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `NRouterError.RegionUnavailable` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `NRouterError.Other` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `NRouterError.Transport` | never reached the gateway | — |

`isRetryable` is true only for `RateLimit`, `Service` and `Transport` (never for HTTP `408` / `waf_body_read_timeout`, HTTP `504` / `timeout`, or `body_too_large`). Every
other case names something permanent, where a retry burns quota and cannot
change the answer.

`NRouterAndroid.formatUserMessage` never suggests retrying a permanent
refusal: a `Request` error with `guardrail_not_found` says that a requested
guardrail was not found in the organization, and one with
`guardrail_misconfigured` (422) says that an administrator must fix a guardrail
rule, rather than "try again".

## Requirements

| | |
|---|---|
| `minSdk` | 21 — OkHttp 4's floor; lower compiles and then fails TLS on-device |
| `compileSdk` | 34 |
| Java | 11 |
| Permission | `INTERNET`, declared by this library |

## Build and test

```bash
export ANDROID_HOME=$HOME/Library/Android/sdk    # or set sdk.dir in local.properties
./gradlew build          # compile + lint + Robolectric tests + AAR
```

The source-distribution contract is in [PUBLISHING.md](PUBLISHING.md).

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Build typed request options via `buildExtraBody(NRouterFeatureOptions(cache = false))` (re-exported from `ai.nrouter.sdk`) to emit `nrouter_cache: false` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `result.meta.responseCache` (`x-nr-response-cache`: `"hit"`, `"miss"`, `"bypass"`, or `null`), `result.meta.responseCacheAge` (`x-nr-response-cache-age`, seconds on hits), and `meta.isCacheHit` / `meta.isCacheMiss` / `meta.isCacheBypass`.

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
  `NRouterAndroid.buildExtraBody(NRouterFeatureOptions(guardrails = listOf("pii-strict")))`,
  and `NRouterAndroid.formatUserMessage(error)` distinguishes
  `guardrails == GuardrailStatus.UNAVAILABLE` on `NRouterError.Service` so mobile
  callers tell users to retry rather than rewrite their prompt.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `x-nr-compress` (`"on"` or `"off"`; unrecognized values fail closed to
  `"off"`) on the four text wires, or set `"nrouter_compress": false` on an
  individual message or content block to exclude that part. `result.meta.compression`
  (and `result.meta.compressionStatus`) reads `x-nr-compression` against the
  closed `CompressionStatus` tokens (`applied`, `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — read
  `result.meta.requestId` (`x-nr-request-id`), `result.meta.latencyMs`
  (`x-nr-latency-ms`, edge-to-headers ms), `result.meta.traceId`
  (`x-nr-trace-id`, the gateway's own root trace ID — inbound caller
  `x-nr-trace-id` is never adopted), and `result.meta.cost` /
  `result.meta.costStatus` (`x-nr-cost-status`: `"exact"`, `"unpriced"`,
  `"byok"`, or `"pending"` on streams). Pass `sessionId` (`x-nr-session-id`:
  any string up to 256 bytes; powers the Sessions tab up to 90 days; never
  refused, forwarded upstream, echoed, or used as identity), `tags`
  (`x-nr-tags`) or `NRouterAndroid.buildExtraBody(NRouterFeatureOptions(tags = ...))`
  (`nrouter_tags`, up to 16 string pairs), and `trace = TraceLevel.STAGES` /
  `traceStages = TraceLevel.OFF` (`x-nr-trace` / `x-nr-trace-stages`: `"off"`,
  `"stages"`, or `"verbose"`; may lower, never raise, the org trace level) to
  `NRouterAndroid.create(...)`, which forwards them to the shared Kotlin core.
  Free routes carry no `x-nr-request-cost`: `/v1/messages/count_tokens`, and
  video polling and content retrieval.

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
- **Selection strategies on `nrouter/auto`.** Pass `"nrouter_optimize"` as
  `"balanced"` (org default, all price bands, no ceiling), `"quality"` (small
  cost weight, all price bands), or `"cost"` (restricted to the cost-band
  ceiling). For cost mode, add
  `.put("nrouter_optimize", "cost")` and `.put("nrouter_cost_band", "low")` (or
  `"mid"`, the default, or `"high"`) to the request `JSONObject`. The band caps
  each model's blended list rate `(3 * input + 1 * output) / 4` per 1M tokens:
  `low` under $1, `mid` under $7 (low included), `high` every band.
  `nrouter_cost_band` on a Direct model or under `"quality"` or `"balanced"` is
  refused with `400 invalid_request`; a band with no eligible model is refused
  with `400 cost_band_unsatisfiable` before any spend.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [API reference](https://nrouter.ai/docs/api-reference) — the wire
  contract every SDK here implements.

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/QuickstartDemo.kt) — demonstrates Android lifecycle initialization, coroutines integration, chat completions, and response metadata extraction.
- [Demo Documentation](demo/README.md) — execution instructions and app setup.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
