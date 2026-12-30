# nRouter SDK for Rust

One API key for models across six provider clouds.

## TypeSafe Jev System One

[`demo/jev_system_one.rs`](demo/jev_system_one.rs) calls `POST /v1/decisions`
(`create_decision`) on `typesafe/jev` and prints the structured answers plus standard
nRouter metadata. See the cross-SDK [`JEV Examples`](../../examples/README.md)
index for prerequisites and feature limits.

## Installation

Add `nrouter` to your `Cargo.toml`:

```toml
[dependencies]
nrouter = "3.1.9"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
```

Or for development from a local repository checkout:

```toml
[dependencies]
nrouter = { path = "../nrouter-sdk/sdks/rust" }
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
```

## Authentication & Setup

Set your API key in the environment:

```bash
export NROUTER_API_KEY="sk-nrouter-your-api-key-here"
```

## Two entry points, on purpose

**`nrouter::client()`** returns an [`async-openai`] client pointed at the
gateway, so every OpenAI-shaped call you already write keeps working:

```rust
use async_openai::types::chat::{
    ChatCompletionRequestUserMessageArgs, CreateChatCompletionRequestArgs,
};

let client = nrouter::client()?;               // reads NROUTER_API_KEY
let request = CreateChatCompletionRequestArgs::default()
    .model("gpt-5.4-mini")
    .messages(vec![ChatCompletionRequestUserMessageArgs::default()
        .content("Hello!").build()?.into()])
    .build()?;
let response = client.chat().create(request).await?;
```

**`nrouter::http::Client`** is a native client that hands back the `x-nr-*`
metadata. `async-openai` discards the raw response, so per-request cost, token
counts and cache outcome are unreachable through it — that is the whole reason
this second path exists:

Custom gateway URLs must use HTTPS. Plain HTTP is accepted only for
`localhost` or a loopback IP so local development remains possible without
ever sending an API key unencrypted to a remote host.

```rust
use serde_json::json;

let client = nrouter::http::Client::from_env()?;
let out = client.chat_completions(&json!({
    "model": "gpt-5.4-mini",
    "messages": [{"role": "user", "content": "Hello!"}]
})).await?;

// Branch on the status, never on `cost` being None-ish. An unpriced model
// reports cost == None, and rendering that as 0.0 reports a free request —
// which no enabled model is.
match (out.meta.cost, out.meta.cost_status.as_deref()) {
    (Some(usd), _) => println!("cost ${usd}"),
    (None, Some("byok")) => println!("byok (billed by your provider)"),
    (None, status) => println!("unpriced ({status:?})"),
}
```

`ResponseMeta` carries every `x-nr-*` header the gateway emits, named in
snake_case — `x-nr-request-cost` becomes `cost`, `x-nr-host` becomes `host`,
`x-nr-guardrails` becomes `guardrails`,
`x-nr-cache-read-tokens` becomes `cache_read_tokens`, `x-nr-funding-source`
becomes `funding_source` (`allowance`, `credits`, `promo`, `hack`, or `byok`),
and `x-nr-pot-fallback` becomes `pot_fallback` (present only when a promotional
or hackathon model falls back to prepaid credits with organization consent). The authoritative set is
[`spec/gateway-response-headers.json`](../../spec/gateway-response-headers.json),
derived from the gateway and held against this SDK by
`conformance/check_conformance.py`. This page does not restate it: a copied
list of a set that grows is a list that goes stale, and under the word "every"
it becomes a false claim of exhaustiveness rather than a stale number.

## Streaming

The native client incrementally parses SSE on all four text wires. `delta` is
portable across OpenAI and Anthropic frames; `raw` preserves the complete
provider-native JSON. Dropping the stream drops the response body, cancelling
unread generation:

```rust
let mut stream = client.messages_stream(&serde_json::json!({
    "model": "claude-haiku-5-5",
    "max_tokens": 256,
    "messages": [{"role": "user", "content": "Hello!"}]
})).await?;

while let Some(chunk) = stream.next().await? {
    print!("{}", chunk.delta);
}
println!("\nrequest {:?}", stream.meta.request_id);
```

