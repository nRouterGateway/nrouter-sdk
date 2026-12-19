// TypeSafe Jev System One decision example via POST /v1/decisions.
// Run against a checkout after `./gradlew check`.
package demo

import ai.nrouter.sdk.DecisionQuestion
import ai.nrouter.sdk.DecisionRequest
import ai.nrouter.sdk.NRouter
import ai.nrouter.sdk.NRouterModels
import kotlinx.coroutines.runBlocking

fun main() = runBlocking {
    val client = NRouter(
        baseURL = System.getenv("NROUTER_BASE_URL") ?: NRouter.DEFAULT_BASE_URL,
    )

    val response = client.createDecision(
        DecisionRequest(
            model = NRouterModels.MODEL_TYPESAFE_JEV,
            input = "Production payment requests return HTTP 500 in two regions.",
            questions = mapOf(
                "page_oncall" to DecisionQuestion.Noul(
                    "Does this incident require immediate on-call paging?",
                ),
                "queue" to DecisionQuestion.Choice(
                    "Route this incident to the owning queue.",
                    mapOf(
                        "sre_oncall" to "Production outages and 5xx errors.",
                        "billing" to "Invoice, payment settlement, or charge questions.",
                        "general_support" to "General customer questions.",
                    ),
                ),
                "severity" to DecisionQuestion.Rubric(
                    "Rate incident severity.",
                    listOf(
                        "0: Minor cosmetic issue.",
                        "1: Single-user workflow degradation.",
                        "2: Multi-region production 500 outage.",
                    ),
                ),
            ),
        ),
    )

    println("Decision ID: ${response.id}")
    println("Answers: ${response.answers}")
    println("Request ID: ${response.meta.requestId}")
    println("Served model: ${response.meta.model}")
    println(response.meta.cost?.let { "Exact cost: $$it" } ?: "Cost status: ${response.meta.costStatus}")
}
