# CLAUDE.md — nrouter-sdk

Public repository (`github.com/nRouterGateway/nrouter-sdk`). Never commit secrets, personal paths, or internal endpoints.
Skills: `nrouter-sdk`, `deploy` (`/deploy <plane> sdk`), `sdk-upkeep`, `release-deploy`, `feature-tests`, `commit-tests`.

## Architecture & Wire Contract (Rule #14)
- **Ten official SDKs (`sdks/`):** `android`, `dart`, `go`, `java`, `js`, `kotlin`, `python`, `r`, `rust`, `swift` — all aligned to one wire contract (`https://api.nrouter.ai/v1`).
- **Customer example agents (`agents/`):** `image-prompt-generator`, `video-prompt-generator`, and `social-media-content-generator` pin published `@nrouter_ai/sdk` releases (plus opt-in `smoke-live.mjs`), speaking the same gateway contract.
- **Canonical spec (`spec/nrouter-sdk-spec.json`):** Authoritative source for supported `/v1/*` inference/model/video routes, `x-nr-*` request and response headers, `extra_body_fields`, and the `error` envelope (`type`, `message`, optional `code` mapped to typed errors — never classify on `message`).
- **Cost, BYOK & safety invariants:**
  - `x-nr-request-cost` is omitted when a model is unpriced (Rule #28; `x-nr-cost-status: unpriced`) or funded by a customer's saved provider key (`x-nr-funding-source: byok` / `x-nr-cost-status: byok`); credit fallback reports `x-nr-byok-fallback`.
  - Redact `sk-nrouter-*` API keys across logs, debug output, and error messages; use explicit connect/header timeouts without severing active SSE streams, and perform zero automatic client retries on billed `POST` requests.
- **Coordinated versioning & branching (Rule #20):** `spec/nrouter-sdk-spec.json` pins the single synchronized release version across all ten SDK manifests and lockfiles; develop on `development` and merge to `main` via PR.
- **Local checks:** Test against your gateway (`NROUTER_BASE_URL`, default `https://api.nrouter.ai/v1`) with `Authorization: Bearer sk-nrouter-...`; run `python3 conformance/check_conformance.py`, `python3 scripts/check_sdk_parity.py`, `python3 -m pytest -q tests`, and `scripts/test-all.sh`.

## Maintainer Workspace & Releases
External contributors can ignore this section; maintainers coordinate releases, conformance checks, and drift audits via the `nrouter-platform-tier` contract below and skills `sdk-upkeep`, `release-deploy`, `feature-tests`, and `commit-tests`.

<!-- BEGIN GENERATED: nrouter-platform-tier -->
<!-- ssot-hash: cd33825ae6de -->
## nRouter Public Wire & Maintainer Contract (SSOT)
- **Base URL & Branching (`sdk` · Rules #14/#20/#28/#29):** `https://api.nrouter.ai/v1` · `development -> PR -> main` · SDK canonical; Always latest models + pricing, priced per host; Gateway provenance public, internals private.
- **Mounted `/v1/*` (16) + Discovery (`INV-MODEL-SERVING-SURFACE`):** `/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1/completions`, `/v1/messages/count_tokens`, `/v1/embeddings`, `/v1/decisions`, `/v1/images/generations`, `/v1/audio/speech`, `/v1/audio/transcriptions`, `/v1/audio/translations`, `/v1/videos`, `/v1/videos/{id}`, `/v1/videos/{id}/content`, `/v1/models`, `/v1/models/{*model_id}` + `/mcp`, `/mcp/{server_id}`, `/capabilities`.
- **Modes & Unmounted `404`s:** buffered, sse_streaming_StreamSettlement, tools_json_schema, vision, inline_audio, tts_stt_translations, video_async_job, reasoning_thinking, prompt_cache, response_cache, prompt_compression, nrouter/auto, byok_vs_credits | `404 no_such_route`: /v2/*, /v1/images/edits, /v1/moderations, /v1/rerank, /v1/ocr, /v1/batches*, /v1/files*, /v1/fine_tuning*, /v1/beta, /v1/vector_stores*, WS/realtime voice.
- **BP-SDK-TRANSPORT-PARITY:** Every SDK sets explicit connect and response-header/between-bytes timeouts (never severing an active SSE stream via a short whole-body cap) and forces 0 automatic retries on billed POST requests. Endpoints, x-nr-* headers, and error codes derive from nrouter-sdk/spec/nrouter-sdk-spec.json with zero private paths or credentials (public repo).
- **`INV-SECURITY-WIRE` & `INV-RETRY-TIMEOUT-FAILOVER`:** Never leak/log `sk-nrouter-*` keys; strip `nrouter_*` egress fields; explicit connect/header timeouts with 0 automatic `POST` retries; `x-nr-request-cost` omitted when `x-nr-cost-status: unpriced` or `x-nr-funding-source: byok` (`x-nr-byok-fallback` on fallback).
- **Maintainer rules:** nRouter maintainers read `~/nr/nrouter-brain/nrouter-eng-ops-agents-hub/core/rules/00-permanent-rules.md` (private workspace) before editing; external contributors can ignore this line.
<!-- END GENERATED: nrouter-platform-tier -->