`chat_completions_stream`, `completions_stream`, `messages_stream`, and
`responses_stream` clone the request body and force `stream: true`. An in-band
output-guardrail event returns `NRouterError::GuardrailBlocked`; a bare EOF is
a retryable transport failure, never a clean completion.

## Errors

`NRouterError` variants are chosen from the gateway's stable `code` — not the
HTTP status alone, which cannot separate multiple `400`, `402` or `429` conditions.

```rust
match client.chat_completions(&body).await {
    Err(NRouterError::GuardrailBlocked(b)) => { /* change the request */ }
    Err(NRouterError::Credit(b))           => { /* top up */ }
    Err(e) if e.is_retryable()             => { /* rate limit, service, transport */ }
    Err(e) => return Err(e.into()),
    Ok(out) => { /* ... */ }
}
```

| Variant | Code(s) | HTTP |
|---|---|---|
| `Request` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `payload_too_large`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `GuardrailBlocked` | `guardrail_blocked` | 400 |
| `Authentication` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `Credit` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `BudgetExceeded` | `budget_exceeded` | 402 |
| `NotFound` | `model_not_found` | 404 |
| `RateLimit` | `rate_limit_exceeded`, `repeated_failed_request`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded` | 429 |
| `Service` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `RegionUnavailable` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `Other` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |
| `Transport` | never reached the gateway | — |

`is_retryable()` is true only for `RateLimit`, `Service` and `Transport`. Every
other variant names something permanent, where a retry burns quota and cannot
change the answer.

`ErrorBody::limit_source` names WHICH ceiling refused a 429. It is `None` when
the gateway could not attribute the refusal, and this SDK does not guess —
sending a customer to raise the wrong limit is worse than saying nothing.

## Configuration

```rust
let client = nrouter::http::Client::new("sk-nrouter-...")?
    .with_base_url("https://api-stage.nrouter.ai/v1")
    .with_http_client(my_reqwest_client);      // proxy, timeouts, pooling
```

## Endpoints

All 16 gateway operations have named buffered helpers: `chat_completions`, `completions`,
`decisions` (`POST /v1/decisions`), `embeddings`, `images_generations`, `messages`,
`count_tokens`, `responses`, `models`, `model`, `create_video` (`POST /v1/videos`),
`retrieve_video`, `download_video_content`, `audio_speech` (`POST /v1/audio/speech`),
`audio_transcriptions`, and `audio_translations`. `post`, `get`,
`bytes`, `multipart`, and `stream` remain available as escape hatches.

**Not JSON:** `audio_transcriptions` and `audio_translations` send multipart/form-data
(the gateway requires a binary `file` part, so the JSON helpers cannot reach them);
`audio_speech()` and `download_video_content()` return raw bytes plus metadata;
`bytes(method, path, body)` remains available for other non-JSON responses. The
JSON helpers refuse a non-JSON response rather than handing back an empty body
for a request you were billed for.

## Build and test

```bash
cargo test                                   # unit + integration + doc tests
cargo clippy --all-targets -- -D warnings
```

MSRV 1.88 — the effective floor of the dependency graph (`icu_*` via reqwest's
TLS stack declare 1.88). Derive it rather than trusting this line:

```bash
cargo metadata --format-version 1 --locked \
  | python3 -c "import json,sys;print(max((p['rust_version'] for p in json.load(sys.stdin)['packages'] if p.get('rust_version')), key=lambda v:[int(x) for x in v.split('.')]))"
