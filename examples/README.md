# TypeSafe Jev Examples

`typesafe/jev` is an nRouter model ID for rapid System One decisions served on
the dedicated `POST /v1/decisions` endpoint. Send a typed `decisions` request
with `input` (or `state`) and keyed `noul`, `choice`, or `rubric` questions to
receive structured answers (`probability`, `choice`, or `score`, plus
`confidence`) and standard `usage` / `x-nr-*` metadata.

Every example needs `NROUTER_API_KEY` and sends one non-streaming decision
request. They print the keyed answers plus standard nRouter response metadata
where the SDK exposes it: request ID, served model, usage, cost, and optional
guardrail, routing, or intent information. Never treat absent metadata as a
negative result.

## Example index

| SDK | File | Run command |
| --- | --- | --- |
| JavaScript/TypeScript | `sdks/js/examples/typesafe-jev-decision.ts` | `cd sdks/js && npm run build && npx tsx examples/typesafe-jev-decision.ts` |
| Python | `sdks/python/examples/typesafe_system_one.py` | `python sdks/python/examples/typesafe_system_one.py` |
| Go | `sdks/go/demo/jev_system_one.go` | `go run sdks/go/demo/jev_system_one.go` |
| Java | `sdks/java/demo/JevSystemOneExample.java` | See the Java SDK README for the Maven classpath setup. |
| Kotlin | `sdks/kotlin/demo/jev_system_one.kt` | Run with the Kotlin SDK classpath after `./gradlew build`. |
| Android | `sdks/android/demo/JevSystemOneDemo.kt` | Call `runJevSystemOne()` from an Android coroutine with a backend-minted key. |
| Rust | `sdks/rust/demo/jev_system_one.rs` | Copy into your Cargo project's `examples/`, then run `cargo run --example jev_system_one`. |
| Swift | `sdks/swift/demo/jev_system_one.swift` | Add to an executable SwiftPM target that depends on `NRouter`. |
| Dart | `sdks/dart/demo/jev_system_one.dart` | `dart run sdks/dart/demo/jev_system_one.dart` |
| R | `sdks/r/demo/jev_system_one.R` | `Rscript sdks/r/demo/jev_system_one.R` |

## What is demonstrated

- **Typed System One questions (`noul`, `choice`, `rubric`):** Every example
  submits closed-set questions to `POST /v1/decisions` and inspects the keyed
  `answers` map returned by the gateway.
- **Guardrails:** `/v1/decisions` runs the shared guardrail floor and any
  configured per-request `nrouter_guardrails`. If a guardrail blocks a request,
  the SDK reports its typed `guardrail_blocked` error; otherwise the guardrail
  posture appears on `x-nr-guardrails` in normal response metadata.
- **Strict non-streaming execution:** `POST /v1/decisions` is strictly
  buffered (`stream: true` is refused).
- **Routing and discovery:** Query `/v1/models` to see which models support
  `/v1/decisions` (`nrouter_endpoints`) on a given key. The canonical contract
  is [`spec/nrouter-sdk-spec.json`](../spec/nrouter-sdk-spec.json).
