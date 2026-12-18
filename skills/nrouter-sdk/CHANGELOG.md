# Changelog — nrouter-sdk

Newest first. One line per material change; release notes are built from these lines.

## 2026-12-18
- added: Go, Rust, Java, Kotlin, Swift, Dart and R name `model_not_on_key_host` and `host_not_allowed_for_key` (403, same class as `model_denied_by_*`, never retried), including stream error frames that carry the code only in `type`; the two `CODES_PENDING_SDK_MAPPING` exemptions are removed
- added: spec `key_default_host` (per-key default host, modes `prefer` / `only`) and error codes `model_not_on_key_host`, `host_not_allowed_for_key` (403, `nRouterError`) mapped in Python and JS; other SDKs pending in `CODES_PENDING_SDK_MAPPING` (surface as Other with the code); `nrouter_host` / `x-nr-host` docs note an `only` key refuses another host

## 2026-12-07
- added: `test-manifest.yaml` binding the stream-cut typing, README attribute, Java per-request guardrails, Android guardrail message and `guardrail_misconfigured` assertions
- added: error code `guardrail_misconfigured` (422, request class, never retried) in the spec and all ten SDKs; a codeless 422 is a request error
- fixed: Python streams type an in-band error frame on every inherited stream route (`_process_response` seam; the vendor passes its stream class explicitly, so a default stream class is never consulted)

## 2026-12-06
- docs: CHANGELOG introduced
- added: atomic sub-skills `request-options`, `response-headers`, `conformance`, `model-constants`, moved out of the router's shared-facts section without loss
- changed: `SKILL.md` is now a router (sub-skills table + invariants); version 1.4.0
- changed: sub-skills `parity`, `hardening`, `testing`, `support-agent` carry the atomic sub-skill header and point at the new sub-skills instead of router sections that no longer exist
- added: `card_required` (402) listed among the refusals an SDK must surface, matching the current spec
- fixed: `support-agent` SSE frame list matches `encodeEvent` in `src/sse.ts` (adds `tool_call`, `suggestions`, `action`, `error`; `token` and `done` carry no discriminator)
- fixed: curl proof harness commands run from the repository root (`scripts/curl_health_checks/`)