``` Publishing: [PUBLISHING.md](PUBLISHING.md).

[`async-openai`]: https://crates.io/crates/async-openai

## Response cache

Buffered text requests participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Set `FeatureOptions { cache: Some(false), ..Default::default() }` with `build_extra_body(...)` to emit `nrouter_cache: false` and force upstream provider egress. Streaming calls and non-text routes always bypass. Inspect outcomes via `meta.response_cache` (`x-nr-response-cache`: `"hit"`, `"miss"`, `"bypass"`, or `None`), `meta.response_cache_age` (`x-nr-response-cache-age`, seconds on hits), and `meta.is_cache_hit()` / `meta.is_cache_miss()` / `meta.is_cache_bypass()`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  `out.meta.guardrails` (and `out.meta.guardrail_status()`) reads
  `x-nr-guardrails` against the closed `GuardrailStatus` tokens (`none`,
  `monitor`, `redacted`, `pass`, `partial`, `blocked`, `unavailable`; `None`
  means no guardrail claim, never `none`). Pass per-request add-only
  `nrouter_guardrails` (up to 8 org-owned ids or names across all 12
  guardrail-bearing POST routes) via `FeatureOptions { guardrails: Some(vec!["pii-strict".into()]), ..Default::default() }` and `build_extra_body(...)`.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `.with_compress("on")` or `.with_compress("off")` (sent via
  `x-nr-compress`; unrecognized values fail closed to `"off"`) on the four text
  wires, or set `"nrouter_compress": false` on an individual message or content
  block to exclude that part. `out.meta.compression` (and
  `out.meta.compression_status()`) reads `x-nr-compression` against the closed
  `CompressionStatus` tokens (`applied`, `not_requested`, `off`, `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — read
  `out.meta.request_id` (`x-nr-request-id`), `out.meta.latency_ms`
  (`x-nr-latency-ms`, edge-to-headers ms), `out.meta.trace_id` (`x-nr-trace-id`,
  the gateway's own root trace ID — inbound caller `x-nr-trace-id` is never
  adopted), and `out.meta.cost` / `out.meta.cost_status` (`x-nr-cost-status`:
  `"exact"`, `"unpriced"`, `"byok"`, or `"pending"` on streams). Configure
  `.with_session_id(...)` (`x-nr-session-id`: any string up to 256 bytes; powers
  the Sessions tab up to 90 days; never refused, forwarded upstream, echoed, or
  used as identity), `.with_tags(...)` (`x-nr-tags`) or `FeatureOptions.tags`
  (`nrouter_tags`, up to 16 string pairs), and `.with_trace(TraceLevel::Stages)`
  / `.with_trace_stages(TraceLevel::Off)` (`x-nr-trace` / `x-nr-trace-stages`:
  `"off"`, `"stages"`, or `"verbose"`; may lower, never raise, the org trace
  level). Free routes carry no `x-nr-request-cost`: `/v1/messages/count_tokens`,
  and video polling and content retrieval.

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
- **Selection strategies on `nrouter/auto`.** `FeatureOptions.optimize` sets
  `nrouter_optimize` to `"balanced"` (org default across all price bands with
  no ceiling), `"quality"` (zero cost weight across all price bands), or
  `"cost"` (restricted to the `cost_band` ceiling). For cost mode, set `FeatureOptions { optimize:
  Some("cost".into()), cost_band: Some("low".into()), ..Default::default() }`
  (`"mid"` is the default band, `"high"` admits every band) and merge
  `nrouter::options::build_extra_body(&opts)?` into the request body; it maps onto
  `nrouter_optimize` and `nrouter_cost_band` and refuses any other value
  locally. The band caps each model's blended list rate
  `(3 * input + 1 * output) / 4` per 1M tokens: `low` under $1, `mid` under $7
  (low included), `high` every band. Sending `nrouter_cost_band` on a Direct
  model or under `"quality"` or `"balanced"` is refused with `400 invalid_request`;
  a band with no eligible model is refused with `400 cost_band_unsatisfiable`
  before any spend.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.
- [API reference](https://nrouter.ai/docs/api-reference) — the wire
  contract every SDK here implements.

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Quickstart Demo](demo/quickstart.rs) — demonstrates Rust client initialization, streaming, and metadata inspection.
- [Demo Documentation](demo/README.md) — cargo run instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)
