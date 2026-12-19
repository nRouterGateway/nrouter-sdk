use nrouter::http::Client;
use nrouter::{DecisionQuestion, DecisionRequest, MODEL_TYPESAFE_JEV};
use std::collections::BTreeMap;

#[tokio::main]
async fn main() {
    let client = Client::from_env().expect("Set NROUTER_API_KEY before running.");
    let mut questions = BTreeMap::new();
    questions.insert(
        "page_oncall".into(),
        DecisionQuestion::Noul {
            instructions: "Does this incident require immediate on-call paging?".into(),
            criteria: None,
        },
    );
    questions.insert(
        "queue".into(),
        DecisionQuestion::Choice {
            instructions: "Route this incident to the owning engineering queue.".into(),
            criteria: BTreeMap::from([
                ("sre_oncall".into(), Some("Production outages and 5xx errors.".into())),
                ("billing".into(), Some("Invoice or payment settlement issues.".into())),
                ("general_support".into(), Some("General customer questions.".into())),
            ]),
        },
    );
    questions.insert(
        "severity".into(),
        DecisionQuestion::Rubric {
            instructions: "Rate incident severity.".into(),
            criteria: vec![
                "0: Minor cosmetic issue.".into(),
                "1: Single-user workflow degradation.".into(),
                "2: Multi-region production 500 outage.".into(),
            ],
        },
    );

    let response = client
        .create_decision(&DecisionRequest {
            model: MODEL_TYPESAFE_JEV.into(),
            input: Some(serde_json::json!(
                "Production payment requests return HTTP 500 in two regions."
            )),
            questions,
            ..Default::default()
        })
        .await
        .expect("nRouter decision request failed");

    println!("Decision ID: {}", response.body.id);
    println!("Answers: {:?}", response.body.answers);
    println!("Request ID: {:?}", response.meta.request_id);
    println!("Served model: {:?}", response.meta.model);
    match response.meta.cost {
        Some(cost) => println!("Exact cost: ${cost:.6}"),
        None => println!("Cost status: {:?}", response.meta.cost_status),
    }
}
