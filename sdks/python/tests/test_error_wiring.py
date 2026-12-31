"""Proof that the typed errors are WIRED, not merely defined.

`tests/test_errors.py` calls `_maybe_raise_nrouter_error` directly, so it would
pass unchanged even if nothing ever called that function — which is exactly the
2.0.2 defect: the mapper was correct-looking, exported, documented, and dead.

These tests drive a real client through a stubbed transport and assert on what
a CUSTOMER receives, so deleting the `_make_status_error` override turns them
red.
"""

from __future__ import annotations

try:
    import openai._base_client as _obc
    httpx = _obc.httpx
except (ImportError, AttributeError):
    try:
        import httpx
    except ImportError:
        import httpx2 as httpx
import pytest

from nroutersdk import (
    AsyncnRouter,
    is_retryable,
    nRouterAuthenticationError,
    nRouterCreditError,
    nRouterError,
    nRouterGuardrailBlockedError,
    nRouterNotFoundError,
    nRouterRateLimitError,
    nRouterServiceError,
    nRouter,
)

KEY = "sk-nrouter-test-only-not-a-real-key"


def gateway(status: int, message: str, headers: dict | None = None) -> httpx.MockTransport:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status,
            headers=headers or {},
            json={"error": {"type": "gateway_error", "message": message}},
        )

    return httpx.MockTransport(handler)


def client(status: int, message: str, headers: dict | None = None) -> nRouter:
    return nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=gateway(status, message, headers)),
        max_retries=0,
    )


def chat(c: nRouter):
    return c.chat.completions.create(
        model="gpt-5.5",
        messages=[{"role": "user", "content": "hi"}],
        max_completion_tokens=16,
    )


@pytest.mark.parametrize(
    ("status", "message", "expected"),
    [
        (400, "blocked by guardrail 'pii'", nRouterGuardrailBlockedError),
        (401, "unauthorized", nRouterAuthenticationError),
        (402, "insufficient credits", nRouterCreditError),
        (404, "unknown model: gpt-9", nRouterNotFoundError),
        (429, "rate limit exceeded", nRouterRateLimitError),
        (500, "a backend service is temporarily unavailable", nRouterServiceError),
    ],
)
def test_a_real_call_raises_the_typed_error(status, message, expected):
    with client(status, message) as c:
        with pytest.raises(expected) as caught:
            chat(c)
    assert str(caught.value) == message


def test_a_401_carries_the_gateway_auth_reason():
    """`unauthorized` alone sends people to regenerate a key that was fine; the
    reason names the actual refusal (measured: `key_route_not_allowed` when a
    key's endpoint scope does not cover the path)."""
    with client(401, "unauthorized", {"x-nr-auth-reason": "key_route_not_allowed"}) as c:
        with pytest.raises(nRouterAuthenticationError) as caught:
            chat(c)
    assert caught.value.auth_reason == "key_route_not_allowed"


def test_a_429_reports_the_measured_limit_source_not_a_guess():
    with client(429, "budget exhausted", {"x-nr-limit-source": "budget"}) as c:
        with pytest.raises(nRouterRateLimitError) as caught:
            chat(c)
    assert caught.value.limit_source == "budget"
    assert is_retryable(caught.value)


def test_repeated_failure_cooldown_exposes_reason_and_wait_without_retrying():
    attempts = 0
    message = "This request repeatedly failed: use a supported output format."

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(
            429,
            headers={"x-nr-limit-source": "repeated_failure", "retry-after": "60"},
            json={"error": {"code": "repeated_failed_request", "message": message}},
        )

    with nRouter(api_key=KEY, http_client=httpx.Client(transport=httpx.MockTransport(handler))) as c:
        with pytest.raises(nRouterRateLimitError) as caught:
            chat(c)

    assert attempts == 1
    assert caught.value.status_code == 429
    assert caught.value.code == "repeated_failed_request"
    assert caught.value.limit_source == "repeated_failure"
    assert caught.value.retry_after == 60
    assert str(caught.value) == message
    assert not is_retryable(caught.value)


def test_a_402_budget_exceeded_code_wires_to_budget_exceeded_error():
    from nroutersdk import nRouterBudgetExceededError

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            402,
            headers={"x-nr-request-id": "req-b402", "x-nr-limit-source": "budget"},
            json={
                "error": {
                    "message": "Key budget exceeded",
                    "type": "budget_exceeded",
                    "code": "budget_exceeded",
                }
            },
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    with c:
        with pytest.raises(nRouterBudgetExceededError) as caught:
            chat(c)
    assert type(caught.value) is nRouterBudgetExceededError
    assert caught.value.code == "budget_exceeded"
    assert caught.value.limit_source == "budget"
    assert caught.value.request_id == "req-b402"


