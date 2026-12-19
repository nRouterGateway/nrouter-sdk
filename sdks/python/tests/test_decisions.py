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


_NOUL = {"type": "noul", "instructions": "ok?"}


def _asking(question: Any, key: Any = "q") -> dict[str, Any]:
    return {"model": "m", "input": "hi", "questions": {key: question}}


def _options(n: int) -> dict[str, None]:
    return {f"o{i}": None for i in range(n)}


def _levels(n: int) -> list[str]:
    return [f"level {i}" for i in range(n)]


# One row per refusal in decisions.py; the pattern pins WHICH rule fired, since
# a class-only assertion passes when an earlier rule refuses for another reason.
_REFUSED = {
    "blank-model": ({**_asking(_NOUL), "model": " "}, "non-empty `model`"),
    "non-string-model": ({**_asking(_NOUL), "model": 7}, "non-empty `model`"),
    "blank-input": ({**_asking(_NOUL), "input": " "}, "`input` string must not be empty"),
    "empty-input-list": ({**_asking(_NOUL), "input": []}, "`input` array must not be empty"),
    "empty-state": (
        {"model": "m", "state": {}, "questions": {"q": _NOUL}},
        "`state` object must not be empty",
    ),
    "bytes-input": ({**_asking(_NOUL), "input": b"hi"}, "must be a non-empty string"),
    "list-questions": ({**_asking(_NOUL), "questions": [_NOUL]}, "requires a `questions` mapping"),
    "no-questions": ({**_asking(_NOUL), "questions": {}}, r"entries \(got 0\)"),
    "1001-questions": (
        {**_asking(_NOUL), "questions": {f"q{i}": _NOUL for i in range(1001)}},
        r"entries \(got 1001\)",
    ),
    "empty-key": (_asking(_NOUL, ""), "must be 1..=128 characters"),
    "long-key": (_asking(_NOUL, "k" * 129), "must be 1..=128 characters"),
    "non-string-key": (_asking(_NOUL, 1), "must be 1..=128 characters"),
    "non-mapping-question": (_asking("ok?"), "'q' must be a mapping"),
    "blank-instructions": (_asking({"type": "noul", "instructions": " "}), "non-empty `instructions`"),
    "unknown-type": (_asking({"type": "essay", "instructions": "x"}), "unsupported type 'essay'"),
    "three-noul-criteria": (
        _asking({**_NOUL, "criteria": {"a": "1", "b": "2", "c": "3"}}),
        r"\(noul\) criteria",
    ),
    "list-noul-criteria": (_asking({**_NOUL, "criteria": ["a", "b"]}), r"\(noul\) criteria"),
    "list-choice-criteria": (
        _asking({"type": "choice", "instructions": "p", "criteria": ["a", "b"]}),
        r"\(choice\) requires a `criteria` mapping",
    ),
    "256-options": (
        _asking({"type": "choice", "instructions": "p", "criteria": _options(256)}),
        r"criteria options \(got 256\)",
    ),
    "string-rubric-criteria": (
        _asking({"type": "rubric", "instructions": "r", "criteria": "low,high"}),
        r"\(rubric\) requires a `criteria` sequence",
    ),
    "256-levels": (
        _asking({"type": "rubric", "instructions": "r", "criteria": _levels(256)}),
        r"criteria levels \(got 256\)",
    ),
    "blank-level": (
        _asking({"type": "rubric", "instructions": "r", "criteria": ["low", " "]}),
        "entries must be non-empty strings",
    ),
    "one-level-score-alias": (
        _asking({"type": "score", "instructions": "r", "criteria": ["low"]}),
        r"\(score\) must define 2..=255",
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize(("kwargs", "pattern"), _REFUSED.values(), ids=_REFUSED.keys())
async def test_every_invalid_decision_is_refused_before_egress(kwargs, pattern):
    """covers: INV-MODEL-SERVING-SURFACE — sync and async share every refusal."""
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={})

    with nRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as client:
        with pytest.raises(nRouterConfigurationError, match=pattern):
            client.decisions.create(**kwargs)
    async with AsyncnRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    ) as async_client:
        with pytest.raises(nRouterConfigurationError, match=pattern):
            await async_client.decisions.create(**kwargs)
    assert sent == []


def test_decision_payload_carries_every_field_and_the_published_maxima():
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "dec", "object": "decision", "answers": {}})

    questions = {
        "k" * 128: {**_NOUL, "criteria": {"true": "yes", "false": "no"}},
        "nullable": {**_NOUL, "criteria": None},
        "pick": {"type": "choice", "instructions": "p", "criteria": _options(255)},
        "rate": {"type": "score", "instructions": "r", "criteria": _levels(255)},
    }
    parts = ({"type": "text", "text": "hi"}, "more")
    with nRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as client:
        client.decisions.create(
            model="m",
            input=parts,
            questions=questions,
            user="usr_1",
            metadata={"ticket": "T-1"},
            host="google",
            guardrails=["pii"],
            stream=None,
            future_field=1,
        )
        client.decisions.create(
            model="m",
            state=list(parts),
            questions={f"q{i}": _NOUL for i in range(1000)},
        )
    assert bodies[0] == {
        "stream": None,
        "future_field": 1,
        "model": "m",
        "input": list(parts),
        "questions": questions,
        "user": "usr_1",
        "metadata": {"ticket": "T-1"},
        "nrouter_host": "google",
        "nrouter_guardrails": ["pii"],
    }
    assert bodies[1]["state"] == list(parts)
    assert "input" not in bodies[1]
    assert len(bodies[1]["questions"]) == 1000


def test_decision_post_is_never_retried():
    """covers: INV-RETRY-TIMEOUT-FAILOVER — a billed POST is sent exactly once."""
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": {"type": "server_error", "message": "busy"}})

    with nRouter(
        api_key="sk-nrouter-test",
        base_url="https://gateway.example/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as client:
        with pytest.raises(Exception) as caught:
            client.decisions.create(**_asking(_NOUL))
    assert getattr(caught.value, "status_code", None) == 503
    assert calls == 1
