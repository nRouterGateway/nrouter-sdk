# nRouter SDK (Java)

SDK for the [nRouter](https://nrouter.ai) LLM gateway — one API key for models across six provider clouds (Alibaba US, OpenAI, AWS Bedrock, Azure Foundry, Google Vertex AI, Anthropic). A thin factory
around the official `openai-java` client — same API surface, pre-configured for nRouter.

## Install

```xml
<dependency>
    <groupId>ai.nrouter</groupId>
    <artifactId>nrouter-sdk</artifactId>
    <version>3.1.9</version>
</dependency>
```

## TypeSafe Jev System One

[`demo/JevSystemOneExample.java`](demo/JevSystemOneExample.java) sends a typed
decision request to `POST /v1/decisions` (`typesafe/jev`) and prints the
keyed `noul`, `choice`, and `rubric` answers plus nRouter metadata. See the
cross-SDK [`JEV Examples`](../../examples/README.md) index for prerequisites
and feature limits.

## Authentication & Setup

The SDK automatically reads your API key from the `NROUTER_API_KEY` environment variable:

```bash
export NROUTER_API_KEY="sk-nrouter-your-api-key-here"
```

## Usage

```java
import ai.nrouter.sdk.NRouter;
import com.openai.client.OpenAIClient;
import com.openai.models.chat.completions.ChatCompletion;
import com.openai.models.chat.completions.ChatCompletionCreateParams;
import com.openai.models.ChatCompletionMessageParam;
import com.openai.models.ChatCompletionUserMessageParam;

OpenAIClient client = NRouter.create(); // reads NROUTER_API_KEY from env

ChatCompletion response = client.chat().completions().create(
        ChatCompletionCreateParams.builder()
                .model("gpt-5.4-mini")
                .addMessage(ChatCompletionMessageParam.ofUser(
                        ChatCompletionUserMessageParam.builder()
                                .content("Hello!")
                                .build()
                ))
                .build()
);
System.out.println(response.choices().get(0).message().content());
```

`NRouter.create()` returns a real `OpenAIClient`, so the resources nRouter
serves are called exactly as you would call them against OpenAI.

> ⚠️ **`OpenAIClient` compiles against a larger API than nRouter serves, and the
> model is what decides whether a compiling call reaches anything.**
> `openai-java` posts `client.chat().completions()` to `/v1/chat/completions`,
> and neither Anthropic nor AWS Bedrock declares a chat-completions path — they
> serve `/v1/messages` — so the call is a **404 from the gateway**, not a
> translation. That is why the snippet above names an OpenAI-wire model rather
> than a Claude alias. The 404 body is
> `{"error":{"type":"gateway_error","message":"<model> is not available on <route>"}}`;
> there is no `code` field to branch on, so match on the status and the route.
>
> **Use the native `NRouterHttpClient.messages(...)`, below, for any Anthropic
> or AWS Bedrock model.** `client.chat().completions()` is right for a model whose
> provider serves that route — OpenAI, Azure OpenAI, Azure AI Foundry, Vertex
> AI, Alibaba DashScope. `/v1/responses` is narrower still: OpenAI and Azure
> only. `client.completions()` (legacy `/v1/completions`) is narrower again:
> OpenAI only. And `embeddings()`, `images()` and `audio()` are mounted but
> served on the **OpenAI cloud only** — a Vertex or DashScope alias 404s there
> even though the chat call with the same alias works.
>
> Resolve it per model rather than by name — an alias does not have to spell its
> provider. Every entry `GET /v1/models` returns carries an
> `nrouter_endpoints` array naming the routes that alias answers on (for a
> Claude alias, `["/v1/messages", "/v1/messages/count_tokens"]`). Read it from
> `client.models().list()` and pick the call that matches, rather than inferring
> a wire from the id. An **empty** array is a real answer, not a gap: a Bedrock
> alias outside the Anthropic family serves no text wire at all, so no
> `openai-java` resource — and no `messages(...)` call either — will reach it.
>
> Resources nRouter mounts no route for at all — `files()`, `fineTuning()`,
> `batches()`, `beta()`, `vectorStores()`, `uploads()`, `containers()`,
> `conversations()`, `webhooks()`, `moderations()`, image edits — type-check and
> 404. `spec/nrouter-sdk-spec.json` is the served list.

### Per-request guardrails

`NRouter.buildExtraBody(promptTemplateId, promptVariables, guardrailIds, cache)`
maps `guardrailIds` onto `nrouter_guardrails`: up to **8** distinct guardrail
ids or names your organization owns. They are **ADD-ONLY** — they run in
addition to the guardrails assigned to the key, team or organization and never
remove or relax one. A blank or repeated entry, or more than 8, throws
`IllegalArgumentException` before anything is sent; an id or name your
organization does not own is refused by the gateway with
`400 guardrail_not_found`.

```java
import com.openai.core.JsonValue;

ChatCompletionCreateParams.Builder params = ChatCompletionCreateParams.builder()
        .model("gpt-5.4-mini")
        .addUserMessage("Summarize this ticket.");
NRouter.buildExtraBody(null, null, java.util.List.of("pii-redact"), null)
        .forEach((field, value) -> params.putAdditionalBodyProperty(field, JsonValue.from(value)));
ChatCompletion response = client.chat().completions().create(params.build());
```

### Native response metadata and typed errors

Use the additive Java 11 client when you need nRouter response headers or
gateway-specific error classification:

```java
import ai.nrouter.sdk.NRouterHttpClient;
import ai.nrouter.sdk.NRouterHttpResponse;
import java.util.Map;

NRouterHttpClient client = NRouter.httpClient(System.getenv("NROUTER_API_KEY"));
NRouterHttpResponse response = client.messages(Map.of(
        "model", "claude-haiku-5-5",
        "max_tokens", 64,
        "messages", java.util.List.of(Map.of("role", "user", "content", "Hello!"))
));

System.out.println(response.meta().requestId());
System.out.println(response.meta().host());          // x-nr-host: serving provider host
System.out.println(response.meta().guardrails());    // x-nr-guardrails: pre-call guardrail posture
System.out.println(response.meta().fundingSource()); // x-nr-funding-source: allowance|credits|promo|hack|byok
System.out.println(response.meta().potFallback());   // x-nr-pot-fallback (only on consented pot-to-paid fallback)
if (response.meta().isPriced()) {
    System.out.println(response.meta().cost());
}
```

`NRouterException` classifies the canonical gateway errors and preserves the
HTTP status plus the same response metadata. A missing cost header remains
unknown—it is never converted to zero.

```java
try {
    client.messages(body);
} catch (NRouterException e) {
    switch (e.kind()) {
        case GUARDRAIL_BLOCKED:
            // a rule denied it — changing the request is the fix
            break;
        case CREDIT:
            // out of credits — topping up is the fix
            break;
        case RATE_LIMIT:
            // e.limitSource() names WHICH ceiling. It is null when the gateway
            // could not attribute the refusal, and this SDK does not guess: sending a
            // customer to raise the wrong limit is worse than saying nothing.
            if (e.isRetryable()) retryLater();
            break;
        default:
            break;
    }
}
```

| Kind | Code(s) | HTTP |
|---|---|---|
| `NRouterException.Kind.REQUEST` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `payload_too_large`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `NRouterException.Kind.GUARDRAIL_BLOCKED` | `guardrail_blocked` | 400 |
| `NRouterException.Kind.AUTHENTICATION` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `NRouterException.Kind.CREDIT` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `NRouterException.Kind.BUDGET_EXCEEDED` | `budget_exceeded` | 402 |
| `NRouterException.Kind.NOT_FOUND` | `model_not_found` | 404 |
| `NRouterException.Kind.RATE_LIMIT` | `rate_limit_exceeded`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded`, `repeated_failed_request` | 429 |
| `NRouterException.Kind.SERVICE` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `NRouterException.Kind.REGION_UNAVAILABLE` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `NRouterException.Kind.OTHER` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `NRouterException.Kind.TRANSPORT` | never reached the gateway | — |

`isRetryable()` is true only for `RATE_LIMIT`, `SERVICE` and `TRANSPORT` (never for HTTP `408` / `waf_body_read_timeout`, HTTP `504` / `timeout`, or `body_too_large`). Every
other case names something permanent, where a retry burns quota and cannot
change the answer.

The native client covers every operation in the canonical gateway spec:

| Capability | Named Java helpers |
|---|---|
| Text | `chatCompletions`, `completions`, `messages`, `responses`, `countTokens` |
| Decisions | `decisions` (`POST /v1/decisions`) |
| Discovery | `models`, `model` |
| Image and embeddings | `imagesGenerations`, `embeddings` |
| Audio | `audioSpeech` (`POST /v1/audio/speech`), `audioTranscriptions`, `audioTranslations` |
| Video | `createVideo` (`POST /v1/videos`), `retrieveVideo`, `downloadVideoContent` |
| Incremental SSE | `chatCompletionsStream`, `completionsStream`, `messagesStream`, `responsesStream` |

Audio uploads use multipart bodies and reject CR/LF header injection in field
names and filenames. Speech and video downloads return `NRouterBinaryResponse`
so bytes are never coerced through JSON or text. A malformed JSON success keeps
its status and `x-nr-*` metadata and warns that the request may have been billed.

## Features & Capabilities

- **Key Validation & Base URL**: Auto-reads `NROUTER_API_KEY`, enforces `sk-nrouter-` prefix, defaults to `https://api.nrouter.ai/v1`.
- **Client-Side Memory**: `NRouterMemory` provides in-memory turn management that ensures safe conversation history formatting and prevents tenancy header leaks.
- **Prompt Templates & Variables**: `NRouter.promptTemplate(templateId, variables)` and `NRouter.promptVariables(variables)` build canonical wire payloads for nRouter prompt templates.
- **Sampling Controls**: `NRouter.buildSamplingParams(...)` enforces gateway sampling policies (such as Claude temperature/top_p mutual exclusivity).

### Conversation Memory Example

```java
import ai.nrouter.sdk.NRouterMemory;
import java.util.Map;

NRouterMemory memory = NRouterMemory.createMemory();
memory.add(Map.of("role", "user", "content", "Hello!"));
memory.add(Map.of("role", "assistant", "content", "Hi! How can I help you today?"));

System.out.println("Stored messages: " + memory.messages().size());
```

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Build typed request options via `NRouter.buildExtraBody(NRouter.FeatureOptions.builder().cache(false).build())` to emit `nrouter_cache: false` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `meta.responseCache()` (`x-nr-response-cache`: `"hit"`, `"miss"`, `"bypass"`, or `null`), `meta.responseCacheAge()` (`x-nr-response-cache-age`, seconds on hits), and `meta.isCacheHit()` / `meta.isCacheMiss()` / `meta.isCacheBypass()`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  `response.meta().guardrails()` reads `x-nr-guardrails` against the closed
  `NRouterResponseMeta.GuardrailStatus` tokens (`none`, `monitor`, `redacted`,
  `pass`, `partial`, `blocked`, `unavailable`; `null` means no guardrail claim,
  never `none`). Per-request `guardrails` (`nrouter_guardrails`, up to 8
  org-owned ids or names via `NRouter.FeatureOptions.builder().guardrails(...)`
  and `NRouter.buildExtraBody(...)`) is add-only across all 12 guardrail-bearing
  POST routes.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `withCompress(true)` (`x-nr-compress: on`) or `withCompress(false)`
  (`x-nr-compress: off`; unrecognized values fail closed to `off`) on the four
  text wires, or set `"nrouter_compress": false` on an individual message or
  content block to exclude that part. `response.meta().compression()` (and
  `response.meta().compressionStatus()`) reads `x-nr-compression` against the
  closed `NRouterResponseMeta.CompressionStatus` tokens (`applied`,
  `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — read
  `response.meta().requestId()` (`x-nr-request-id`), `response.meta().latencyMs()`
  (`x-nr-latency-ms`, edge-to-headers ms), `response.meta().traceId()`
  (`x-nr-trace-id`, the gateway's own root trace ID — inbound caller
  `x-nr-trace-id` is never adopted), and `response.meta().cost()` /
  `response.meta().costStatus()` (`x-nr-cost-status`: `"exact"`, `"unpriced"`,
  `"byok"`, or `"pending"` on streams). Configure `withSessionId(...)`
  (`x-nr-session-id`: any string up to 256 bytes; powers the Sessions tab up to
  90 days; never refused, forwarded upstream, echoed, or used as identity),
  `withTags(...)` (`x-nr-tags`) or `FeatureOptions.builder().tags(...)`
  (`nrouter_tags`, up to 16 string pairs), and
  `withTrace(NRouter.TraceLevel.STAGES)` /
  `withTraceStages(NRouter.TraceLevel.OFF)` (`x-nr-trace` /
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
- **Selection strategies on `nrouter/auto`.** Pass `"nrouter_optimize"` as
  `"balanced"` (org default, all price bands, no ceiling), `"quality"` (small
  cost weight, all price bands), or `"cost"` (restricted to the cost-band
  ceiling). For cost mode, add the body
  fields with
  `.putAdditionalBodyProperty("nrouter_optimize", JsonValue.from("cost"))` and
  `.putAdditionalBodyProperty("nrouter_cost_band", JsonValue.from("low"))` (or
  `"mid"`, the default, or `"high"`). The band caps each model's blended list
  rate `(3 * input + 1 * output) / 4` per 1M tokens: `low` under $1, `mid`
  under $7 (low included), `high` every band. `nrouter_cost_band` on a Direct
  model or under `"quality"` or `"balanced"` is refused with `400 invalid_request`;
  a band with no eligible model is refused with `400 cost_band_unsatisfiable`
  before any spend.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [Java quickstart](https://nrouter.ai/docs/sdks/java) and the
  [API reference](https://nrouter.ai/docs/api-reference).

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/QuickstartDemo.java) — demonstrates Java client creation, chat completions, streaming, and metadata inspection.
- [Demo Documentation](demo/README.md) — Maven/Java run instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
