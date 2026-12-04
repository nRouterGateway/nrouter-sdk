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
- **Dev endpoint & local checks:** Test against `https://api.dev.nrouter.ai/v1/*` with `Authorization: Bearer sk-nrouter-...`; run `python3 conformance/check_conformance.py`, `python3 scripts/check_sdk_parity.py`, `python3 -m pytest -q tests`, and `scripts/test-all.sh`.

## Maintainer Workspace & Hub Integration
External contributors can ignore this section; maintainers working inside a `nrouter-brain` checkout coordinate SDK verification and releases through the workspace harness:
- **Subsystem spec & context:** `../nrouter-agents-hub/shared/subsystems/sdk.md` and `python3 ../nrouter-agents-hub/shared/lib/platform_context.py --repo sdk --release sdk`.
- **Release preflight & workflows:** `python3 ../nrouter-agents-hub/sdlc-deploy/release-deploy/bin/release_harness.py --preflight --plane prod --scope sdk`, paired with hub skills `sdk-upkeep` (registry and example-agent drift), `release-deploy` (`/deploy <plane> sdk`), `feature-tests`, and `commit-tests`.
- **Affected-test routing:** `../nrouter-agents-hub/core/tools/affected-tests.sh` routes `nrouter-sdk` changes through the `sdk` and `sdkrepo` suites (including public-repo privacy, conformance, contract tests, and shell guards).

<!-- BEGIN GENERATED: permanent-rules-pointer (bootstrap.sh) -->
## Maintainer rules
nRouter maintainers: read `~/nr/nrouter-brain/nrouter-agents-hub/core/rules/00-permanent-rules.md` (private workspace) before editing; external contributors can ignore this section.
<!-- END GENERATED: permanent-rules-pointer -->
