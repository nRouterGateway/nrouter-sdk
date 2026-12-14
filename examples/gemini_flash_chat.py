"""Google Gemini 3.7 Flash Chat Completion Example.

Demonstrates:
1. Setting and reading NROUTER_API_KEY
2. Initializing the nRouter Python client
3. Calling chat completion on Google Gemini 3.7 Flash (google/gemini-3.7-flash)
4. Fast response latency and exact list-price FinOps tracking via client.last_response
5. Referencing other served Gemini model constants

Usage:
    export NROUTER_API_KEY="sk-nrouter-your-key-here"
    python examples/gemini_flash_chat.py
"""

from __future__ import annotations

import os
import sys

# Ensure local package is discoverable when run directly from repository root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdks", "python"))

from nroutersdk import nRouter
from nroutersdk.models import (
    MODEL_GOOGLE_GEMINI_2_5_PRO,
    MODEL_GOOGLE_GEMINI_3_1_FLASH_LITE,
    MODEL_GOOGLE_GEMINI_3_5_FLASH,
    MODEL_GOOGLE_GEMINI_3_7_FLASH,
)


def main() -> None:
    # 1. Setting and reading NROUTER_API_KEY
    api_key = os.environ.get("NROUTER_API_KEY")
    if not api_key:
        print("Notice: NROUTER_API_KEY not found in environment.")
        print("To run against the live gateway: export NROUTER_API_KEY='sk-nrouter-...'\n")

    print("======================================================")
    print(f"Model: {MODEL_GOOGLE_GEMINI_3_7_FLASH}")
    print("Other served Gemini models:")
    print(f" - {MODEL_GOOGLE_GEMINI_3_5_FLASH}")
    print(f" - {MODEL_GOOGLE_GEMINI_3_1_FLASH_LITE}")
    print(f" - {MODEL_GOOGLE_GEMINI_2_5_PRO}")
    print("======================================================\n")

    # 2. Initializing nRouter client (reads NROUTER_API_KEY automatically if unset)
    with nRouter(
        api_key=api_key or "sk-nrouter-demo-virtual-key",
        base_url=os.environ.get("NROUTER_BASE_URL", "https://api.nrouter.ai/v1"),
    ) as client:
        try:
            # 3. Calling chat completion on Google Gemini 3.7 Flash
            print("Sending chat request to Google Gemini 3.7 Flash...")
            response = client.chat.completions.create(
                model=MODEL_GOOGLE_GEMINI_3_7_FLASH,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a concise engineering assistant.",
                    },
                    {
                        "role": "user",
                        "content": "Explain vector databases vs traditional relational databases in two short bullet points.",
                    },
                ],
                temperature=0.2,
                max_tokens=256,
            )

            assistant_reply = response.choices[0].message.content or ""
            print("\n--- Assistant Response ---")
            print(assistant_reply)

            # 4. Inspect automatic response metadata & FinOps tracking
            meta = client.last_response
            if meta:
                print("\n--- Request Observability & FinOps ---")
                print(f"Request ID:      {meta.request_id}")
                print(f"Served Model:    {meta.model or MODEL_GOOGLE_GEMINI_3_7_FLASH}")
                print(f"Gateway Latency: {meta.latency_ms} ms")
                print(
                    f"Tokens:          {meta.input_tokens} prompt + "
                    f"{meta.output_tokens} completion = {meta.total_tokens} total"
                )
                if meta.cost_status == "exact" and meta.cost is not None:
                    print(f"Settled Spend:   ${meta.cost:.6f} USD (Exact list price, 0% markup)")
                else:
                    print(f"Cost Status:     {meta.cost_status}")
        except Exception as exc:
            print(f"Inference error: {exc}")


if __name__ == "__main__":
    main()
