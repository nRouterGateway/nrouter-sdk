# nRouter SDK & Code Examples

[![npm](https://img.shields.io/npm/v/%40nrouter_ai%2Fsdk?logo=npm&label=%40nrouter_ai%2Fsdk)](https://www.npmjs.com/package/@nrouter_ai/sdk)
[![PyPI](https://img.shields.io/pypi/v/nrouter-sdk?logo=pypi&logoColor=white&label=nrouter-sdk)](https://pypi.org/project/nrouter-sdk/)
[![Go Reference](https://pkg.go.dev/badge/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3.svg)](https://pkg.go.dev/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3)
[![crates.io](https://img.shields.io/crates/v/nrouter.svg?logo=rust)](https://crates.io/crates/nrouter)
[![R-universe](https://nroutergateway.r-universe.dev/nrouter/badges/version)](https://nroutergateway.r-universe.dev/nrouter)
[![Socket](https://badge.socket.dev/npm/package/@nrouter_ai/sdk/latest)](https://socket.dev/npm/package/@nrouter_ai/sdk)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

The official multi-language SDK library for [nRouter](https://nrouter.ai) — the high-performance, multi-tenant AI inference gateway. One virtual key (`sk-nrouter-*`), zero-markup list pricing, real-time guardrails, and drop-in wire compatibility for OpenAI and Anthropic SDKs across six provider clouds.

[Documentation](https://nrouter.ai/docs) • [Model Catalog & Pricing](https://nrouter.ai/models) • [Dashboard](https://app.nrouter.ai) • [API Reference](https://nrouter.ai/docs/api-reference)

---

## Architecture Overview

```mermaid
flowchart LR
    App["Your App / AI Agent"] -->|"1 Virtual Key (sk-nrouter-*)"| SDK["nRouter SDK / OpenAI Client"]
    SDK -->|"HTTPS / Streaming SSE\napi.nrouter.ai/v1/*"| GW["nRouter Gateway (Rust)"]
    GW <-->|"mTLS 1.3 Inspection\n(Zero DB, Zero Egress)"| Guard["Isolated Content Inspection"]
    GW -->|"nrouter/auto or a named model"| Clouds["Upstream Clouds"]

    subgraph Clouds ["Supported Model Providers"]
        OAI["OpenAI (GPT-4o, o1, o3)"]
        ANT["Anthropic (Claude 3.5 Sonnet / Haiku)"]
        AWS["AWS Bedrock (Claude, Llama 3)"]
        GCP["Google Vertex AI (Gemini 2.0 Flash)"]
        AZ["Azure AI Foundry (Direct Models)"]
        AL["Alibaba DashScope (Qwen 2.5)"]
    end
```

---

## All Ten SDKs Supported

All ten SDKs are officially maintained, tested against the identical gateway wire contract, and share coordinated releases under [Rule #14](https://github.com/nRouterGateway/nrouter-sdk#the-one-rule-that-matters-here) (v3.1.9). Every package manifest, lockfile, documentation, and installation snippet is synchronized.

| SDK | Registry / Distribution | Registry URL | Package |
|---|---|---|---|
| JavaScript / TypeScript | npm | [npmjs.com/package/@nrouter_ai/sdk](https://www.npmjs.com/package/@nrouter_ai/sdk) | `@nrouter_ai/sdk` |
| Python | PyPI | [pypi.org/project/nrouter-sdk](https://pypi.org/project/nrouter-sdk/) | `nrouter-sdk` |
| Java | Maven Central | [central.sonatype.com](https://central.sonatype.com/artifact/ai.nrouter/nrouter-sdk) | `ai.nrouter:nrouter-sdk` |
| Kotlin | Maven Central | [central.sonatype.com](https://central.sonatype.com/artifact/ai.nrouter/nrouter-sdk-kotlin) | `ai.nrouter:nrouter-sdk-kotlin` |
| Android | Maven Central | [central.sonatype.com](https://central.sonatype.com/artifact/ai.nrouter/nrouter-sdk-android) | `ai.nrouter:nrouter-sdk-android` |
| Go | Go Modules (`proxy.golang.org`) | [pkg.go.dev](https://pkg.go.dev/github.com/nRouterGateway/nrouter-sdk/sdks/go/v3) | `github.com/nRouterGateway/nrouter-sdk/sdks/go/v3` |
| Rust | crates.io | [crates.io/crates/nrouter](https://crates.io/crates/nrouter) | `nrouter` |
| Swift | Swift Package Manager | [github.com/nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk) | `nrouter-sdk` |
| Dart / Flutter | pub.dev | [pub.dev/packages/nrouter](https://pub.dev/packages/nrouter) | `nrouter` |
| R | R-universe / CRAN | [nroutergateway.r-universe.dev](https://nroutergateway.r-universe.dev/nrouter) | `nrouter` |

### Model Wire Resolution & Live Catalog

The gateway resolves provider endpoints per wire. Anthropic serves `/v1/messages` only; chat completion wires (`/v1/chat/completions`, `/v1/completions`, `/v1/responses`) serve OpenAI, Azure Foundry, Vertex AI, and Alibaba models (e.g. `gpt-5.4-mini`). Calling a model on an unserved wire returns `404 model_unavailable_on_route`.

The JS/TS SDK's `client.nr.chat()` automatically selects `/v1/messages` for `claude-*` IDs and translates the response back.

Browse available models at [nrouter.ai/api/public/models](https://nrouter.ai/api/public/models).

---

## Why Use the nRouter SDK?

1. **One API Key Across 6 Provider Clouds**: Call OpenAI, Claude, Vertex, Bedrock, and Azure models with unified billing.
2. **Built-in Spend & Observability**: Every response captures latency, model ID, and request cost (`x-nr-request-cost`).
3. **Automated Guardrails**: PII redaction, prompt injection protection, and keyword scanning apply automatically.
4. **Universal Enterprise Features**: Unified conversation memory, Jinja2 prompt variable injection, and RFC 9110 retry-after backoff across all 10 SDKs.

---

## Authentication & Environment Setup

All nRouter SDKs read your virtual API key from the `NROUTER_API_KEY` environment variable.

1. **Get an API Key**: Sign in to [app.nrouter.ai](https://app.nrouter.ai) → **API Keys** → **Create Key**. Virtual keys start with `sk-nrouter-`.
2. **Configure `.env`**:
   ```bash
   NROUTER_API_KEY="sk-nrouter-your-api-key-here"
   NROUTER_BASE_URL="https://api.nrouter.ai/v1"
   ```
3. Pass explicitly in any SDK constructor via `apiKey` / `api_key` or source from `.env`.

---

## Quick Start

### TypeScript / JavaScript
```bash
npm install @nrouter_ai/sdk
```
```typescript
import { nRouter } from "@nrouter_ai/sdk";

const client = new nRouter(); // reads NROUTER_API_KEY from environment
const res = await client.nr.chat({
  model: "claude-sonnet-5-5",
  prompt: "Hello from TypeScript!",
});
console.log(client.nr.text(res));
console.log(`Cost: $${res.meta.cost ?? "unpriced"}`);
```

### Python
```bash
pip install nrouter-sdk
```
```python
from nroutersdk import nRouter

client = nRouter()  # reads NROUTER_API_KEY from env
response = client.chat.completions.create(
    model="gpt-5.4-mini",
    messages=[{"role": "user", "content": "Hello!"}],
)
print(response.choices[0].message.content)
print(f"Cost: ${client.last_response.cost}" if client.last_response.cost else "Cost: unpriced")
```

### Java
```xml
<dependency>
    <groupId>ai.nrouter</groupId>
    <artifactId>nrouter-sdk</artifactId>
    <version>3.1.9</version>
</dependency>
```
```java
import ai.nrouter.sdk.NRouter;
import com.openai.client.OpenAIClient;
import com.openai.models.chat.completions.*;

OpenAIClient client = NRouter.create(); // reads NROUTER_API_KEY
ChatCompletion res = client.chat().completions().create(
    ChatCompletionCreateParams.builder()
        .model("gpt-5.4-mini")
        .addMessage(ChatCompletionMessageParam.ofUser(
            ChatCompletionUserMessageParam.builder().content("Hello!").build()
        ))
        .build()
);
System.out.println(res.choices().get(0).message().content());
```

### Swift
```swift
// Swift Package Manager
.package(url: "https://github.com/nRouterGateway/nrouter-sdk.git", from: "3.1.9")
```
```swift
import NRouter

let client = try NRouter() // reads NROUTER_API_KEY
let res = try await client.chatCompletions([
    "model": "gpt-5.4-mini",
    "messages": [["role": "user", "content": "Hello!"]]
])
print(res.meta.isPriced ? "Cost: $\(res.meta.cost!)" : "Cost: unpriced")
```

### Rust
```toml
# Cargo.toml
[dependencies]
nrouter = "3.1.9"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
```
```rust
use nrouter::http::Client;
use serde_json::json;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let client = Client::from_env()?; // reads NROUTER_API_KEY
    let out = client.chat_completions(&json!({
        "model": "gpt-5.4-mini",
        "messages": [{"role": "user", "content": "Hello from Rust!"}]
    })).await?;
    println!("Response: {:?}", out.body);
    Ok(())
}
```

### Dart / Flutter
```yaml
# pubspec.yaml
dependencies:
  nrouter: ^3.1.9
```
```dart
import 'package:nrouter/nrouter.dart';

final client = NRouter(apiKey: 'sk-nrouter-...');
final result = await client.chatCompletions({
  'model': 'gpt-5.4-mini',
  'messages': [{'role': 'user', 'content': 'Hello from Dart!'}],
});
print(result.body['choices']);
client.close();
```

### Kotlin
```kotlin
// build.gradle.kts
repositories { mavenCentral() }
dependencies {
    implementation("ai.nrouter:nrouter-sdk-kotlin:3.1.9")
}
```
```kotlin
import ai.nrouter.sdk.NRouter
import org.json.JSONObject

val client = NRouter() // reads NROUTER_API_KEY
val res = client.chatCompletions(
    JSONObject()
        .put("model", "gpt-5.4-mini")
        .put("messages", listOf(mapOf("role" to "user", "content" to "Hello from Kotlin!")))
)
println("Cost: ${res.meta.cost?.let { "$$it" } ?: "unpriced"}")
```

### Android
```kotlin
// app/build.gradle.kts
repositories { mavenCentral() }
dependencies {
    implementation("ai.nrouter:nrouter-sdk-android:3.1.9")
}
```

### Any Other Language (OpenAI SDK Compatible)
```typescript
import OpenAI from "openai";
const client = new OpenAI({
  apiKey: process.env.NROUTER_API_KEY,
  baseURL: "https://api.nrouter.ai/v1",
});
```

---

## Verification & Conformance

Verify all SDKs against the spec contract and parity checks:
```bash
python3 conformance/check_conformance.py   # verify SDK conformance against spec
python3 scripts/check_sdk_parity.py        # playbooks and manifests parity
scripts/test-all.sh                        # run all test lanes
```


---

## Supported Endpoints

All endpoints are served by the nRouter gateway at `https://api.nrouter.ai/v1`, which
routes to the upstream providers. You never call a provider directly and you never need a
provider key. This table is derived from `spec/nrouter-sdk-spec.json` › `supported_endpoints`
(Rule #14) — edit the spec first, this table second.

| Endpoint | SDK Method | nRouter Features |
|----------|-----------|---------------|
| `POST /v1/chat/completions` | `chat.completions.create()` | Guardrails + Prompts + A/B Testing + Credits + Response cache + Prompt compression |
| `POST /v1/completions` | `completions.create()` | Guardrails + Credits + Response cache + Prompt compression |
| `POST /v1/decisions` | `decisions.create()` | Guardrails + Credits (structured `noul`/`choice`/`rubric` decisions) |
| `POST /v1/embeddings` | `embeddings.create()` | Guardrails + Credits |
| `POST /v1/images/generations` | `images.generate()` | Guardrails + Credits |
| `POST /v1/audio/speech` | `audio.speech.create()` | Guardrails + Credits (text to speech) |
| `POST /v1/audio/transcriptions` | `audio.transcriptions.create()` | Guardrails + Credits (speech to text) |
| `POST /v1/audio/translations` | `audio.translations.create()` | Guardrails + Credits |
| `POST /v1/messages` | `messages.create()` | Anthropic Messages wire; Guardrails + Prompts + A/B Testing + Credits + Response cache + Prompt compression |
| `POST /v1/messages/count_tokens` | `messages.count_tokens()` | Guardrails + Count before spending (free) |
| `POST /v1/responses` | `responses.create()` | OpenAI Responses wire; Guardrails + Prompts + A/B Testing + Credits + Response cache + Prompt compression |
| `POST /v1/videos` | `videos.create()` | Guardrails + Start a video job (billed) |
| `GET /v1/videos/{id}` | `videos.retrieve()` | Poll job status (free) |
| `GET /v1/videos/{id}/content` | `videos.download_content()` | Download the video (free) |
| `GET /v1/models` | `models.list()` | Tenant-filtered model list |
| `GET /v1/models/{model_id}` | `models.retrieve()` | Retrieve one model |

The method column is the spec's canonical name; each language spells it in its own idiom (see that SDK's README).

### Per-request options

Also from the spec (`request_headers`, `extra_body_fields`). `nrouter_host` applies to JSON wires (and the `x-nr-host` request header applies across wires), and `nrouter_guardrails` applies to all 12 guardrail-bearing POST routes (`/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`, `/v1/messages/count_tokens`, `/v1/decisions`, `/v1/embeddings`, `/v1/images/generations`, `/v1/videos`, `/v1/audio/speech`, `/v1/audio/transcriptions`, and `/v1/audio/translations`). The remaining text-routing fields (`nrouter_cache`, `nrouter_fallbacks`, `nrouter_web_search`, `nrouter_prompt_*`) apply to the four text wires; `nrouter_optimize` and `nrouter_cost_band` apply to `nrouter/auto`, which is served on `/v1/chat/completions`, `/v1/messages` and `/v1/responses` only (`/v1/completions` answers `404`).

| Option | Where | What it does |
|---|---|---|
| `nrouter_cache` | body, boolean, default `true` | Use the tenant-isolated response cache for buffered text requests. `false` forces a provider call; streams are never cached |
| `nrouter_fallbacks` | body, up to 4 model names | Per-request fallback chain, tried in order. Replaces the organization's fallback policy for this call. On `nrouter/auto` it replaces the fallbacks nrouter/auto would choose (`[]` = none). An invalid or out-of-band target is refused with `400 fallback_not_allowed` |
| `nrouter_optimize` | body, `"quality"`, `"balanced"`, or `"cost"` | `nrouter/auto` only: the selection strategy for this one request (`"balanced"` by default across all price bands with no ceiling, `"quality"` with zero cost weight across all price bands, or `"cost"` restricted to the `nrouter_cost_band` ceiling; all three score every eligible model with one formula), overriding the organization's Router Settings strategy. Any other value, or the field on another model, is refused with `400 invalid_request` |
| `nrouter_cost_band` | body, `"low"`, `"mid"`, or `"high"`, default `"mid"` | Cost-mode `nrouter/auto` only: sets a ceiling on each model's blended list rate `(3 * input + 1 * output) / 4` per 1M tokens: `"low"` admits models under `$1`, `"mid"` (the default) models under `$7` including the low band, and `"high"` every band including `$7+`. Sent on a Direct model, with an invalid value, or under `"quality"` or `"balanced"` returns `400 invalid_request`; zero eligible models in the band returns `400 cost_band_unsatisfiable` (`$0` spent) |
| `nrouter_guardrails` | body, up to 8 ids or names | Guardrails to run in addition to the assigned ones; it can never remove one. An unknown id is refused with `400 guardrail_not_found` |
| `nrouter_host` | body, a lowercase host key, e.g. `"azure"`, `"bedrock"`, `"vertex"`, `"openai"`, `"anthropic"`, `"deepinfra"` (an open set; nrouter.ai/models lists each model's hosts) | Pin the host that serves this request. Price is per host: the call is charged the pinned host's list price, and a pinned host that is down fails the call (no move to another host). A per-request pin takes precedence over the organization's BYOK `host_priority` and over a `prefer` key default host; on an `only` key a pin naming another host returns `403 host_not_allowed_for_key`. Unknown host returns `400 invalid_request`; a host that does not serve the model returns `404 model_not_found`; not accepted with `nrouter/auto` |
| `nrouter_prompt_template_id` / `nrouter_prompt_version_id` / `nrouter_prompt_variables` | body | Select a prompt template (optionally pinned to a specific version UUID) and supply its variables |
| `nrouter_web_search` | body, boolean | Enable or disable built-in web search grounding for supported text requests (respects organization web-search policy and pot eligibility) |
| `nrouter_tags` | body, object (up to 16 string pairs, key `<= 64B`, value `<= 256B`) | Custom spend tags merged with `x-nr-tags` and string `metadata` entries (explicit tags win); stripped before provider egress and relayed to spend records |
| `x-nr-host` | request header | Same host pin as `nrouter_host`, available on every wire (the two must agree when both are sent). The response header of the same name reports the host that served the call |
| `x-nr-tags` | request header | Custom spend tags, `key=value,key2=value2` |
| `x-nr-compress` | request header | `on` / `off` (also `true`/`1` and `false`/`0`) on the four text wires; absent follows org and virtual-key policy, and any unrecognized value fails closed to `off` (HTTP 200 with `x-nr-compression: off`). The outcome comes back in `x-nr-compression` |
| `nrouter_compress` | message / content-part object (`false`) | Per-part opt-out inside `messages[]`, `input[]`, or `system[]`: set `"nrouter_compress": false` on a message or content block to exclude it from prompt compression while keeping compression active on other eligible parts (stripped before forwarding upstream) |
| `x-nr-mcp-server` | request header | Target MCP server identifier when routing MCP requests through `/mcp` |
| `x-nr-trace` / `x-nr-trace-stages` | request header | Per-request trace detail cap (`off`, `stages`, `verbose`; `'0'`/`'false'` alias `off`, `'1'`/`'true'` alias `stages`); may lower, never raise, the organization's trace level |
| `x-nr-session-id` | request header | Groups multi-turn conversation or agent-run steps in the dashboard Sessions tab (up to 90 days) and Logs session filter; accepts any string up to 256 bytes, never refused, never forwarded upstream, never echoed on responses, and never used as identity |
| `x-nr-trace-id` | request header | Retained by official SDKs for client-side sub-agent propagation only; the gateway strips and never adopts an inbound caller `x-nr-trace-id` and always emits its own root trace ID on responses |
| `x-nr-client-language` | request header | Set automatically by each official SDK |

### Two ways to ask for a model

Routing is a gateway concern; what you put in `model` chooses the mode:

- **Direct — you choose the model.** Name it in `model`. nRouter never swaps it for another: a concrete model is never re-routed and inherits no hidden fallback. A different model answers only through a fallback you configured yourself — in Router Settings or `nrouter_fallbacks` on the request (up to 4) — and only when the provider fails (`429`, `503`, `529`, connection or first-byte stall). You are charged once, for the model that answered.
- **`nrouter/auto` — nRouter chooses an eligible model for you.** Scores every eligible model with one formula — task suitability from public leaderboard ratings minus a cost weight — under the `balanced` strategy across all price bands with no ceiling (`nrouter_optimize: "balanced"`, default), the `quality` strategy with zero cost weight across all price bands (`nrouter_optimize: "quality"`), or the `cost` strategy restricted to a blended-rate ceiling (`nrouter_optimize: "cost"`, `nrouter_cost_band: "low" | "mid" | "high"`, default `"mid"`). The decision model only assesses the request; it never picks. If it is off, abstains or times out, or your organization turned off Smart model selection, `nrouter/auto` still selects a model. Former Smart Router alias names return `404`. `nrouter_fallbacks` on a request for `nrouter/auto` replaces the fallbacks it would choose.

In both modes you pay 0% markup on the exact list price of the host that served the call — price is per host, so a model served by several hosts can cost a different amount on each, and a call that fails over to another host is charged only the answering host's price. `x-nr-model` always names the concrete model that served the request, `x-nr-host` the host that served it, and `x-nr-routing` indicates `direct` or `fallback:<n>`.

**Key default host.** An API key can carry a default host, set on the dashboard Keys page or through the keys API by an Owner or org admin (a team admin for their own team's keys). Nothing changes in your code; the key decides (spec `key_default_host`):

- `prefer` (the default mode): calls use that host when it serves the model, otherwise another host serves the call at its own list price; if the preferred host fails the call can fail over. Your organization's own provider keys (BYOK) still win, `nrouter/auto` ignores `prefer`, and a per-call `nrouter_host` overrides it.
- `only`: calls stay on that host. A model the host does not serve returns `403 model_not_on_key_host` (the message names the hosts that serve it), a per-call pin naming another host returns `403 host_not_allowed_for_key`, and `nrouter/auto` picks only among models served on that host. Both refusals happen before any provider call and cost `$0`.

```bash
NROUTER_MODEL=gpt-5.4-mini ./run-your-example   # direct: this model, or a fallback you configured
NROUTER_MODEL=nrouter/auto ./run-your-example   # nrouter/auto: nRouter chooses
```

The full semantics are in [`sdks/js/docs/routing.md`](sdks/js/docs/routing.md).

---

## Runnable Demos & Frameworks

Standalone starter scripts and framework integrations in `sdks/*/demo/`:

| Example / Framework | Path | Description |
|---|---|---|
| **E2E TypeScript** | [`sdks/js/demo/demo-e2e-sdk-example/`](sdks/js/demo/demo-e2e-sdk-example/) | Runnable npm consumer with error branching and cost inspection |
| **Voice Agent** | [`sdks/js/demo/voice-agent/`](sdks/js/demo/voice-agent/) | Transcriptions → chat completions → speech cascade |
| **Chat / Stream Agent** | [`sdks/js/demo/chat-agent/`](sdks/js/demo/chat-agent/) | Text wires, streaming SSE, and response cache |
| **Image Agent** | [`sdks/js/demo/image-agent/`](sdks/js/demo/image-agent/) | Image generation and billing |
| **Video Agent** | [`sdks/js/demo/video-agent/`](sdks/js/demo/video-agent/) | Video job creation and retrieval |
| **LangChain** | [`sdks/python/demo/frameworks/langchain.py`](sdks/python/demo/frameworks/langchain.py) | OpenAI-compatible LangChain client |
| **LlamaIndex** | [`sdks/python/demo/frameworks/llamaindex.py`](sdks/python/demo/frameworks/llamaindex.py) | OpenAI-compatible LlamaIndex client |
| **Vercel AI SDK** | [`sdks/js/demo/vercel_ai.ts`](sdks/js/demo/vercel_ai.ts) | `@ai-sdk/openai` integration |
| **CrewAI** | [`sdks/python/demo/frameworks/crewai.py`](sdks/python/demo/frameworks/crewai.py) | `OPENAI_API_BASE` integration |
| **AutoGen** | [`sdks/python/demo/frameworks/autogen.py`](sdks/python/demo/frameworks/autogen.py) | `base_url` config integration |
| **BYOK Inspection** | [`examples/byok_inspection.py`](examples/byok_inspection.py) | Inspecting `x-nr-funding-source`, `x-nr-byok-fallback` (`plan_inactive`, C7 refusals), and typed BYOK errors |

---



## Response Headers

The gateway's public `x-nr-*` response headers, and what each one means. Most
are conditional; `x-nr-request-id` and `x-nr-latency-ms` are the two present on
every response. The
authoritative set is
[`spec/gateway-response-headers.json`](spec/gateway-response-headers.json),
derived from the gateway and held against all ten SDKs by
`conformance/check_conformance.py` — this table describes the headers, and is
not itself the register of which ones exist.

| Header | Type | Description |
|--------|------|-------------|
| `x-nr-request-id` | string | Unique request ID (always present) |
| `x-nr-latency-ms` | integer | Milliseconds from edge arrival until the response headers are ready; time-to-headers, not time to the final streamed event (always present) |
| `x-nr-trace-id` | string | Gateway's own OpenTelemetry root trace ID for this request (inbound caller `x-nr-trace-id` is never adopted); absent when no valid trace exists |
| `x-nr-request-cost` | float | Exact cost in USD at the list price of the host that served the call (`x-nr-host`); absent when the model is unpriced or when funded by an organization's saved provider key (`x-nr-cost-status: byok`) |
| `x-nr-cost-status` | string | `exact`, `unpriced`, or `byok` when cost metadata is available; `pending` on a credit-funded stream, whose final usage chunk carries `usage.cost` on chat, completions and responses |
| `x-nr-model` | string | Concrete catalogue model that served the request (the named model, the fallback that answered, or the model `nrouter/auto` selected) |
| `x-nr-host` | string | Lowercase key of the host that served the request (e.g. `azure`), on every served response including streams and cache hits; the call is charged this host's list price. Absent on a refusal before any provider call and when every attempt failed |
| `x-nr-input-tokens` | integer | Input token count |
| `x-nr-output-tokens` | integer | Output token count |
| `x-nr-total-tokens` | integer | Total token count, including cache tokens |
| `x-nr-cache-read-tokens` | integer | Cache-read tokens; emitted only when nonzero |
| `x-nr-cache-write-tokens` | integer | Cache-write tokens; emitted only when nonzero |
| `x-nr-limit-source` | string | `key`, `plan`, `team`, `user`, `budget`, `plan_window_h8`, `plan_window_day`, `plan_window_week`, `capacity`, `plan_allowance_exhausted`, `plan_required`, `pot_window`, `byok_fair_use`, or `repeated_failure` on 429 and 402 responses |
| `x-nr-budget-warning` | string | A soft budget you configured was crossed by this request, which still served; `<scope> soft_budget <spend>/<ceiling>`, e.g. `org soft_budget 80.00/100.00` |
| `x-nr-guardrails` | string | Pre-call guardrail posture — `none`, `monitor`, `redacted`, `pass`, `partial`, `blocked` or `unavailable`; absent means the response makes no guardrail claim, never `none`, which is an explicit token |
| `x-nr-auth-reason` | string | On a 401, 403, or 503 auth refusal, the gateway's stable reason for refusing the key |
| `x-nr-response-cache` | string | `hit`, `miss`, or `bypass`; absent when the response cache did not participate |
| `x-nr-response-cache-age` | integer | Age of a cache `hit` in seconds |
| `x-nr-funding-source` | string | Which balance or credential paid for this request: the plan's usage allowance, credits, promotional credit (`promo`-labeled models), hackathon credit (`hack`-labeled models), or saved provider key (`allowance`, `credits`, `promo`, `hack`, or `byok`) |
| `x-nr-byok-fallback` | string | Present only when a request covered by a saved provider key fell back to prepaid credits (`x-nr-funding-source: credits`) because credit fallback is enabled and either the BYOK plan is inactive pre-provider (`plan_inactive`) or the saved key attempt failed with a non-billable provider refusal (`credential_rejected`, `permission_denied`, `rate_limited`, `overloaded`, or `connect_refused`). Absent otherwise |
| `x-nr-pot-fallback` | string | Present only when a request for a `promo`- or `hack`-labeled model was charged to prepaid credits because the organization turned on paid fallback in Settings; names why the pot did not fund it (`pot_empty`, `pot_insufficient`, `window_hour`, `window_day`, `window_week`, `window_month`, `platform_day`, `platform_month`, `policy_excluded`, `feature` or `fallbacks_ineligible`). Absent otherwise |
| `x-nr-allowance-reset` | integer | Seconds until the tightest usage-allowance window resets; emitted on 2xx `allowance`-funded responses, allowance-window 429s (`plan_window_h8`, `plan_window_day`, `plan_window_week`; equal to `Retry-After`), and the monthly 402 `plan_allowance_exhausted` |
| `x-nr-routing` | string | Which chain entry answered: `direct` for the first, `fallback:<n>` for the entry n fallbacks deep; absent on cache hits and refusals |
| `x-nr-attempts` | integer | Provider calls made for this request, retries and failovers alike; absent on cache hits and refusals |
| `x-nr-compression` | string | Prompt compression outcome (exact case-sensitive token): `applied`, `not_requested`, `off` or `skipped` |
| `x-nr-intent` | string | Top intent category, when intent routing was requested |
| `x-nr-model-deprecated` | boolean | Present when the served model is deprecated and will be retired |
| `x-nr-deprecation-notice` | string | Notice and successor guidance for a deprecated model |

Official SDKs parse these headers—including `x-nr-model-deprecated` and `x-nr-deprecation-notice`—into typed response metadata (for example `client.last_response` in Python or `res.meta` / `Response.Meta` in the other SDKs); raw HTTP clients read them directly from response headers.

### Continue with paid credits

For a direct Promo model, surface `pot_spend_limit_exceeded` (429) or `insufficient_promo_credit` (402) to the caller with the gateway message. Those refused calls spend $0. The 429 includes the reset wait in `Retry-After`. If the message offers paid fallback, a workspace Owner can top up purchased credits, and an Owner or Org Admin can enable **Paid fallback for promotional models** in **Settings → Privacy**. Retry on a standard virtual key once the workspace is funded and has opted in. A promo-only key cannot use purchased credits. If the message does not offer paid fallback, follow the reason it provides.

On success, show that purchased credits funded the request when `x-nr-funding-source` is `credits` and `x-nr-pot-fallback` is present. For example, `window_day` means the daily promo window was full. Remaining promo credit is still used first when eligible. Inference calls cannot change the workspace’s billing consent. See the [JavaScript](sdks/js/docs/errors.md#continue-with-paid-credits) and [Python](sdks/python/README.md#continue-with-paid-credits) examples.

---

## Error Codes

The gateway classifies refusals into typed error codes:

| Code | HTTP | Exception Class | Description |
|------|------|-----------------|-------------|
| `invalid_request` | 400 | `nRouterRequestError` | Invalid JSON or request shape |
| `guardrail_blocked` | 400 | `nRouterGuardrailBlockedError` | A guardrail denied the request (pre-call) or withheld the response (post-call) |
| `invalid_api_key` | 401 | `nRouterAuthenticationError` | Virtual-key authentication refused; see `x-nr-auth-reason` |
| `insufficient_credits` | 402 | `nRouterCreditError` | Reserve failed; nothing was spent |
| `budget_exceeded` | 402 | `nRouterBudgetExceededError` | A key, user, team, or organization USD spend cap (Block mode) was reached before provider egress (HTTP 402; `x-nr-limit-source: budget`, no `Retry-After`). Nothing was reserved and nothing was spent; raise the budget ceiling or wait for its configured reset period |
| `model_not_found` | 404 | `nRouterNotFoundError` | Model unknown or not visible to this key; a former model alias name is now an unknown model |
| `rate_limit_exceeded` | 429 | `nRouterRateLimitError` | A rate limit was exceeded (RPM, TPM, RPS or RPD), a `Throttle`-mode scoped budget was reached (`x-nr-limit-source: budget`, no `Retry-After`), or an 8-hour/daily/weekly `nrouter/auto` allowance window is used up (`x-nr-limit-source`: `plan_window_h8`, `plan_window_day` or `plan_window_week`; `Retry-After` and `x-nr-allowance-reset` carry the wait in seconds). With extra usage turned on in Billing, allowance overflow is funded from credits instead of refused; see `x-nr-limit-source` |
| `tpm_limit_exceeded` | 429 | `nRouterRateLimitError` | Legacy code superseded by `429 rate_limit_exceeded` (retained in 3.x for compatibility). TPM limit exceeded; see `x-nr-limit-source` |
| `credit_check_failed` | 503 | `nRouterServiceError` | Legacy code superseded by `503 service_unavailable` (retained in 3.x for compatibility). Credit system unavailable |
| `service_unavailable` | 503 | `nRouterServiceError` | A required gateway dependency is unavailable (HTTP 503), or an upstream connect/service failure occurred (HTTP 502) |
| `rate_limit_unavailable` | 503 | `nRouterServiceError` | Rate-limiting or BYOK fair-use metering temporarily unavailable; retry the request |
| `plan_allowance_exhausted` | 402 | `nRouterCreditError` | The plan's monthly usage allowance is used up (HTTP 402; the 8-hour, daily and weekly windows answer 429 `rate_limit_exceeded` instead). It resets at the next billing period (see `x-nr-allowance-reset`); no `Retry-After` is sent. With extra usage turned on in Billing, allowance overflow is funded from credits instead of refused. |
| `plan_required` | 402 | `nRouterCreditError` | An organization's legacy subscription plan usage allowance is paused pending payment. Pay-as-you-go organizations are served `nrouter/auto` and named models from credits and do not receive this code. `promo`- and `hack`-labeled models are funded from their promotional or hackathon credit first (falling back to credits only when the organization has turned on paid fallback, or never held that credit) and never receive this code. |
| `input_too_large` | 400 | `nRouterRequestError` | The input exceeds the served model's context window. Refused before any provider call; nothing was spent |
| `max_output_tokens_too_large` | 400 | `nRouterRequestError` | The requested output ceiling exceeds what the served model allows. It is not clamped for you; lower it |
| `model_denied_by_org` | 403 | `nRouterError` | The requested model, or a model named in `nrouter_fallbacks`, is on the organization's model deny list. A deny always wins over an allow list, and a denied model is also removed from `nrouter/auto` and `promo`/`hack` pot eligibility. Refused before any provider egress; nothing was reserved and nothing was spent |
| `model_denied_by_team` | 403 | `nRouterError` | The requested model, or a model named in `nrouter_fallbacks`, is on the deny list of the team this virtual key belongs to. A deny always wins over an allow list, and a denied model is also removed from `nrouter/auto` and `promo`/`hack` pot eligibility. Refused before any provider egress; nothing was reserved and nothing was spent |
| `model_denied_by_key` | 403 | `nRouterError` | The requested model, or a model named in `nrouter_fallbacks`, is on this virtual key's own model deny list. A deny always wins over an allow list, and a denied model is also removed from `nrouter/auto` and `promo`/`hack` pot eligibility. Refused before any provider egress; nothing was reserved and nothing was spent |
| `model_not_on_key_host` | 403 | `nRouterError` | The key's default host is in `only` mode and does not serve the requested model; the message names the hosts that serve it (on `nrouter/auto`: no eligible model is served on that host). Nothing was spent |
| `host_not_allowed_for_key` | 403 | `nRouterError` | The key's default host is in `only` mode and the request pinned another host (`nrouter_host` / `x-nr-host`). Nothing was spent |
| `fallback_not_allowed` | 400 | `nRouterRequestError` | A model in `nrouter_fallbacks` is not a valid fallback target for this key or falls outside the active `nrouter_cost_band` ceiling; nothing was spent |
| `cost_band_unsatisfiable` | 400 | `nRouterRequestError` | The active `nrouter_cost_band` ceiling on a cost-mode `nrouter/auto` request left zero eligible models; refused before hold (`$0` spent) and never escalated to a higher band |
| `insufficient_promo_credit` | 402 | `nRouterCreditError` | A request for a `promo`-labeled model was refused because the organization's available promotional credit cannot cover the request's hold and prepaid credits could not be used: paid fallback is not turned on in Settings (the message names that remedy), or the prepaid balance cannot cover the hold either. Also returned when nRouter has frozen the organization's promotional credit (paid fallback does not apply). Promotional credit has no cash value and is spent only on `promo`-labeled models. Refused before any provider egress; nothing was reserved and nothing was spent |
| `insufficient_hack_credit` | 402 | `nRouterCreditError` | A request for a `hack`-labeled model was refused because the organization's available hackathon credit cannot cover the request's hold and prepaid credits could not be used: paid fallback is not turned on in Settings (the message names that remedy), or the prepaid balance cannot cover the hold either. Also returned when nRouter has frozen the organization's hackathon credit (paid fallback does not apply). Hackathon credit has no cash value and is spent only on `hack`-labeled models. Refused before any provider egress; nothing was reserved and nothing was spent |
| `pot_spend_limit_exceeded` | 429 | `nRouterRateLimitError` | A `promo`- or `hack`-funded request would take the organization's spend on that pot past one of its windows (set by nRouter; by default hourly none, daily $1, weekly $7, monthly $30; `x-nr-limit-source`: `pot_window`) and prepaid credits could not be used: paid fallback is not turned on in Settings (the message names that remedy), or no prepaid credit balance was available to overflow into. Windows are UTC calendar buckets: the hour, the day, the ISO week starting Monday 00:00 UTC, and the month. The message names the window that refused and when it resets; nothing was reserved and nothing was spent |
| `pot_route_feature_unsupported` | 400 | `nRouterRequestError` | A `promo`- or `hack`-funded request asked for a feature those pots do not fund when no prepaid credit balance is available: web search (`nrouter_web_search`), more than one choice (`n > 1`), or a tool-billed feature, and prepaid credits could not be used (paid fallback is not turned on in Settings, or no prepaid balance). Nothing was reserved and nothing was spent; remove the feature, or turn on paid fallback and hold prepaid credits |
| `guardrail_not_found` | 400 | `nRouterRequestError` | A guardrail in `nrouter_guardrails` is not owned by this organization; refused rather than ignored |
| `guardrail_misconfigured` | 422 | `nRouterRequestError` | A blocking or redacting guardrail rule that applies to this request is misconfigured, so the request is refused before any provider call rather than sent uninspected; nothing was spent. The message names the rule by its id; an organization admin fixes or disables it on the Guardrails page. Not retryable until the rule is fixed |
| `image_input_unsupported` | 400 | `nRouterRequestError` | The request to `nrouter/auto` includes an image, and no model available for automatic routing on this endpoint accepts image input. Remove the image or name a model that accepts images; nothing was spent |
| `byok_plan_required` | 402 | `nRouterCreditError` | An active BYOK subscription is required to use saved provider keys; models paid from prepaid credits are unaffected |
| `card_required` | 402 | `nRouterCreditError` | No card is on file for the organization (BYOK included); add a card in Billing, then retry |
| `byok_fair_use_exceeded` | 429 | `nRouterRateLimitError` | The monthly BYOK token fair-use allowance is reached (`x-nr-limit-source: byok_fair_use`); models paid from prepaid credits keep working |
| `repeated_failed_request` | 429 | `nRouterRateLimitError` | A temporary key-scoped cooldown paused this repeated failing request shape (`x-nr-limit-source: repeated_failure`, `Retry-After` carries seconds); other shapes stay unaffected |
| `byok_credential_rejected` | 401 | `nRouterAuthenticationError` | The saved provider API key was rejected by the upstream provider and credit fallback is disabled |
| `byok_credential_unavailable` | 409 | `nRouterError` | The saved provider API key is unavailable and credit fallback is disabled or cannot cover the request |
| `waf_method_not_allowed` | 405 | `nRouterRequestError` | HTTP method is not allowed on this gateway endpoint; see the `Allow` response header. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_uri_too_long` | 414 | `nRouterRequestError` | Request target exceeds the 4,096-byte URI ceiling. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_malformed_path` | 400 | `nRouterRequestError` | Request path or query contains invalid characters, double slashes, null bytes, CRLF, or path-traversal sequences. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_malformed_headers` | 400 | `nRouterRequestError` | Request header value contains control characters, CRLF, or non-visible ASCII bytes. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_ambiguous_length` | 400 | `nRouterRequestError` | Request carries duplicate, comma-separated, or signed `Content-Length`, `Content-Length` alongside `Transfer-Encoding`, or an unsupported transfer coding. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_headers_too_large` | 431 | `nRouterRequestError` | Request headers exceed 64 headers, 8 KiB for a single header value, or 32 KiB total header bytes. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_unsupported_media_type` | 415 | `nRouterRequestError` | `Content-Type` is missing, duplicated, or not accepted on this route, or `multipart/form-data` lacks a valid RFC 2046 boundary. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_body_too_large` | 413 | `nRouterRequestError` | Request body exceeds the route class ceiling (8 MiB on JSON inference routes, 25 MiB on audio upload routes, 64 KiB on management and unmapped routes). Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_body_too_complex` | 400 | `nRouterRequestError` | JSON request body exceeds structural limits (32 nesting levels, 16,384 entries per container, or 200,000 total values); syntax errors fail post-auth as `400 invalid_request`. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `waf_body_read_timeout` | 408 | `nRouterRequestError` | Request body did not finish arriving within the gateway upload read timeout. Refused at the pre-authentication edge; nothing was reserved and nothing was spent |
| `body_too_large` | 502 | `nRouterError` | Upstream response exceeded the gateway response safety cap; not retryable |
| `company_sign_in_required` | 401 | `nRouterAuthenticationError` | Organization requires active Enterprise SSO sign-in (`x-nr-auth-reason: company_sign_in_required`); nothing was spent |
| `context_ceiling_missing` | 400 | `nRouterRequestError` | Strict context-ceiling enforcement found no catalog context window ceiling for the requested model; nothing was spent |
| `key_blocked` | 401 | `nRouterAuthenticationError` | Virtual key is blocked or revoked (`x-nr-auth-reason: key_blocked`); nothing was spent |
| `key_model_not_allowed` | 403 | `nRouterError` | Virtual key model allowlist excludes the requested model on this inference wire (`x-nr-auth-reason: key_model_not_allowed`); nothing was spent |
| `max_output_tokens_too_small` | 400 | `nRouterRequestError` | Requested output ceiling (`max_tokens` / `max_output_tokens`) is `<= 0` or below the model minimum; nothing was spent |
| `not_found` | 404 | `nRouterError` | Unmounted gateway route, unknown video job id, unknown MCP server, or customer-attributable upstream provider 404 refusal (`nRouterNotFoundError` stays scoped to `model_not_found`); gateway-origin refusals spend nothing |
| `org_web_search_disabled` | 403 | `nRouterError` | Organization policy disables `nrouter_web_search` (`x-nr-auth-reason: org_web_search_disabled`); nothing was spent |
| `payload_too_large` | 413 | `nRouterRequestError` | Multipart or audio upload exceeds the route payload ceiling; nothing was spent |
| `platform_maintenance` | 503 | `nRouterServiceError` | Gateway is in platform maintenance (`x-nr-auth-reason: platform_maintenance`); transient, retry after a delay; nothing was spent |
| `timeout` | 504 | `nRouterError` | Request deadline expired (`504` gateway deadline, `408` upload timeout, or `502` upstream read timeout); never automatically retry `504` on a billed POST |
| `upstream_error` | 502 | `nRouterServiceError` | Upstream provider failure after gateway failover attempts; retry only for safe idempotent operations |
| `model_unavailable_in_region` | 403 | `nRouterRegionUnavailableError` | The requested model is not available from the location of this request. Choose another model, or ask nRouter to review the refusal. Not retryable as sent. Refused before any provider egress; nothing was reserved and nothing was spent. |
| `model_unavailable_for_organization` | 403 | `nRouterRegionUnavailableError` | The requested model is not available for this organization, or is not available at the moment. Choose another model, ask the organization's Owner to check its details, or ask nRouter to review the refusal. Not retryable as sent. Refused before any provider egress; nothing was reserved and nothing was spent. |
| `organization_details_required` | 403 | `nRouterRegionUnavailableError` | The organization's Owner still has to answer the questions about the organization in Settings before this request can be served. Not retryable as sent. Refused before any provider egress; nothing was reserved and nothing was spent. |
| `nrouter_unavailable_in_region` | 403 | `nRouterRegionUnavailableError` | nRouter is not available from the location of this request. The refusal can be reviewed through nRouter's public form. Not retryable as sent. Refused before any provider egress; nothing was reserved and nothing was spent. |

---

## Structure

This is the standalone public `nRouterGateway/nrouter-sdk` repository:

```
nrouter-sdk/
├── README.md                        ← You are here (single reference for all)
├── LANGUAGES.md                     ← every-language guide (any OpenAI-format client)
├── spec/nrouter-sdk-spec.json       ← Source of truth (headers, errors, endpoints, Rule #14)
├── spec/gateway-response-headers.json ← The gateway's emitted x-nr-* header names
├── conformance/                     ← Cross-SDK contract gate (check_conformance.py)
├── scripts/                         ← test-all.sh, security-audit.sh, sast.sh
├── examples/ · notebooks/           ← Standalone samples and the quickstart notebook
├── sdks/
│   ├── python/                      ← Branded SDK → pip install nrouter-sdk (demo/ included)
│   ├── js/                          ← Branded SDK → npm install @nrouter_ai/sdk (demo/ included)
│   ├── java/                        ← Branded SDK → Maven ai.nrouter:nrouter-sdk (demo/ included)
│   ├── kotlin/                      ← Branded SDK → Maven ai.nrouter:nrouter-sdk-kotlin (demo/ included)
│   ├── android/                     ← Branded SDK → Maven ai.nrouter:nrouter-sdk-android (demo/ included)
│   ├── swift/                       ← SwiftPM package from root git tag (demo/ included)
│   ├── rust/                        ← Branded SDK → crates.io nrouter (demo/ included)
│   ├── dart/                        ← Branded SDK → pub.dev nrouter (demo/ included)
│   ├── go/                          ← Branded SDK → tagged Go module (demo/ included)
│   └── r/                           ← Branded SDK → R-universe public preview (demo/ included)
```

## Documentation & Links

- **Documentation**: [nrouter.ai/docs](https://nrouter.ai/docs)
- **API Reference**: [nrouter.ai/docs/api-reference](https://nrouter.ai/docs/api-reference)
- **Live Model Catalog**: [nrouter.ai/models](https://nrouter.ai/models)
- **Pricing**: [nrouter.ai/pricing](https://nrouter.ai/pricing)
- **Dashboard**: [app.nrouter.ai](https://app.nrouter.ai)
- **Routing Guide**: [`sdks/js/docs/routing.md`](sdks/js/docs/routing.md)

---

## Contributing, Security & License

| Document | Purpose |
|---|---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to build and test each SDK. Develop on `development`; `main` only via PR (Rule #20). |
| [SECURITY.md](SECURITY.md) | Report vulnerabilities privately to `security@nrouter.ai`. |
| [SUPPORT.md](SUPPORT.md) | Bug reports and account assistance. |
| [CHANGELOG.md](CHANGELOG.md) | Coordinated release notes for shared version `3.1.9`. |
| [LICENSE](LICENSE) | MIT License. |