@pytest.mark.parametrize(
    ("model", "message"),
    [
        (
            "deepseek/deepseek-v4.1-flash",
            "This model isn't covered by your promotional credit ($19.95). "
            "Your paid balance is $0.00. Choose a Promo model or add credit.",
        ),
        (
            "nrouter/auto",
            "Automatic routing doesn't use promotional credit. You have $19.95 in promotional credit. "
            "Your paid balance is $0.00. Call openai/gpt-6.3-astra directly or add credit.",
        ),
        (
            "openai/gpt-6.3-astra",
            "insufficient credits: 0.0000 available, 0.0500 required",
        ),
    ],
    ids=["uncovered-model", "auto", "paid-only"],
)
def test_insufficient_credits_preserves_the_gateway_message_without_retrying(model, message):
    from nroutersdk import is_retryable

    attempts = 0
    code = "insufficient_credits"
    request_id = "req-promo-credit-refusal"

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(
            402,
            headers={"x-nr-request-id": request_id, "x-nr-limit-source": "budget"},
            json={"error": {"type": "gateway_error", "code": code, "message": message}},
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with c, pytest.raises(nRouterCreditError) as caught:
        c.chat.completions.create(model=model, messages=[{"role": "user", "content": "hi"}])

    error = caught.value
    assert (error.status_code, error.code, str(error)) == (402, code, message)
    assert error.request_id == request_id
    assert error.meta.limit_source == "budget"
    assert not is_retryable(error)
    assert attempts == 1


def test_an_unclassified_status_still_raises_the_openai_error():
    from openai import APIStatusError

    with client(418, "teapot") as c:
        with pytest.raises(APIStatusError):
            chat(c)


@pytest.mark.asyncio
async def test_the_async_client_types_errors_too():
    c = AsyncnRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.AsyncClient(transport=gateway(402, "insufficient credits")),
        max_retries=0,
    )
    with pytest.raises(nRouterCreditError):
        await c.chat.completions.create(
            model="gpt-5.5",
            messages=[{"role": "user", "content": "hi"}],
            max_completion_tokens=16,
        )
    await c.close()


