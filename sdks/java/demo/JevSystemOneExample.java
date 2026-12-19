package ai.nrouter.sdk.demo;

import ai.nrouter.sdk.NRouter;
import ai.nrouter.sdk.NRouterDecisions;
import ai.nrouter.sdk.NRouterHttpClient;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * TypeSafe Jev System One decision example via POST /v1/decisions.
 *
 * Run with:
 *   export NROUTER_API_KEY="sk-nrouter-..."
 *   mvn -q compile exec:java -Dexec.mainClass=ai.nrouter.sdk.demo.JevSystemOneExample
 */
public final class JevSystemOneExample {
    public static void main(String[] args) {
        String apiKey = System.getenv("NROUTER_API_KEY");
        String baseUrl = System.getenv("NROUTER_BASE_URL");
        NRouterHttpClient client = baseUrl != null && !baseUrl.isBlank()
                ? NRouter.httpClient(apiKey, baseUrl)
                : NRouter.httpClient(apiKey);

        Map<String, String> queueCriteria = new LinkedHashMap<>();
        queueCriteria.put("sre_oncall", "Production outages and 5xx errors.");
        queueCriteria.put("billing", "Invoice, payment settlement, or charge questions.");
        queueCriteria.put("general_support", "General customer questions.");

        NRouterDecisions.DecisionRequest request = NRouterDecisions.DecisionRequest.builder()
                .model("typesafe/jev")
                .input("Production payment requests return HTTP 500 in two regions.")
                .putQuestion("page_oncall", NRouterDecisions.DecisionQuestion.noul(
                        "Does this incident require immediate on-call paging?"))
                .putQuestion("queue", NRouterDecisions.DecisionQuestion.choice(
                        "Route this incident to the owning queue.", queueCriteria))
                .putQuestion("severity", NRouterDecisions.DecisionQuestion.rubric(
                        "Rate incident severity.",
                        List.of(
                                "0: Minor cosmetic issue.",
                                "1: Single-user workflow degradation.",
                                "2: Multi-region production 500 outage.")))
                .build();

        NRouterDecisions.DecisionResponse response = client.createDecision(request);

        System.out.println("Decision ID: " + response.id());
        for (Map.Entry<String, NRouterDecisions.DecisionAnswer> entry : response.answers().entrySet()) {
            NRouterDecisions.DecisionAnswer ans = entry.getValue();
            System.out.println(entry.getKey() + " -> type=" + ans.type()
                    + " confidence=" + ans.confidence()
                    + " probability=" + ans.probability()
                    + " choice=" + ans.choice()
                    + " score=" + ans.score());
        }
        System.out.println("Request ID: " + response.meta().requestId());
        System.out.println("Served model: " + response.meta().model());
        System.out.println(response.meta().cost() != null
                ? String.format("Exact cost: $%.6f", response.meta().cost())
                : "Cost status: " + response.meta().costStatus());
    }
}
