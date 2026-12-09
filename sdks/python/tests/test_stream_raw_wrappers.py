"""Typed in-band stream errors through the raw and streaming response wrappers.

`client.chat.completions.create(stream=True)` already types a terminal
`event: error` frame. The same stream is also reachable through
`.with_raw_response` and `.with_streaming_response`, whose `.parse()` builds the
stream on its own; a guardrail cut there must raise the same typed error, with
the request id from the response headers (covers: SDK-12, SDK-30).
"""

from __future__ import annotations

import asyncio

try:
    import openai._base_client as _obc

    httpx = _obc.httpx
except (ImportError, AttributeError):
    try:
        import httpx
    except ImportError:
        import httpx2 as httpx
import pytest

from nroutersdk import AsyncnRouter, nRouter
from nroutersdk._errors import nRouterGuardrailBlockedError, nRouterRequestError

KEY = "sk-nrouter-" + "t" * 32
BASE = "https://api.nrouter.ai/v1"

BLOCKED = (
    'data: {"id":"c1","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"Hel"}}]}\n\n'
    'event: error\ndata: {"error":{"code":"guardrail_blocked","message":"output withheld by a guardrail",'
    '"type":"guardrail_blocked"}}\n\n'
)
MISCONFIGURED = (
    'event: error\ndata: {"error":{"type":"guardrail_misconfigured",'
    '"message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; fix it in the dashboard"}}\n\n'
)


def _handler(payload: str, request_id: str):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": request_id,
                "x-nr-guardrails": "blocked",
            },
            content=payload.encode("utf-8"),
        )

    return handler


def _sync_client(payload: str, request_id: str) -> nRouter:
    return nRouter(
        api_key=KEY,
        base_url=BASE,
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(_handler(payload, request_id))),
    )


def _async_client(payload: str, request_id: str) -> AsyncnRouter:
    return AsyncnRouter(
        api_key=KEY,
        base_url=BASE,
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(_handler(payload, request_id))),
    )


def _chat_kwargs() -> dict:
    return {
        "model": "nrouter/auto",
        "messages": [{"role": "user", "content": "hi"}],
        "stream": True,
    }


def _responses_kwargs() -> dict:
    return {"model": "nrouter/auto", "input": "hi", "stream": True}


def _drain(stream) -> None:
    for _ in stream:
        pass


async def _adrain(stream) -> None:
    async for _ in stream:
        pass


@pytest.mark.parametrize("route", ["chat", "responses"])
def test_with_raw_response_stream_guardrail_cut_is_typed(route: str) -> None:
    with _sync_client(BLOCKED, "req_raw_cut") as c:
        resource = c.chat.completions if route == "chat" else c.responses
        kwargs = _chat_kwargs() if route == "chat" else _responses_kwargs()
        raw = resource.with_raw_response.create(**kwargs)
        with pytest.raises(nRouterGuardrailBlockedError) as caught:
            _drain(raw.parse())
        assert caught.value.request_id == "req_raw_cut"


@pytest.mark.parametrize("route", ["chat", "responses"])
def test_with_streaming_response_stream_guardrail_cut_is_typed(route: str) -> None:
    with _sync_client(BLOCKED, "req_streaming_cut") as c:
        resource = c.chat.completions if route == "chat" else c.responses
        kwargs = _chat_kwargs() if route == "chat" else _responses_kwargs()
        with resource.with_streaming_response.create(**kwargs) as response:
            with pytest.raises(nRouterGuardrailBlockedError) as caught:
                _drain(response.parse())
        assert caught.value.request_id == "req_streaming_cut"


def test_with_raw_response_type_only_misconfigured_frame_is_a_request_error() -> None:
    with _sync_client(MISCONFIGURED, "req_raw_misconfigured") as c:
        raw = c.chat.completions.with_raw_response.create(**_chat_kwargs())
        with pytest.raises(nRouterRequestError) as caught:
            _drain(raw.parse())
        assert type(caught.value) is nRouterRequestError
        assert caught.value.code == "guardrail_misconfigured"


@pytest.mark.parametrize("route", ["chat", "responses"])
def test_async_with_raw_response_stream_guardrail_cut_is_typed(route: str) -> None:
    async def run() -> None:
        async with _async_client(BLOCKED, "req_async_raw_cut") as c:
            resource = c.chat.completions if route == "chat" else c.responses
            kwargs = _chat_kwargs() if route == "chat" else _responses_kwargs()
            raw = await resource.with_raw_response.create(**kwargs)
            with pytest.raises(nRouterGuardrailBlockedError) as caught:
                await _adrain(raw.parse())
            assert caught.value.request_id == "req_async_raw_cut"

    asyncio.run(run())


@pytest.mark.parametrize("route", ["chat", "responses"])
def test_async_with_streaming_response_stream_guardrail_cut_is_typed(route: str) -> None:
    async def run() -> None:
        async with _async_client(BLOCKED, "req_async_streaming_cut") as c:
            resource = c.chat.completions if route == "chat" else c.responses
            kwargs = _chat_kwargs() if route == "chat" else _responses_kwargs()
            async with resource.with_streaming_response.create(**kwargs) as response:
                with pytest.raises(nRouterGuardrailBlockedError) as caught:
                    await _adrain(await response.parse())
            assert caught.value.request_id == "req_async_streaming_cut"

    asyncio.run(run())
