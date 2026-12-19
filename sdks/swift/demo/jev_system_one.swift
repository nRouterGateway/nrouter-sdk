// TypeSafe Jev System One decision example via POST /v1/decisions.
// Run with: NROUTER_API_KEY=sk-nrouter-... swift sdks/swift/demo/jev_system_one.swift
import Foundation
import NRouter

@main
struct JevSystemOne {
    static func main() async throws {
        let baseURL = ProcessInfo.processInfo.environment["NROUTER_BASE_URL"] ?? NRouter.defaultBaseURL
        let client = try NRouter(baseURL: baseURL)

        let req = DecisionRequest(
            model: NRouterModels.MODEL_TYPESAFE_JEV,
            input: "Production payment requests return HTTP 500 in two regions.",
            questions: [
                "page_oncall": .noul(instructions: "Does this incident require immediate on-call paging?"),
                "queue": .choice(
                    instructions: "Route this incident to the owning queue.",
                    criteria: [
                        "sre_oncall": "Production outages and 5xx errors.",
                        "billing": "Invoice, payment settlement, or charge questions.",
                        "general_support": "General customer questions.",
                    ]
                ),
                "severity": .rubric(
                    instructions: "Rate incident severity.",
                    criteria: [
                        "0: Minor cosmetic issue.",
                        "1: Single-user workflow degradation.",
                        "2: Multi-region production 500 outage.",
                    ]
                ),
            ]
        )

        let response = try await client.createDecision(req)

        print("Decision ID:", response.id)
        print("Answers:", response.answers)
        print("Request ID:", response.meta.requestID ?? "missing")
        print("Served model:", response.meta.model ?? "unknown")
        if let cost = response.meta.cost {
            print(String(format: "Exact cost: $%.6f", cost))
        } else {
            print("Cost status:", response.meta.costStatus ?? "absent")
        }
    }
}
