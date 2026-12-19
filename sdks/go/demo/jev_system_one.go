//go:build ignore

// TypeSafe Jev System One decision example via POST /v1/decisions.
//
// Usage: NROUTER_API_KEY=sk-nrouter-... go run sdks/go/demo/jev_system_one.go
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"

	"github.com/nRouterGateway/nrouter-sdk/sdks/go/v3"
)

func main() {
	client, err := nrouter.NewFromEnv()
	if err != nil {
		log.Fatal(err)
	}

	response, err := client.CreateDecision(context.Background(), nrouter.DecisionRequest{
		Model: nrouter.MODEL_TYPESAFE_JEV,
		Input: "Production payment requests return HTTP 500 in two regions.",
		Questions: map[string]nrouter.DecisionQuestion{
			"page_oncall": nrouter.NewNoulQuestion("Does this incident require immediate on-call paging?"),
			"queue": nrouter.NewChoiceQuestion("Route this incident to the owning queue.", map[string]string{
				"sre_oncall":      "Production outages and 5xx errors.",
				"billing":         "Invoice, payment settlement, or charge questions.",
				"general_support": "General customer questions.",
			}),
			"severity": nrouter.NewRubricQuestion("Rate incident severity.", []string{
				"0: Minor cosmetic issue.",
				"1: Single-user workflow degradation.",
				"2: Multi-region production 500 outage.",
			}),
		},
	})
	if err != nil {
		log.Fatal(err)
	}

	encoded, _ := json.MarshalIndent(response.Body.Answers, "", "  ")
	fmt.Println("Decision ID:", response.Body.ID)
	fmt.Println("Answers:", string(encoded))
	fmt.Println("Request ID:", response.Meta.RequestID)
	fmt.Println("Served model:", response.Meta.Model)
	if response.Meta.Cost != nil {
		fmt.Printf("Exact cost: $%.6f\n", *response.Meta.Cost)
	} else {
		fmt.Println("Cost status:", response.Meta.CostStatus)
	}
}
