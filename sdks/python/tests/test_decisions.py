from __future__ import annotations

import json
from typing import Any

import httpx2 as httpx
import pytest

from nroutersdk import (
    AsyncnRouter,
    nRouter,
    nRouterConfigurationError,
    nRouterGuardrailBlockedError,
)


def test_decisions_create_sync_round_trip():
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            headers={
                "x-nr-request-id": "req_py_dec_1",
                "x-nr-request-cost": "0.000031",
                "x-nr-cost-status": "exact",
                "x-nr-model": "google/gemini-decision-1",
                "x-nr-host": "google",
                "x-nr-guardrails": "pass",
            },
            json={
                "id": "dec_py_1",
                "object": "decision",
                "model": "google/gemini-decision-1",
                "answers": {
                    "is_damaged": {"type": "noul", "probability": 0.98, "confidence": 0.99},
                    "queue": {
                        "type": "choice",
                        "choice": "replacements",
                        "probabilities": {"billing": 0.01, "replacements": 0.98, "general": 0.01},
                        "confidence": 0.97,
                    },
                    "severity": {
                        "type": "rubric",
                        "score": 1.94,
                        "probabilities": {"0": 0.01, "1": 0.04, "2": 0.95},
                        "confidence": 0.95,
                    },
                },
                "usage": {
                    "input_tokens": 312,
                    "output_tokens": 0,
                    "total_tokens": 312,
                    "cached_input_tokens": 0,
                },
            },
        )

    client = nRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    try:
        res = client.decisions.create(
            model="google/gemini-decision-1",
            input="Order #8841 arrived with a cracked ceramic handle.",
            questions={
                "is_damaged": {"type": "noul", "instructions": "Physically damaged?"},
                "queue": {
                    "type": "choice",
                    "instructions": "Route ticket.",
                    "criteria": {
                        "billing": "Billing inquiry",
                        "replacements": "Damaged item",
                        "general": "General question",
                    },
                },
                "severity": {
                    "type": "rubric",
                    "instructions": "Rate severity.",
                    "criteria": ["0: None", "1: Cosmetic", "2: Structural"],
                },
            },
            host="google",
            guardrails=["pii-redact"],
        )
        assert seen["method"] == "POST"
        assert seen["path"] == "/v1/decisions"
        assert seen["body"]["nrouter_host"] == "google"
        assert seen["body"]["nrouter_guardrails"] == ["pii-redact"]
        assert res["object"] == "decision"
        assert res["answers"]["queue"]["choice"] == "replacements"
        assert client.last_response is not None
        assert client.last_response.request_id == "req_py_dec_1"
        assert client.last_response.host == "google"
    finally:
        client.close()


def test_decisions_create_validation_refuses_pre_egress():
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"id": "dec_1", "object": "decision", "answers": {}})

    client = nRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    try:
        with pytest.raises(nRouterConfigurationError):
            client.decisions.create(
                model="typesafe/jev",
                input="a",
                state="b",
                questions={"q": {"type": "noul", "instructions": "ok?"}},
            )
        with pytest.raises(nRouterConfigurationError):
            client.decisions.create(
                model="typesafe/jev",
                questions={"q": {"type": "noul", "instructions": "ok?"}},
            )
        with pytest.raises(nRouterConfigurationError):
            client.decisions.create(
                model="typesafe/jev",
                input="a",
                questions={"q": {"type": "choice", "instructions": "pick", "criteria": {"only": "1"}}},
            )
        with pytest.raises(nRouterConfigurationError):
            client.decisions.create(
                model="typesafe/jev",
                input="a",
                questions={"q": {"type": "rubric", "instructions": "rate", "criteria": ["only"]}},
            )
        with pytest.raises(nRouterConfigurationError):
            client.decisions.create(
                model="typesafe/jev",
                input="a",
                questions={"q": {"type": "noul", "instructions": "ok?"}},
                stream=True,
            )
        assert calls == 0
    finally:
        client.close()


@pytest.mark.asyncio
async def test_decisions_create_async_and_guardrail_error():
    def handler(request: httpx.Request) -> httpx.Response:
        if json.loads(request.content.decode("utf-8")).get("state") == "blocked":
            return httpx.Response(
                400,
                headers={"x-nr-request-id": "req_py_block", "x-nr-guardrails": "blocked"},
                json={"error": {"type": "guardrail_blocked", "code": "guardrail_blocked", "message": "blocked"}},
            )
        return httpx.Response(
            200,
            headers={"x-nr-request-id": "req_py_async"},
            json={
                "id": "dec_async",
                "object": "decision",
                "model": "typesafe/jev",
                "answers": {"ok": {"type": "noul", "probability": 0.9, "confidence": 0.9}},
                "usage": {"input_tokens": 10, "output_tokens": 0, "total_tokens": 10},
            },
        )

    client = AsyncnRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    try:
        res = await client.decisions.create(
            model="typesafe/jev",
            state={"ticket_id": "TCK-1"},
            questions={"ok": {"type": "noul", "instructions": "urgent?"}},
        )
        assert res["id"] == "dec_async"
        assert client.last_response is not None
        assert client.last_response.request_id == "req_py_async"

        with pytest.raises(nRouterGuardrailBlockedError):
            await client.decisions.create(
                model="typesafe/jev",
                state="blocked",
                questions={"ok": {"type": "noul", "instructions": "urgent?"}},
            )
    finally:
        await client.close()
