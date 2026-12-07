---
name: nrouter-sdk
description: >-
  Use when developing, testing, or auditing official nRouter multi-language SDKs: generated model constants, request/response types, conformance suites, wire serialization, error classification, retries, @nrouter_ai/support-agent. Not for registry publishing (deploy, references/sdk.md).
metadata:
  version: 1.4.0
---

# nRouter SDKs (router)

## When to use / not for

- **What:** Client SDK development across 10 languages, generated model constants from spec/model-catalog-snapshot.json (scripts/generate-model-constants.mjs), conformance testing, wire serialization, error classification, and retry semantics.
- **When:** Adding SDK features, regenerating or checking SDK model constants, updating request/response types, running conformance test suites, or testing the @nrouter_ai/support-agent library.
- **Not for:** Publishing packages to external package registries (use deploy, references/sdk.md) or gateway wire implementation (use nrouter-rust-modalities).

Ten SDKs, one gateway contract. Shared invariants here; open the sub-skill for the change.

## Sub-skills

| Sub-skill | When to open |
|---|---|
| sub-skill `parity` | Any wire, endpoint, header, error code, body option, example, README or version change — propagation, sync matrix, README standard, coordinated version. |
| sub-skill `request-options` | The closed `extra_body_fields` set (`nrouter_fallbacks`, `nrouter_guardrails`, `nrouter_cache`) and which SDKs have typed option builders. |
| sub-skill `response-headers` | Reading `x-nr-*` response headers and refusal codes (routing, guardrails, cache, limit source, BYOK, `card_required`). |
| sub-skill `hardening` | Error classification (incl. undocumented 502/504), streaming, cancellation, secret redaction, retries, timeouts. |
| sub-skill `conformance` | The offline cross-SDK conformance gate and the live curl proof harness. |
| sub-skill `testing` | Per-language runners, offline suites, the `NROUTER_LIVE` billed probe, in-process fakes, required coverage, registry contents. |
| sub-skill `model-constants` | Regenerating or checking the generated `MODEL_*` constants from `spec/model-catalog-snapshot.json`. |
| sub-skill `support-agent` | `@nrouter_ai/support-agent` (repo `nRouterGateway/customer-support-agent`): `support-agent build-kb`, zero-DB retrieval, SSE. |

A new wire is `parity` (all SDKs) + `testing` (a contract test per SDK); a classification change is `hardening` + `testing` (a behavioural test per status).

## Invariants

- **SDKs live under `sdks/<tech>/`** (`js python java go rust kotlin android swift dart r`); derive: `ls -d sdks/*/ | wc -l`.
- **The spec is canonical.** `spec/nrouter-sdk-spec.json` (derived from the gateway) is the sole source of truth for base URL, `NROUTER_API_KEY`, `sk-nrouter-` prefix, headers and value enums, error codes, body fields, version. **Read values from it; never retype.** SDK ≠ spec → the SDK is wrong; a contract change is never single-language.
- **Branching & release workflow:** Active SDK changes and coordinated version bumps are authored and verified on `development` (`origin/development`), merged into locked-down `main` **only via Pull Request (`development` → `main`)**, and published/tagged from `main`.
- **Conformance green is necessary, never sufficient** — behaviour needs a test in the SDK's own suite (sub-skill `conformance`, sub-skill `testing`).

### Zero client retries on billed calls

Every SDK pins automatic client retries to zero on billed calls: the gateway reserves once and owns retry/failover, so a client retry is a second bill. SDKs wrapping a vendor client override its non-zero default — re-assert the pin with a test on any swap or upgrade.

### `@nrouter_ai/support-agent`

Separate repo; pins an exact `@nrouter_ai/sdk` version, so a breaking JS SDK change breaks it. Detail: sub-skill `support-agent`.