@pytest.mark.parametrize(
    "code",
    [
        "model_denied_by_org",
        "model_denied_by_team",
        "model_denied_by_key",
        "model_not_on_key_host",
        "host_not_allowed_for_key",
    ],
)
def test_a_403_model_deny_code_keeps_its_code_and_status(code):
    """The deny-list refusals are 403s with no dedicated class: the base error
    carries the stable code and the status, so a caller can branch on them."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"error": {"type": "gateway_error", "message": "model denied", "code": code}},
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    with c:
        with pytest.raises(nRouterError) as caught:
            chat(c)
    assert caught.value.code == code
    assert caught.value.status_code == 403


def _region_refusals():
    import json
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[3] / "conformance" / "fixtures" / "region-refusals.json"
    return json.loads(fixture.read_text(encoding="utf-8"))["refusals"]


@pytest.mark.parametrize("refusal", _region_refusals(), ids=lambda r: r["body"]["error"]["code"])
def test_a_region_refusal_raises_its_own_error(refusal):
    from nroutersdk import is_retryable, nRouterRegionUnavailableError

    code = refusal["body"]["error"]["code"]
    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(refusal["status"], headers=refusal["headers"], json=refusal["body"])
            )
        ),
        max_retries=0,
    )
    with c, pytest.raises(nRouterRegionUnavailableError) as caught:
        chat(c)
    assert (caught.value.code, caught.value.status_code) == (code, 403)
    assert caught.value.request_id == refusal["headers"]["x-nr-request-id"]
    assert not is_retryable(caught.value)


def test_nrouter_auto_wire_forwards_options_parses_headers_and_raises_cost_band_unsatisfiable():
    import json
    from nroutersdk import is_retryable, nRouterRequestError

    seen = {}

    def ok_handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            headers={
                "x-nr-request-id": "req-auto-py",
                "x-nr-routing": "auto",
                "x-nr-model": "deepseek/deepseek-chat",
                "x-nr-funding-source": "credits",
            },
            json={
                "id": "chatcmpl-auto-py",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "routed"},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(ok_handler)),
        max_retries=0,
    )
    with c:
        res = c.chat.completions.create(
            model="nrouter/auto",
            messages=[{"role": "user", "content": "route me"}],
            extra_body={
                "nrouter_optimize": "cost",
                "nrouter_cost_band": "low",
                "nrouter_fallbacks": ["gpt-4o-mini", "claude-haiku-4-5"],
            },
        )
        assert res.choices[0].message.content == "routed"
        assert seen["path"] == "/v1/chat/completions"
        assert seen["body"]["model"] == "nrouter/auto"
        assert seen["body"]["nrouter_optimize"] == "cost"
        assert seen["body"]["nrouter_cost_band"] == "low"
        assert seen["body"]["nrouter_fallbacks"] == ["gpt-4o-mini", "claude-haiku-4-5"]
        assert c.last_response is not None
        assert c.last_response.model == "deepseek/deepseek-chat"
        assert c.last_response.funding_source == "credits"

    def err_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            headers={"x-nr-request-id": "req-band-py"},
            json={
                "error": {
                    "type": "invalid_request_error",
                    "code": "cost_band_unsatisfiable",
                    "message": "no model satisfies low band",
                }
            },
        )

    c_err = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(err_handler)),
        max_retries=0,
    )
    with c_err:
        with pytest.raises(nRouterRequestError) as caught:
            c_err.chat.completions.create(
                model="nrouter/auto",
                messages=[{"role": "user", "content": "route me"}],
                extra_body={"nrouter_cost_band": "low"},
            )
    assert caught.value.code == "cost_band_unsatisfiable"
    assert caught.value.status_code == 400
    assert is_retryable(caught.value) is False


def test_nrouter_auto_streaming_preserves_routing_and_funding_headers():
    # AUTO-55, COST-16, COST-50, ARS-41..44
    import json

    seen = {}
    sse_payload = (
        'data: {"id":"chatcmpl-auto-stream","object":"chat.completion.chunk",'
        '"choices":[{"index":0,"delta":{"content":"hello "}}]}\n\n'
        'data: {"id":"chatcmpl-auto-stream","object":"chat.completion.chunk",'
        '"choices":[{"index":0,"delta":{"content":"auto"},"finish_reason":"stop"}]}\n\n'
        "data: [DONE]\n\n"
    ).encode("utf-8")

    def stream_handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req-auto-stream-py",
                "x-nr-model": "deepseek/deepseek-chat",
                "x-nr-routing": "direct",
                "x-nr-attempts": "1",
                "x-nr-funding-source": "allowance",
            },
            content=sse_payload,
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(stream_handler)),
        max_retries=0,
    )
    with c:
        stream = c.chat.completions.create(
            model="nrouter/auto",
            messages=[{"role": "user", "content": "stream me"}],
            stream=True,
            extra_body={
                "nrouter_optimize": "cost",
                "nrouter_cost_band": "low",
                "nrouter_fallbacks": ["gpt-4o-mini"],
            },
        )
        text = "".join(
            chunk.choices[0].delta.content or ""
            for chunk in stream
            if chunk.choices
        )
        assert text == "hello auto"
        assert seen["path"] == "/v1/chat/completions"
        assert seen["body"]["stream"] is True
        assert seen["body"]["model"] == "nrouter/auto"
        assert seen["body"]["nrouter_optimize"] == "cost"
        assert seen["body"]["nrouter_cost_band"] == "low"
        assert seen["body"]["nrouter_fallbacks"] == ["gpt-4o-mini"]
        assert c.last_response is not None
        assert c.last_response.request_id == "req-auto-stream-py"
        assert c.last_response.model == "deepseek/deepseek-chat"
        assert c.last_response.routing == "direct"
        assert c.last_response.attempts == 1
        assert c.last_response.funding_source == "allowance"


def test_nrouter_auto_messages_and_responses_forward_options_and_headers():
    # AUTO-55, COST-16, COST-50, ARS-41..44
    import json

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen.append((request.url.path, body))
        if request.url.path == "/v1/messages":
            return httpx.Response(
                200,
                headers={
                    "x-nr-request-id": "req-auto-msg-py",
                    "x-nr-model": "claude-haiku-4-5",
                    "x-nr-routing": "direct",
                    "x-nr-attempts": "1",
                    "x-nr-funding-source": "credits",
                },
                json={
                    "id": "msg_auto_py",
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "text", "text": "routed message"}],
                    "usage": {"input_tokens": 3, "output_tokens": 2},
                },
            )
        return httpx.Response(
            200,
            headers={
                "x-nr-request-id": "req-auto-resp-py",
                "x-nr-model": "gpt-5.4-mini",
                "x-nr-routing": "fallback:1",
                "x-nr-attempts": "2",
                "x-nr-funding-source": "byok",
            },
            json={
                "id": "resp_auto_py",
                "object": "response",
                "created_at": 1,
                "status": "completed",
                "model": "gpt-5.4-mini",
                "output": [],
            },
        )

    c = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        max_retries=0,
    )
    with c:
        msg_res = c.messages.create(
            model="nrouter/auto",
            messages=[{"role": "user", "content": "route me"}],
            max_tokens=64,
            nrouter_optimize="cost",
            nrouter_cost_band="low",
        )
        assert msg_res["id"] == "msg_auto_py"
        assert c.last_response is not None
        assert c.last_response.request_id == "req-auto-msg-py"
        assert c.last_response.model == "claude-haiku-4-5"
        assert c.last_response.routing == "direct"
        assert c.last_response.attempts == 1
        assert c.last_response.funding_source == "credits"

        resp_res = c.responses.create(
            model="nrouter/auto",
            input="route me",
            extra_body={
                "nrouter_optimize": "cost",
                "nrouter_cost_band": "low",
            },
        )
        assert resp_res.id == "resp_auto_py"
        assert c.last_response is not None
        assert c.last_response.request_id == "req-auto-resp-py"
        assert c.last_response.model == "gpt-5.4-mini"
        assert c.last_response.routing == "fallback:1"
        assert c.last_response.attempts == 2
        assert c.last_response.funding_source == "byok"

    assert len(seen) == 2
    assert seen[0][0] == "/v1/messages"
    assert seen[0][1]["model"] == "nrouter/auto"
    assert seen[0][1]["nrouter_optimize"] == "cost"
    assert seen[0][1]["nrouter_cost_band"] == "low"
    assert seen[1][0] == "/v1/responses"
    assert seen[1][1]["model"] == "nrouter/auto"
    assert seen[1][1]["nrouter_optimize"] == "cost"
    assert seen[1][1]["nrouter_cost_band"] == "low"


def test_nrouter_auto_image_input_unsupported_and_byok_credential_unavailable_wire_errors():
    # AUTO-14 (400 image_input_unsupported), AUTO-70 (409 byok_credential_unavailable)
    from nroutersdk import is_retryable, nRouterRequestError

    def img_err_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            headers={"x-nr-request-id": "req-img-400"},
            json={
                "error": {
                    "type": "invalid_request_error",
                    "code": "image_input_unsupported",
                    "message": "no model available for automatic routing accepts image input",
                }
            },
        )

    c_img = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(img_err_handler)),
        max_retries=0,
    )
    with c_img:
        with pytest.raises(nRouterRequestError) as img_caught:
            c_img.chat.completions.create(
                model="nrouter/auto",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "describe this image"},
                            {
                                "type": "image_url",
                                "image_url": {"url": "data:image/png;base64,AAAA"},
                            },
                        ],
                    }
                ],
            )
    assert img_caught.value.code == "image_input_unsupported"
    assert img_caught.value.status_code == 400
    assert img_caught.value.request_id == "req-img-400"
    assert is_retryable(img_caught.value) is False

    def byok_err_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            headers={"x-nr-request-id": "req-byok-409"},
            json={
                "error": {
                    "type": "gateway_error",
                    "code": "byok_credential_unavailable",
                    "message": "saved provider key is unavailable and credit fallback is disabled",
                }
            },
        )

    c_byok = nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(byok_err_handler)),
        max_retries=0,
    )
    with c_byok:
        with pytest.raises(nRouterError) as byok_caught:
            c_byok.chat.completions.create(
                model="nrouter/auto",
                messages=[{"role": "user", "content": "hello"}],
            )
    assert type(byok_caught.value) is nRouterError
    assert byok_caught.value.code == "byok_credential_unavailable"
    assert byok_caught.value.status_code == 409
    assert byok_caught.value.request_id == "req-byok-409"
    assert is_retryable(byok_caught.value) is False


def test_stream_guardrail_cut_raises_typed_error_chat_sync():
    payload = (
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m",'
        '"choices":[{"index":0,"delta":{"content":"hel"},"finish_reason":null}]}\n\n'
        'event: error\ndata: {"error":{"code":"guardrail_blocked",'
        '"message":"response withheld by a guardrail","type":"guardrail_blocked"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_cut_1",
                "x-nr-guardrails": "pass",
            },
            content=payload.encode("utf-8"),
        )

    with nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as c:
        stream = c.chat.completions.create(
            model="m", messages=[{"role": "user", "content": "hi"}], stream=True
        )
        iterator = iter(stream)
        assert next(iterator).choices[0].delta.content == "hel"
        with pytest.raises(nRouterGuardrailBlockedError) as caught:
            for _chunk in iterator:
                pass
        assert caught.value.request_id == "req_stream_cut_1"


def test_stream_guardrail_cut_raises_typed_error_chat_async():
    import asyncio

    payload = (
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m",'
        '"choices":[{"index":0,"delta":{"content":"hel"},"finish_reason":null}]}\n\n'
        'event: error\ndata: {"error":{"code":"guardrail_blocked",'
        '"message":"response withheld by a guardrail","type":"guardrail_blocked"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_cut_1",
                "x-nr-guardrails": "pass",
            },
            content=payload.encode("utf-8"),
        )

    async def run():
        async with AsyncnRouter(
            api_key=KEY,
            base_url="https://api.nrouter.ai/v1",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        ) as c:
            stream = await c.chat.completions.create(
                model="m", messages=[{"role": "user", "content": "hi"}], stream=True
            )
            iterator = stream.__aiter__()
            assert (await iterator.__anext__()).choices[0].delta.content == "hel"
            with pytest.raises(nRouterGuardrailBlockedError) as caught:
                async for _chunk in iterator:
                    pass
            assert caught.value.request_id == "req_stream_cut_1"

    asyncio.run(run())


def test_stream_guardrail_cut_raises_typed_error_responses_sync():
    payload = (
        'event: response.output_text.delta\ndata: {"type":"response.output_text.delta",'
        '"item_id":"i1","output_index":0,"content_index":0,"delta":"hel",'
        '"sequence_number":1,"logprobs":[]}\n\n'
        'event: error\ndata: {"error":{"code":"guardrail_blocked",'
        '"message":"response withheld by a guardrail","type":"guardrail_blocked"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_cut_1",
                "x-nr-guardrails": "pass",
            },
            content=payload.encode("utf-8"),
        )

    with nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as c:
        stream = c.responses.create(model="m", input="hi", stream=True)
        iterator = iter(stream)
        first = next(iterator)
        assert first.type == "response.output_text.delta"
        assert first.delta == "hel"
        with pytest.raises(nRouterGuardrailBlockedError) as caught:
            for _chunk in iterator:
                pass
        assert caught.value.request_id == "req_stream_cut_1"


def test_stream_guardrail_cut_raises_typed_error_responses_async():
    import asyncio

    payload = (
        'event: response.output_text.delta\ndata: {"type":"response.output_text.delta",'
        '"item_id":"i1","output_index":0,"content_index":0,"delta":"hel",'
        '"sequence_number":1,"logprobs":[]}\n\n'
        'event: error\ndata: {"error":{"code":"guardrail_blocked",'
        '"message":"response withheld by a guardrail","type":"guardrail_blocked"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_cut_1",
                "x-nr-guardrails": "pass",
            },
            content=payload.encode("utf-8"),
        )

    async def run():
        async with AsyncnRouter(
            api_key=KEY,
            base_url="https://api.nrouter.ai/v1",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        ) as c:
            stream = await c.responses.create(model="m", input="hi", stream=True)
            iterator = stream.__aiter__()
            first = await iterator.__anext__()
            assert first.type == "response.output_text.delta"
            assert first.delta == "hel"
            with pytest.raises(nRouterGuardrailBlockedError) as caught:
                async for _chunk in iterator:
                    pass
            assert caught.value.request_id == "req_stream_cut_1"

    asyncio.run(run())


def test_stream_unknown_error_frame_is_typed_base_error():
    payload = (
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m",'
        '"choices":[{"index":0,"delta":{"content":"hel"},"finish_reason":null}]}\n\n'
        'event: error\ndata: {"error":{"code":"some_future_code",'
        '"message":"stream interrupted","type":"gateway_error"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_cut_1",
                "x-nr-guardrails": "pass",
            },
            content=payload.encode("utf-8"),
        )

    with nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as c:
        stream = c.chat.completions.create(
            model="m", messages=[{"role": "user", "content": "hi"}], stream=True
        )
        iterator = iter(stream)
        assert next(iterator).choices[0].delta.content == "hel"
        with pytest.raises(nRouterError) as caught:
            for _chunk in iterator:
                pass
        assert caught.value.code == "some_future_code"
        assert not isinstance(caught.value, nRouterGuardrailBlockedError)


def test_stream_guardrail_misconfigured_frame_is_a_request_error_not_a_block():
    """A mid-stream guardrail_misconfigured frame names a guardrail in its
    message, yet its explicit code wins: a non-retryable request error, never a
    guardrail block (spec errors.guardrail_misconfigured)."""
    from nroutersdk import is_retryable
    from nroutersdk._errors import nRouterRequestError

    payload = (
        'data: {"id":"c1","object":"chat.completion.chunk","created":1,"model":"m",'
        '"choices":[{"index":0,"delta":{"content":"hel"},"finish_reason":null}]}\n\n'
        'event: error\ndata: {"error":{"code":"guardrail_misconfigured",'
        '"message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; '
        'fix it in the dashboard","type":"invalid_request_error"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_misconfigured",
                "x-nr-guardrails": "unavailable",
            },
            content=payload.encode("utf-8"),
        )

    with nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as c:
        stream = c.chat.completions.create(
            model="m", messages=[{"role": "user", "content": "hi"}], stream=True
        )
        iterator = iter(stream)
        assert next(iterator).choices[0].delta.content == "hel"
        with pytest.raises(nRouterRequestError) as caught:
            for _chunk in iterator:
                pass
        assert type(caught.value) is nRouterRequestError
        assert caught.value.code == "guardrail_misconfigured"
        assert caught.value.request_id == "req_stream_misconfigured"
        assert is_retryable(caught.value) is False


def test_typed_stream_error_leaves_bodyless_and_status_errors_unchanged():
    """`_typed_stream_error` maps only a frame-carrying APIError; a connection
    error (no body) and an APIStatusError are left for the caller to re-raise."""
    from openai import APIError, APIStatusError

    from nroutersdk.client import _typed_stream_error

    request = httpx.Request("POST", "https://api.nrouter.ai/v1/chat/completions")
    response = httpx.Response(
        200, headers={"x-nr-request-id": "req_passthrough"}, request=request
    )

    bodyless = APIError("connection dropped", request, body=None)
    assert _typed_stream_error(bodyless, response) is None

    status_err = APIStatusError(
        "bad gateway",
        response=httpx.Response(502, request=request),
        body={"code": "guardrail_blocked", "message": "x"},
    )
    assert _typed_stream_error(status_err, response) is None

    framed = APIError(
        "frame",
        request,
        body={"code": "guardrail_blocked", "message": "withheld", "type": "guardrail_blocked"},
    )
    typed = _typed_stream_error(framed, response)
    assert isinstance(typed, nRouterGuardrailBlockedError)
    assert typed.request_id == "req_passthrough"


def test_stream_type_only_guardrail_misconfigured_frame_is_a_request_error():
    """A stream error frame that names guardrail_misconfigured only in `type`
    (no `code`) keeps the code and types as a non-retryable request error,
    never a guardrail block — parity with the other nine SDKs
    (covers: SDK-12, spec errors.guardrail_misconfigured)."""
    from nroutersdk import is_retryable
    from nroutersdk._errors import nRouterRequestError

    payload = (
        'event: error\ndata: {"error":{"type":"guardrail_misconfigured",'
        '"message":"guardrail rule 7f9c2a1e-0000-4000-8000-000000000001 is misconfigured; '
        'fix it in the dashboard"}}\n\n'
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "content-type": "text/event-stream",
                "x-nr-request-id": "req_stream_misconfigured",
            },
            content=payload.encode("utf-8"),
        )

    with nRouter(
        api_key=KEY,
        base_url="https://api.nrouter.ai/v1",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    ) as c:
        stream = c.chat.completions.create(
            model="nrouter/auto", messages=[{"role": "user", "content": "hi"}], stream=True
        )
        with pytest.raises(nRouterRequestError) as caught:
            for _chunk in stream:
                pass
        assert type(caught.value) is nRouterRequestError
        assert caught.value.code == "guardrail_misconfigured"
        assert caught.value.request_id == "req_stream_misconfigured"
        assert is_retryable(caught.value) is False
