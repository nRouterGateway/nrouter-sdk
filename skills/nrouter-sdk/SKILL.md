---
name: nrouter-sdk
description: >-
  Use when developing, testing, or auditing official nRouter multi-language SDKs: generated model constants, request/response types, conformance suites, wire serialization, error classification, retries, @nrouter_ai/support-agent. Not for registry publishing (deploy, references/sdk.md).
metadata:
  version: 1.5.0
---

# nRouter SDKs (router)

## When to use / not for

- **What:** Client SDK development across 10 languages at coordinated release `3.1.9`, generated model constants from `spec/model-catalog-snapshot.json` (`scripts/generate-model-constants.mjs`), conformance testing, wire serialization across all 19 serving routes (16 `/v1/*` routes + 3 service routes), 28 response headers, 9 request headers, and the public error codes in `spec/nrouter-sdk-spec.json`.
- **When:** Adding SDK features, regenerating or checking SDK model constants, updating request/response types, running conformance test suites, or testing the `@nrouter_ai/support-agent` library.
- **Not for:** Publishing packages to external package registries (use `deploy`, `references/sdk.md`) or gateway wire implementation (use `nrouter-rust-modalities`).

Ten SDKs, one gateway contract (`3.1.9`). Shared invariants here; open the sub-skill for the change.

## Sub-skills

| Sub-skill | When to open |
|---|---|
| sub-skill `parity` | Any wire, endpoint (16 `/v1/*` + 3 service routes = 19 serving routes), header (28 resp / 9 req), error code, body option, example, README or version change — propagation, sync matrix, README standard, coordinated version. |
| sub-skill `request-options` | The closed 11-field `extra_body_fields` set (incl. `nrouter_tags`, `nrouter_host`, `nrouter_optimize`, `nrouter_cost_band`, `nrouter_fallbacks`, `nrouter_guardrails` across all 12 guardrail-bearing POST routes, `nrouter_cache`, `nrouter_web_search`, `nrouter_prompt_*`) and which SDKs have typed option builders. |
| sub-skill `response-headers` | Reading all 28 `x-nr-*` response headers and the spec's refusal codes across all 10 SDKs (routing, guardrails, cache, compression, limit source, BYOK, `card_required`, `company_sign_in_required`, unpriced cost honesty). |
| sub-skill `hardening` | Error classification for the spec's refusal codes, including non-retryable `504 timeout`, `408 waf_body_read_timeout`, and `502 body_too_large`. Covers streaming, cancellation, secret redaction, retries, and timeouts. |
| sub-skill `conformance` | The offline cross-SDK conformance gate and the live curl proof harness. |
| sub-skill `testing` | Per-language runners, offline suites, the `NROUTER_LIVE` billed probe, in-process fakes, required coverage, registry contents. |
| sub-skill `model-constants` | Regenerating or checking the generated `MODEL_*` constants from `spec/model-catalog-snapshot.json`. |
| sub-skill `support-agent` | `@nrouter_ai/support-agent` (repo `nRouterGateway/customer-support-agent`): `support-agent build-kb`, zero-DB retrieval, SSE. |

A new wire is `parity` (all SDKs) + `testing` (a contract test per SDK); a classification change is `hardening` + `testing` (a behavioural test per status).

## Invariants

- **SDKs live under `sdks/<tech>/`** (`js python java go rust kotlin android swift dart r`); derive: `ls -d sdks/*/ | wc -l` (`10`).
- **The spec is canonical.** `spec/nrouter-sdk-spec.json` (derived from the gateway, currently `3.1.9`: 16 `/v1/*` `supported_endpoints` + 3 `service_endpoints` = 19 serving routes, 28 `response_headers`, 9 `request_headers`, 11 `extra_body_fields`) is the sole source of truth for base URL, `NROUTER_API_KEY`, `sk-nrouter-` prefix, headers and value enums, error codes, body fields, and version. **Read values from it; never retype.** SDK ≠ spec → the SDK is wrong; a contract change is never single-language.
- **Branching & release workflow:** Active SDK changes and coordinated version bumps are authored and verified on `development` (`origin/development`), merged into locked-down `main` **only via Pull Request (`development` → `main`)**, and published/tagged from `main`.
- **Conformance green is necessary, never sufficient** — behaviour needs a test in the SDK's own suite (sub-skill `conformance`, sub-skill `testing`).

### Zero client retries on billed calls

Every SDK pins automatic client retries to zero on billed calls: the gateway reserves once and owns retry/failover, so a client retry is a second bill. Never mark `504 timeout`, `408 waf_body_read_timeout`, or `502 body_too_large` as retryable. SDKs wrapping a vendor client override its non-zero default — re-assert the pin with a test on any swap or upgrade.

`429 repeated_failed_request` maps to the existing rate-limit type. The public retry helper returns false for this code in every SDK. Preserve `x-nr-limit-source: repeated_failure`, the safe error message and `Retry-After`. Applications can use the message to fix the request and the header to determine when the cooldown ends. The SDK sends each POST attempt once. Test this refusal for both ordinary and streaming calls because the gateway can reject either before streaming starts.

### `@nrouter_ai/support-agent`

Separate repo; pins an exact `@nrouter_ai/sdk` version, so a breaking JS SDK change breaks it. Detail: sub-skill `support-agent`.

**Regional rules** (switched off, owner: `nrouter-geo-enforcing`): four regional refusal codes have their own typed error and are never retried.
