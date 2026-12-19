# TypeSafe Jev System One decision example via POST /v1/decisions.
# Run with: NROUTER_API_KEY=sk-nrouter-... Rscript sdks/r/demo/jev_system_one.R

library(nrouter)

client <- nrouter_client(
  base_url = Sys.getenv("NROUTER_BASE_URL", unset = nrouter_default_base_url())
)

req <- nrouter_decision_request(
  model = MODEL_TYPESAFE_JEV,
  input = "Production payment requests return HTTP 500 in two regions.",
  questions = list(
    page_oncall = nrouter_noul_question("Does this incident require immediate on-call paging?"),
    queue = nrouter_choice_question(
      "Route this incident to the owning queue.",
      list(
        sre_oncall = "Production outages and 5xx errors.",
        billing = "Invoice, payment settlement, or charge questions.",
        general_support = "General customer questions."
      )
    ),
    severity = nrouter_rubric_question(
      "Rate incident severity.",
      c(
        "0: Minor cosmetic issue.",
        "1: Single-user workflow degradation.",
        "2: Multi-region production 500 outage."
      )
    )
  )
)

response <- nrouter_create_decision(client, req)

cat("Decision ID:", response$body$id, "\n")
cat("Answers:", jsonlite::toJSON(response$body$answers, auto_unbox = TRUE), "\n")
cat("Request ID:", response$meta$request_id, "\n")
cat("Served model:", response$meta$model, "\n")
if (!is.null(response$meta$cost)) {
  cat(sprintf("Exact cost: $%.6f\n", response$meta$cost))
} else {
  cat("Cost status:", response$meta$cost_status, "\n")
}
