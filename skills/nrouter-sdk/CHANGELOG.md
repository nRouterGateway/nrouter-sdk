# Changelog — nrouter-sdk

Newest first. One line per material change; release notes are built from these lines.

## 2026-12-06
- docs: CHANGELOG introduced
- added: atomic sub-skills `request-options`, `response-headers`, `conformance`, `model-constants`, moved out of the router's shared-facts section without loss
- changed: `SKILL.md` is now a router (sub-skills table + invariants); version 1.4.0
- changed: sub-skills `parity`, `hardening`, `testing`, `support-agent` carry the atomic sub-skill header and point at the new sub-skills instead of router sections that no longer exist
- added: `card_required` (402) listed among the refusals an SDK must surface, matching the current spec
- fixed: `support-agent` SSE frame list matches `encodeEvent` in `src/sse.ts` (adds `tool_call`, `suggestions`, `action`, `error`; `token` and `done` carry no discriminator)
- fixed: curl proof harness commands run from the repository root (`scripts/curl_health_checks/`)
