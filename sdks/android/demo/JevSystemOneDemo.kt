// TypeSafe Jev System One decision example via POST /v1/decisions (Android coroutine).
// Copy into an app module alongside `implementation("ai.nrouter:nrouter-sdk-android:3.1.8")`.
package demo

import ai.nrouter.sdk.DecisionQuestion
import ai.nrouter.sdk.DecisionRequest
import ai.nrouter.sdk.android.NRouterAndroid
import ai.nrouter.sdk.android.NRouterModels
import android.content.Context

suspend fun runJevSystemOne(
    context: Context,
    apiKey: String,
    baseUrl: String = NRouterAndroid.DEFAULT_BASE_URL,
): String {
    val client = NRouterAndroid.create(context = context, apiKey = apiKey, baseURL = baseUrl)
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
    return "id=${response.id} answers=${response.answers} requestId=${response.meta.requestId} cost=${response.meta.cost ?: response.meta.costStatus}"
}
