"""TypeSafe Jev System One Decision Model Example.

Demonstrates:
1. Setting and reading NROUTER_API_KEY
2. Initializing the nRouter Python client
3. Calling System One rapid classification/decision via POST /v1/decisions
   (``client.decisions.create()``) on TypeSafe Jev (``typesafe/jev``)
4. Structured ``noul``, ``choice``, and ``rubric`` answers with probabilities
5. Low-latency performance and exact cost settlement via ``client.last_response``

Usage:
    export NROUTER_API_KEY="sk-nrouter-your-key-here"
    python sdks/python/examples/typesafe_system_one.py
"""

from __future__ import annotations

import json
import os
import sys

# Ensure local package is discoverable when run directly from directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nroutersdk import MODEL_TYPESAFE_JEV, nRouter


def main() -> None:
    # 1. Setting and reading NROUTER_API_KEY
    api_key = os.environ.get("NROUTER_API_KEY")
    if not api_key:
        print("Set NROUTER_API_KEY before running this live example.", file=sys.stderr)
        raise SystemExit(1)

    print("======================================================")
    print(f"Model: {MODEL_TYPESAFE_JEV} (TypeSafe AI Jev System One)")
    print("======================================================\n")

    incoming_ticket = {
        "ticket_id": "TCK-8821",
        "customer_tier": "enterprise",
        "subject": "Production API returning 500 on all payment settlement endpoints",
        "affected_regions": ["us-east-1", "eu-west-1"],
        "reported_severity": "urgent",
    }

    print("Incoming support ticket for automated triage & routing:")
    print(json.dumps(incoming_ticket, indent=2))

    # 2. Initializing nRouter client (reads NROUTER_API_KEY automatically if unset)
    with nRouter(
        api_key=api_key,
        base_url=os.environ.get("NROUTER_BASE_URL", "https://api.nrouter.ai/v1"),
    ) as client:
        try:
            # 3. Calling System One classification/decision on POST /v1/decisions
            print("\nSending triage decision request to TypeSafe Jev System One...")
            decision = client.decisions.create(
                model=MODEL_TYPESAFE_JEV,
                state=incoming_ticket,
                questions={
                    "page_oncall": {
                        "type": "noul",
                        "instructions": "Does this ticket require immediate on-call paging?",
                    },
                    "assigned_queue": {
                        "type": "choice",
                        "instructions": "Route this incident to the owning engineering queue.",
                        "criteria": {
                            "SRE_ONCALL": "Production outages, 5xx errors, or region failures.",
                            "BILLING_ENG": "Invoice, settlement reconciliation, or Stripe charges.",
                            "GENERAL_SUPPORT": "Account questions or non-urgent product inquiries.",
                        },
                    },
                    "priority_level": {
                        "type": "rubric",
                        "instructions": "Rate incident severity from 0 (low) to 3 (P0 critical).",
                        "criteria": [
                            "0: P3 cosmetic issue or question.",
                            "1: P2 degraded non-critical workflow.",
                            "2: P1 major degradation affecting single tenant.",
                            "3: P0 production outage across regions.",
                        ],
                    },
                },
            )

            # 4. Output classification & decision results
            print("\n--- System One Triage Decision ---")
            print(f"Decision ID:    {decision['id']}")
            print(f"Answers:        {json.dumps(decision['answers'], indent=2)}")

            # 5. Inspect automatic response metadata & FinOps tracking
            meta = client.last_response
            if meta:
                print("\n--- Request Observability & FinOps ---")
                print(f"Request ID:      {meta.request_id}")
                print(f"Served Model:    {meta.model or MODEL_TYPESAFE_JEV}")
                print(f"Gateway Latency: {meta.latency_ms} ms")
                print(
                    f"Tokens:          {meta.input_tokens} prompt + "
                    f"{meta.output_tokens} completion = {meta.total_tokens} total"
                )
                if meta.cost_status == "exact" and meta.cost is not None:
                    print(f"Settled Spend:   ${meta.cost:.6f} USD")
                else:
                    print(f"Cost Status:     {meta.cost_status}")
        except Exception as exc:
            print(f"Inference error: {exc}")


if __name__ == "__main__":
    main()
