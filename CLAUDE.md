# CLAUDE.md — nrouter-sdk

Public repo (`github.com/nRouterGateway/nrouter-sdk`). Never commit secrets or internal endpoints.
Skills: `nrouter-sdk`, `deploy` (`references/sdk.md`; `/deploy <plane> sdk`).

## Architecture & Contract (Rule #14)
- **Ten client SDKs (`sdks/`):** speak one wire contract (`api.nrouter.ai/v1/*`).
- **Dev testing:** `https://api.dev.nrouter.ai/v1/*` with `Authorization: Bearer sk-nrouter-...` (`auth_basic` off).
- **Canonical spec:** `spec/nrouter-sdk-spec.json` is authoritative for routes, `x-nr-*` headers, and errors.
- **Invariants:** `x-nr-request-cost` absent when unpriced (Rule #28) or when funded by customer key (`x-nr-funding-source: byok`); keys redacted in logs; coordinated version releases (truth: `spec/nrouter-sdk-spec.json`).
- **Branching (Rule #20):** develop on `development`; `main` only via PR.
- **Commands:** `python3 conformance/check_conformance.py` · `python3 scripts/check_sdk_parity.py` · `scripts/test-all.sh`

<!-- BEGIN GENERATED: permanent-rules-pointer (bootstrap.sh) -->
## Maintainer rules
nRouter maintainers: read `~/nr/nrouter-brain/sdlc/rules/00-permanent-rules.md` (private workspace) before editing; external contributors can ignore this section.
<!-- END GENERATED: permanent-rules-pointer -->
