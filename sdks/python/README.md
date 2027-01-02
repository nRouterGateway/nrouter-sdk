# nRouter Python SDK

[![PyPI](https://img.shields.io/pypi/v/nrouter-sdk?logo=pypi&logoColor=white&label=nrouter-sdk)](https://pypi.org/project/nrouter-sdk/)
[![Python Versions](https://img.shields.io/pypi/pyversions/nrouter-sdk.svg)](https://pypi.org/project/nrouter-sdk/)
[![CI](https://github.com/nRouterGateway/nrouter-sdk/actions/workflows/ci.yml/badge.svg)](https://github.com/nRouterGateway/nrouter-sdk/actions/workflows/ci.yml)
[![PyPI publish](https://github.com/nRouterGateway/nrouter-sdk/actions/workflows/python-sdk-publish.yml/badge.svg)](https://github.com/nRouterGateway/nrouter-sdk/actions/workflows/python-sdk-publish.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

The official Python client library for the [nRouter](https://nrouter.ai) LLM gateway.

One API key for models across six provider clouds — OpenAI, Anthropic, AWS Bedrock, Google Vertex AI, Azure Foundry, and Alibaba Cloud. Features built-in automatic cost tracking (`x-nr-*` metadata capture), guardrails, response caching, prompt templates, and typed exception handling.

---

## Installation

Requires Python 3.12 or newer.

```bash
pip install nrouter-sdk
```

---

## Authentication & Environment Variables

The SDK automatically resolves its configuration from environment variables.

### 1. Set your environment variables
```bash
# Required: Get your API key from https://nrouter.ai/dashboard/keys
export NROUTER_API_KEY="sk-nrouter-your-api-key-here"

# Optional: Override base URL (e.g. for staging or local proxy)
export NROUTER_BASE_URL="https://api.nrouter.ai/v1"
```

### 2. Configuration Matrix

| Environment Variable | Parameter Name | Default Value | Description |
|---|---|---|---|
| `NROUTER_API_KEY` | `api_key` | *None* (Required) | API Key starting with `sk-nrouter-` |
| `NROUTER_BASE_URL` | `base_url` | `https://api.nrouter.ai/v1` | nRouter Gateway Base URL |

You can also pass parameters explicitly in code:
```python
from nroutersdk import nRouter

client = nRouter(
    api_key="sk-nrouter-your-api-key-here",
    base_url="https://api.nrouter.ai/v1",
)
```

---

## Quick Start

### Synchronous Client (`nRouter`)

```python
from nroutersdk import nRouter

# Uses context manager to ensure clean connection pool shutdown
with nRouter() as client:
    response = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello from Python!"},
        ],
    )

    # Output completion text
    print(response.choices[0].message.content)

    # Cost and Request Metadata (captured automatically from x-nr-* headers)
    meta = client.last_response
    print(f"Request ID: {meta.request_id}")
    print(f"Model:      {meta.model}")
    if meta.cost is not None:
        print(f"Cost:       ${meta.cost:.6f}")
    else:
        print(f"Cost:       unpriced ({meta.cost_status})")
```

### Asynchronous Client (`AsyncnRouter`)

```python
import asyncio
from nroutersdk import AsyncnRouter

async def main():
    async with AsyncnRouter() as client:
        response = await client.chat.completions.create(
            model="gpt-5.4-mini",
            messages=[{"role": "user", "content": "Explain quantum computing in one sentence."}],
        )

        print(response.choices[0].message.content)
        print(f"Cost: ${client.last_response.cost}")

asyncio.run(main())
```

---

## Core Capabilities & Examples

### TypeSafe Jev System One

[`examples/typesafe_system_one.py`](examples/typesafe_system_one.py) calls `POST /v1/decisions`
via `client.decisions.create()` on `typesafe/jev`, evaluates structured `noul`, `choice`,
and `rubric` questions, and prints standard response metadata. See the cross-SDK
[`JEV Examples`](../../examples/README.md) index for prerequisites and limits.

| Example Script | Topic | Description |
|---|---|---|
| [`01_quickstart.py`](demo/01_quickstart.py) | **Quickstart** | Basic chat completion & metadata extraction |
| [`02_async_concurrency.py`](demo/02_async_concurrency.py) | **Async / Concurrency** | Concurrent requests with `asyncio.gather` |
| [`03_streaming.py`](demo/03_streaming.py) | **Streaming** | Server-Sent Events (SSE) token streaming |
| [`04_anthropic_messages.py`](demo/04_anthropic_messages.py) | **Anthropic Messages** | Native Messages format & token counting |
| [`05_metadata_cost_tracking.py`](demo/05_metadata_cost_tracking.py) | **Metadata & Cost** | Deep dive into `x-nr-*` headers |
| [`06_prompt_templates.py`](demo/06_prompt_templates.py) | **Prompt Templates** | Server-side prompt templates & variables |
| [`07_tool_calling.py`](demo/07_tool_calling.py) | **Tool Calling** | Function calling with JSON schema tools |
| [`08_structured_outputs.py`](demo/08_structured_outputs.py) | **Structured Outputs** | Strict JSON object output formatting |
| [`09_error_handling.py`](demo/09_error_handling.py) | **Error Handling** | Typed error handling & guardrail recovery |
| [`10_conversation_memory.py`](demo/10_conversation_memory.py) | **Memory** | Multi-turn memory without header leaks |
| [`11_embeddings.py`](demo/11_embeddings.py) | **Embeddings** | Vector embeddings generation |
| [`12_multimodal_vision.py`](demo/12_multimodal_vision.py) | **Multimodal Vision** | Image inputs via URL or base64 |

### 📓 Interactive Jupyter Notebook
Try the SDK interactively with [`notebooks/quickstart.ipynb`](../../notebooks/quickstart.ipynb).

---

### 1. Streaming Responses

```python
from nroutersdk import nRouter

with nRouter() as client:
    stream = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[{"role": "user", "content": "Write a short poem about routers."}],
        stream=True,
    )

    for chunk in stream:
        if chunk.choices:
            content = chunk.choices[0].delta.content
            if content:
                print(content, end="", flush=True)
    print()
```

### 2. Anthropic Messages API

Use Anthropic's Messages format directly on the exact same `sk-nrouter-` API key:

```python
from nroutersdk import nRouter

with nRouter() as client:
    # Pre-call token counting (Free route)
    count = client.messages.count_tokens(
        model="claude-sonnet-5-5",
        messages=[{"role": "user", "content": "Hello!"}],
    )
    print(f"Token count: {count['input_tokens']}")

    # Create message
    message = client.messages.create(
        model="claude-sonnet-5-5",
        messages=[{"role": "user", "content": "Hello via Anthropic Messages!"}],
        max_tokens=256,
    )
    print(message["content"][0]["text"])
```

### 3. Function & Tool Calling

Define function schemas and let the model decide when to invoke external tools:

```python
import json
from nroutersdk import nRouter

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_stock_price",
            "description": "Get the current stock price for a symbol",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "Stock ticker symbol, e.g. AAPL"},
                },
                "required": ["symbol"],
            },
        },
    }
]

with nRouter() as client:
    response = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[{"role": "user", "content": "What is the stock price of AAPL?"}],
        tools=tools,
        tool_choice="auto",
    )

    msg = response.choices[0].message
    if msg.tool_calls:
        for tool_call in msg.tool_calls:
            print(f"Tool called: {tool_call.function.name} with args: {tool_call.function.arguments}")
```

### 4. Structured JSON Outputs

Enforce typed JSON object generation using `response_format`:

```python
import json
from nroutersdk import nRouter

with nRouter() as client:
    response = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[
            {"role": "system", "content": "Extract data into JSON with keys: name, title, company."},
            {"role": "user", "content": "Sarah Connor is the Lead Security Engineer at Cyberdyne."}
        ],
        response_format={"type": "json_object"},
    )

    data = json.loads(response.choices[0].message.content)
    print(data)  # {'name': 'Sarah Connor', 'title': 'Lead Security Engineer', 'company': 'Cyberdyne'}
```

### 5. Response Metadata & Cost Tracking

The gateway emits canonical `x-nr-*` headers with every response. `client.last_response` captures these automatically:

```python
meta = client.last_response

print("Request ID:        ", meta.request_id)         # x-nr-request-id (always present)
print("Latency (ms):      ", meta.latency_ms)         # x-nr-latency-ms (edge arrival to response headers)
print("Trace ID:          ", meta.trace_id)           # x-nr-trace-id (gateway's own root trace ID)
print("Exact Cost (USD):  ", meta.cost)
print("Cost Status:       ", meta.cost_status)        # x-nr-cost-status: "exact", "unpriced", "byok", or "pending"
print("Served Model:      ", meta.model)
print("Input Tokens:      ", meta.input_tokens)
print("Output Tokens:     ", meta.output_tokens)
print("Total Tokens:      ", meta.total_tokens)
print("Cache Read Tokens: ", meta.cache_read_tokens)
print("Cache Write Tokens:", meta.cache_write_tokens)
print("Gateway Cache:     ", meta.response_cache)     # "hit", "miss", "bypass", or None
print("Cache Bypassed:    ", meta.is_cache_bypass)    # True when x-nr-response-cache is "bypass"
print("Cache Age (s):     ", meta.response_cache_age) # seconds on hits
print("Limit Source:      ", meta.limit_source)       # "key", "team", "org", "pot_window", or None
print("Funding Source:    ", meta.funding_source)     # x-nr-funding-source: "allowance", "credits", "promo", "hack", or "byok"
print("Pot Fallback:      ", meta.pot_fallback)       # x-nr-pot-fallback (only on consented pot-to-paid fallback)
print("Budget Warning:    ", meta.budget_warning)     # "org soft_budget 80.00/100.00" when a soft budget was crossed
```

> **Observability request options:** Configure `nRouter(...)` / `AsyncnRouter(...)` with `session_id` (`x-nr-session-id`: any string up to 256 bytes, powers the dashboard Sessions tab up to 90 days, never refused, forwarded upstream, echoed, or used as identity), `tags` (`x-nr-tags`, or pass `nrouter_tags` via `extra_body` / `build_extra_body(tags=...)` for up to 16 string pairs), and `trace` / `trace_stages` (`x-nr-trace` / `x-nr-trace-stages`: `"off"`, `"stages"`, or `"verbose"`, exported via `TRACE_HEADER`, `TRACE_STAGES_HEADER`, and `TraceLevel`, which may lower, never raise, the organization's trace level). The gateway strips and never adopts an inbound caller `x-nr-trace-id` and always emits its own root trace ID in `meta.trace_id`.

> **Note on Cost Accuracy:** Unpriced models return `cost=None` and `cost_status="unpriced"`; calls funded by your saved provider key return `cost=None` and `cost_status="byok"` (billed directly by your provider). Never treat `unpriced` `None` as `$0.00` — free routes (like `/v1/messages/count_tokens`) emit no cost header, while billable inferences always track usage.

### 6. Autonomous Agents (Native nRouter SDK)

Build autonomous, multi-turn agents combining function calling, conversation memory, and telemetry with **zero external framework dependencies** (no LangChain, AutoGen, CrewAI, or raw OpenAI packages needed):

```python
from nroutersdk import nRouter, create_memory

# Client-side multi-turn memory
memory = create_memory()

# Autonomous agent loop using native nRouter client
with nRouter() as client:
    response = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=await memory.messages(),
        tools=TOOLS,
    )
    # Every turn automatically captures exact USD cost and latency
    meta = client.last_response
    print(f"Cost: ${meta.cost:.6f} | Request ID: {meta.request_id}")
```

Runnable demos:
- [`sdks/python/demo/agent.py`](demo/agent.py): Complete autonomous agent with dynamic tool dispatch, guardrail protection, and per-turn spend telemetry (`--dry-run` and `--live`).
- [`sdks/python/demo/13_multi_agent_workflow.py`](demo/13_multi_agent_workflow.py): Role-based multi-agent collaboration (Researcher + Writer) with independent memory states and spend tracking.

---

## Error Handling

All gateway refusals are converted into typed exceptions:

```python
from nroutersdk import (
    nRouter,
    nRouterGuardrailBlockedError,
    nRouterCreditError,
    nRouterRateLimitError,
    nRouterAuthenticationError,
    nRouterNotFoundError,
    nRouterRequestError,
    nRouterServiceError,
    nRouterError,
)

with nRouter() as client:
    try:
        response = client.chat.completions.create(
            model="gpt-5.4-mini",
            messages=[{"role": "user", "content": "Analyze confidential data..."}],
        )
    except nRouterGuardrailBlockedError as e:
        print(f"Blocked by guardrail: {e}")
    except nRouterCreditError as e:
        print(f"Credit request refused: {e}")
    except nRouterRateLimitError as e:
        print(f"Request limit reached: {e}")
    except nRouterAuthenticationError as e:
        print(f"Invalid API key: {e}")
    except nRouterNotFoundError as e:
        print(f"Model not found: {e}")
    except nRouterServiceError as e:
        print(f"Gateway service unavailable: {e}")
    except nRouterError as e:
        print(f"General nRouter error: {e}")
```

### Continue with paid credits

Handle promo funding refusals separately from ordinary rate limits. Show the
gateway message. If it offers paid fallback, the workspace needs purchased
credits, **Paid fallback for promotional models** enabled in **Settings → Privacy**,
and a standard virtual key. Ask the caller to retry once those steps are complete.

```python
import os

from nroutersdk import nRouter, nRouterError

with nRouter(max_retries=0) as client:
    try:
        response = client.chat.completions.create(
            model=os.environ["NROUTER_PROMO_MODEL"],  # An eligible Promo chat model
            messages=[{"role": "user", "content": "Say hello."}],
        )
        meta = client.last_response
        if meta and meta.funding_source == "credits" and meta.pot_fallback:
            print(f"Purchased credits funded this request ({meta.pot_fallback}).")
    except nRouterError as error:
        if error.code not in {"pot_spend_limit_exceeded", "insufficient_promo_credit"}:
            raise
        print(error)
```

| Exception | Code(s) | HTTP |
|---|---|---|
| `nRouterRequestError` | `invalid_request`, `input_too_large`, `max_output_tokens_too_large`, `max_output_tokens_too_small`, `context_ceiling_missing`, `fallback_not_allowed`, `guardrail_not_found`, `guardrail_misconfigured`, `image_input_unsupported`, `pot_route_feature_unsupported`, `cost_band_unsatisfiable`, `payload_too_large`, `waf_method_not_allowed`, `waf_uri_too_long`, `waf_malformed_path`, `waf_malformed_headers`, `waf_ambiguous_length`, `waf_headers_too_large`, `waf_unsupported_media_type`, `waf_body_too_large`, `waf_body_too_complex`, `waf_body_read_timeout` | 400 / 405 / 408 / 413 / 414 / 415 / 422 / 431 |
| `nRouterGuardrailBlockedError` | `guardrail_blocked` | 400 |
| `nRouterAuthenticationError` | `invalid_api_key`, `company_sign_in_required`, `key_blocked`, `byok_credential_rejected` | 401 |
| `nRouterCreditError` | `insufficient_credits`, `plan_allowance_exhausted`, `plan_required`, `insufficient_promo_credit`, `insufficient_hack_credit`, `byok_plan_required`, `card_required` | 402 |
| `nRouterBudgetExceededError` | `budget_exceeded` (spend ceiling exceeded: key, user, team, org) | 402 |
| `nRouterNotFoundError` | `model_not_found` | 404 |
| `nRouterRateLimitError` | `rate_limit_exceeded`, `tpm_limit_exceeded`, `pot_spend_limit_exceeded`, `byok_fair_use_exceeded`, `repeated_failed_request` | 429 |
| `nRouterServiceError` | `credit_check_failed`, `service_unavailable`, `rate_limit_unavailable`, `platform_maintenance`, `upstream_error` | 502 / 503 |
| `nRouterRegionUnavailableError` | `model_unavailable_in_region`, `model_unavailable_for_organization`, `organization_details_required`, `nrouter_unavailable_in_region` | 403 |
| `nRouterError` | `model_denied_by_org`, `model_denied_by_team`, `model_denied_by_key`, `model_not_on_key_host`, `host_not_allowed_for_key`, `key_model_not_allowed`, `org_web_search_disabled`, `not_found`, `byok_credential_unavailable`, `body_too_large`, `timeout`, anything newer than this SDK | 403 / 404 / 409 / 502 / 504 / — |

Streams are typed too. A guardrail that withholds a streamed answer cannot change the `200` status line already sent, so the stream ends with a terminal `event: error` frame instead; iterating a `chat.completions.create(stream=True)` or `responses.create(stream=True)` stream (sync or async), including one opened through `.with_raw_response` or `.with_streaming_response`, then raises `nRouterGuardrailBlockedError`, with `request_id` read from `x-nr-request-id`. Any other in-band error frame raises the class its code maps to (a frame that names its code only in `type`, such as `guardrail_misconfigured`, keeps that code), or `nRouterError` for a code newer than this SDK.

`is_retryable(e)` is true only for `nRouterRateLimitError`, `nRouterServiceError`, and transport/connection failures. Every other case names something permanent, where a retry burns quota and cannot change the answer.

---

## Enterprise Configuration & Proxies

### Custom Proxy, SSL Certificates & Timeouts

Pass custom `httpx2.Client` or timeout configurations for corporate networks:

```python
import httpx2 as httpx
from nroutersdk import nRouter

# Configure proxy, custom SSL context, and timeouts
http_client = httpx.Client(
    proxy="http://proxy.corporate.internal:8080",
    verify="/path/to/corporate-ca.crt",
    timeout=httpx.Timeout(60.0, connect=10.0),
)

# `max_retries` is deliberately left at its default of 0. A retry on a text wire
# is a second provider call and a second BILL for one answer, and a value set on
# the client applies to every method — this SDK cannot split retries by method
# the way the JS one does.
with nRouter(http_client=http_client) as client:
    response = client.chat.completions.create(
        model="gpt-5.4-mini",
        messages=[{"role": "user", "content": "Hello behind enterprise proxy!"}],
    )

# Retries are safe on idempotent GETs, so ask for them per call rather than
# arming them client-wide:
#     client.with_options(max_retries=2).models.list()
```

---

## Supported Endpoints

All endpoints route through `https://api.nrouter.ai/v1`:

| Endpoint | Method | Description |
|---|---|---|
| `POST /v1/chat/completions` | `client.chat.completions.create()` | OpenAI-compatible chat |
| `POST /v1/messages` | `client.messages.create()` | Anthropic-compatible Messages |
| `POST /v1/messages/count_tokens` | `client.messages.count_tokens()` | Pre-call token counting (free) |
| `POST /v1/completions` | `client.completions.create()` | Legacy text completions |
| `POST /v1/decisions` | `client.decisions.create()` | Structured decisions (`noul`, `choice`, `rubric`) |
| `POST /v1/embeddings` | `client.embeddings.create()` | Text embeddings |
| `POST /v1/images/generations` | `client.images.generate()` | Image generation |
| `POST /v1/audio/speech` | `client.audio.speech.create()` | Text-to-Speech (TTS) |
| `POST /v1/audio/transcriptions` | `client.audio.transcriptions.create()` | Speech-to-Text (STT) |
| `POST /v1/audio/translations` | `client.audio.translations.create()` | Audio translations |
| `POST /v1/responses` | `client.responses.create()` | OpenAI Responses API |
| `GET /v1/models` | `client.models.list()` | Organization model catalog |
| `GET /v1/models/{model_id}` | `client.models.retrieve()` | Retrieve one model |
| `POST /v1/videos` | `client.videos.create()` | Start a video generation job (billed) |
| `GET /v1/videos/{id}` | `client.videos.retrieve()` | Poll video job status (free) |
| `GET /v1/videos/{id}/content` | `client.videos.download_content()` | Download video bytes (free) |

---

## Per-request routing and guardrail overrides

Four options on `client.nrouter.chat()` reach the gateway's per-request overrides.
`guardrails` (`nrouter_guardrails`) applies across all 12 guardrail-bearing POST
routes (`/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`,
`/v1/messages/count_tokens`, `/v1/decisions`, `/v1/embeddings`, `/v1/images/generations`,
`/v1/videos`, `/v1/audio/speech`, `/v1/audio/transcriptions`, `/v1/audio/translations`);
`fallbacks` applies to the four text wires (chat completions, completions, messages,
responses); `optimize` and `cost_band` apply to `nrouter/auto`, which is served on
chat completions, messages and responses only (legacy completions answers `404`).

| Option | Wire field | Notes |
|---|---|---|
| `fallbacks` | `nrouter_fallbacks` | Up to **4** model names tried in order when the primary cannot be served. **Replaces** your org fallback policy for this one call; `model` stays the primary. On `nrouter/auto` it replaces the fallbacks nrouter/auto would choose (`[]` = none). |
| `guardrails` | `nrouter_guardrails` | Up to **8** guardrail ids or names your org owns. **ADD-ONLY.** |
| `optimize` | `nrouter_optimize` | `nrouter/auto` only: `"balanced"` (org default, all price bands, no ceiling), `"quality"` (zero cost weight, all price bands), or `"cost"` (within `cost_band` ceiling). |
| `cost_band` | `nrouter_cost_band` | Cost-mode `nrouter/auto` only: `"low"` (blended list rate under $1 / 1M), `"mid"` (under $7, the default) or `"high"` (every band). Any other value raises `nRouterConfigurationError` locally; sent on a Direct model or under `"quality"` or `"balanced"` returns `400 invalid_request`, and a band with no eligible model is refused with `cost_band_unsatisfiable` before any spend. |

```python
result = client.nrouter.chat(
    messages=[{"role": "user", "content": "Summarize this ticket."}],
    model="gpt-5.4-mini",
    fallbacks=["gpt-5.4-nano"],
    guardrails=["pii-strict"],
)
```

`guardrails` is add-only by design: the listed guardrails run **in addition to**
the ones assigned to your key, team or organization and to the platform
moderation floor. A request can never remove, relax or replace one. A name your
organization does not own is refused with `guardrail_not_found` rather than
ignored — a silently dropped guardrail is a request you believe was inspected
and was not. A fallback target your key cannot route is refused with
`fallback_not_allowed`. Both refusals happen before any provider call, so
nothing is reserved and nothing is spent; this SDK refuses an over-long list
locally so you do not pay a round trip to learn the ceiling.

An empty list means *no selection* and is omitted rather than sent.

### Pinning a host, and what it costs

Many models are served by more than one host, and **price is per host**: each
host keeps its own list price for the model (nrouter.ai/models shows every
host's price). Every call is charged, at 0% markup, the list price of the host
that answered it, and `client.last_response.host` (`x-nr-host`) names that
host next to `client.last_response.cost` (`x-nr-request-cost`).

`host=` pins the call to one host (`nrouter_host` in the body, `x-nr-host` as a
header — on the client constructor it applies to every call):

```python
result = client.nrouter.chat(
    messages=[{"role": "user", "content": "Hello"}],
    model="deepseek-v3.2",
    host="azure",
)
print(client.last_response.host, client.last_response.cost)
```

- The value is a lowercase host key such as `"azure"`, `"bedrock"`,
  `"vertex"`, `"openai"`, `"anthropic"` or `"deepinfra"`. The host set is open,
  so the SDK checks only the shape (`HOST_EXAMPLES` lists examples, not the
  set); the gateway refuses an unknown host with `400 invalid_request` and a
  host that does not serve the model with `404 model_not_found`, both before
  any provider call.
- A pinned call pays the pinned host's price. If that host is down the call
  fails — it never moves to another host.
- Without a pin a call may fail over to another host that serves the same
  model; it is charged only the price of the host that answered.
- Not accepted with `nrouter/auto`.

**Key default host.** An API key can also carry a default host (set on the
dashboard Keys page or through the keys API by an Owner or org admin; nothing
changes in your code):

- `prefer` (default mode): the key's host serves the model when it can,
  otherwise another host serves it at that host's price; BYOK still wins,
  `nrouter/auto` ignores it, and `host=` on a call overrides it.
- `only`: a model the host does not serve raises `nRouterError` with
  `code == "model_not_on_key_host"` (the message names the hosts that serve
  it); `host=` naming another host raises `code == "host_not_allowed_for_key"`.
  Both are 403 before any provider call, `$0`. `nrouter/auto` picks only among
  models on that host.

## Response cache

Buffered text requests (`/v1/chat/completions`, `/v1/completions`, `/v1/messages`, `/v1/responses`) participate in nRouter's tenant-isolated response cache by default (`nrouter_cache: true`). Pass `cache=False` (or `extra_body={"nrouter_cache": False}`) to force upstream provider egress and receive `x-nr-response-cache: bypass`. Streaming calls (`stream=True`) and non-text routes always bypass. Inspect outcomes via `meta.response_cache` (`"hit"`, `"miss"`, `"bypass"`, or `None`), `meta.response_cache_age` (`x-nr-response-cache-age`, seconds on hits), and `meta.is_cache_hit` / `meta.is_cache_miss` / `meta.is_cache_bypass`.

## How guardrails, budgets and routing work

They are configured in the dashboard and enforced at the **gateway**, not in
this package. The useful guarantee is not that they are always on — it is that
**whatever you have enabled cannot be bypassed by a client**, this one
included, and behaves identically from every nRouter SDK and from raw `curl`.

- [Guardrails](https://nrouter.ai/docs/guides/guardrails) — PII redaction,
  injection protection, secret and keyword scanning, pre-call and post-call.
  `client.last_response.guardrails` reads `x-nr-guardrails` against the closed
  `GuardrailStatus` posture tokens (`none`, `monitor`, `redacted`, `pass`,
  `partial`, `blocked`, `unavailable`; `None` means no guardrail claim, never
  `none`). Per-request `guardrails` (`nrouter_guardrails`, up to 8 org-owned
  ids or names) is add-only across all 12 guardrail-bearing POST routes.
  Which ones run is resolved per request: the organization's guardrail switch
  first, then the narrowest applicable assignment wins across
  key > team > org > default, and a winner disabled at that scope does not run.
- [Prompt compression](https://nrouter.ai/docs/guides/prompt-compression) —
  pass `compress="on"` or `compress="off"` (or `True`/`False`, sent via
  `x-nr-compress`; unrecognized values fail closed to `"off"`) on the four text
  wires, or set `"nrouter_compress": false` on an individual message or content
  block to exclude that part. `client.last_response.compression` (and
  `client.last_response.compression_status`) reads `x-nr-compression` against
  the closed `CompressionStatus` tokens (`applied`, `not_requested`, `off`,
  `skipped`).
- [Budget controls](https://nrouter.ai/docs/guides/budget-controls) — spend
  limits per key, team and organization.
- [Observability](https://nrouter.ai/docs/guides/observability) — cost and usage
  on billable calls. Free routes are genuinely free and carry no
  `x-nr-request-cost`: `/v1/messages/count_tokens`, and video polling and
  content retrieval.

[Routing and fallbacks](https://nrouter.ai/docs/guides/router-settings)
carry two conditions worth knowing before you rely on failover you have not
enabled:

- **Two ways to ask for a model, chosen by what you put in `model`.**
  *Direct*: name the model; nRouter never swaps it for another. A concrete
  model is never re-routed and inherits no hidden fallback — a different model
  answers only through a fallback you configured yourself (Router Settings, or
  `nrouter_fallbacks` on the request). *`nrouter/auto`*: nRouter chooses an
  eligible model for you. Either way you pay the list price of the host that
  served the call: `x-nr-model` names the model and `x-nr-host` the host.
- **Text wires only** — chat completions, responses, messages and legacy
  completions. Audio, image and video calls take a single-provider route and
  have no cross-provider failover.

---

## Demos & Examples

Runnable demonstrations live in [`demo/`](demo/):
- [Core Demos](demo/) — quickstart, async concurrency, streaming, Anthropic messages, tool calling, structured outputs, memory, embeddings, and multimodal vision.
- [Autonomous Agents](demo/agent.py) — complete native agents with multi-turn memory, tools, and telemetry.
- [Multi-Agent Workflow](demo/13_multi_agent_workflow.py) — role-based collaboration.
- [Framework Integrations](demo/frameworks/) — LangChain, LlamaIndex, CrewAI, AutoGen, and Instructor.
- [Demo Documentation](demo/README.md) — complete execution instructions.

## Validation Playbook

This SDK maintains a repeatable 18-step verification process:
- [Validation Playbook](docs/validation-playbook.md) — comprehensive end-to-end verification runbook.

## Open-Source Standards & License

- **License:** [MIT License](../../LICENSE)
- **Repository:** [nRouterGateway/nrouter-sdk](https://github.com/nRouterGateway/nrouter-sdk)
- **Issue Tracker:** [GitHub Issues](https://github.com/nRouterGateway/nrouter-sdk/issues)

---

## Documentation & Resources

* [nRouter Documentation](https://nrouter.ai/docs)
* [Routing: direct models, nrouter/auto and fallbacks](https://nrouter.ai/docs/guides/router-settings)
* [API Reference](https://nrouter.ai/docs/api-reference)
* [Python Quickstart Guide](https://nrouter.ai/docs/sdks/python)
* [Live Model Catalog](https://nrouter.ai/models)
* [Dashboard & API Keys](https://nrouter.ai/dashboard/keys)
