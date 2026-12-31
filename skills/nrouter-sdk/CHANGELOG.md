# Changelog — nrouter-sdk

Newest first. One line per material change; release notes are built from these lines.

## 2026-12-30
- added: `429 repeated_failed_request` uses the existing rate-limit type, with `Retry-After`, `x-nr-limit-source: repeated_failure`, and the safe gateway explanation.
- fixed: the retry helper returns false for `repeated_failed_request` in all ten SDKs so callers can correct the failing request before sending it again.

## 2026-12-25
- changed: updated `SKILL.md` (v1.5.0), `sub-skills/request-options.md`, `sub-skills/response-headers.md`, and `sub-skills/hardening.md` for coordinated release `3.1.9`, 19 serving routes (16 `/v1/*` + 3 `service_endpoints`), 28 response headers, 9 request headers, 56 published error codes (zero unpublished gateway debt), all 11 closed `extra_body_fields` (incl. `nrouter_tags`), all 12 guardrail-bearing POST routes, and all 10 SDKs (fixing "nine native SDKs")
- added: `flow:` anchors on all assertions in `test-manifest.yaml` plus 7 assertions covering 3.1.7–3.1.9 parity (56-code zero-debt contract, non-retryable 504/408/`body_too_large` zero-retry POST, unpriced/non-finite cost honesty, `/v1/decisions`, `/v1/audio/translations`, secret redaction, and `nrouter_tags`/11-field request options)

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
