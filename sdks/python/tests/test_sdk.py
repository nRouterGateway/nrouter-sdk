"""Contract and model-discovery tests for the Python SDK."""

from __future__ import annotations

import json
import pytest

try:
    import httpx2 as httpx
except ImportError:
    import httpx as httpx

from nroutersdk import AsyncnRouter, nRouter, nRouterConfigurationError


BAD_MODEL_IDS = [
    "",
    "  ",
    ".",
    "..",
    "/openai/gpt-5.4-nano",
    "openai/gpt-5.4-nano/",
    "openai//gpt-5.4-nano",
    "openai/ /gpt-5.4-nano",
    "openai/../secret",
    "openai/%2e%2e/admin",
    "openai/%2E%2E/admin",
    "%2e",
    "%2e%2e",
    "openai/%2f/admin",
    "openai%2f..%2fadmin",
    "openai\\secret",
    "openai/%5c../admin",
    "openai/gpt?x=1",
    "openai/gpt%3Fx=1",
    "openai/gpt#frag",
    "openai/gpt%23frag",
    "openai/gpt\n",
    "openai/gpt\x00",
    "openai/gpt%00",
    "openai/gpt\x7f",
]


def _gateway_model_payload(model_id: str) -> dict:
    return {
        "id": model_id,
        "object": "model",
        "created": 0,
        "owned_by": "nrouter",
        "nrouter_endpoints": ["/v1/chat/completions"],
    }


def _mock_sync_client(seen_paths: list[str]) -> nRouter:
    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.raw_path.decode("ascii"))
        if request.url.path == "/v1/models":
            body = {
                "object": "list",
                "data": [
                    _gateway_model_payload("gpt-5.4-nano"),
                    _gateway_model_payload("openai/gpt-5.4-nano"),
                ],
            }
        else:
            model_id = request.url.path.removeprefix("/v1/models/")
            body = _gateway_model_payload(model_id)
        return httpx.Response(
            200,
            headers={
                "content-type": "application/json",
                "x-nr-request-id": "req-py-models-1",
            },
            content=json.dumps(body).encode("utf-8"),
        )

    transport = httpx.MockTransport(handler)
    return nRouter(
        api_key="sk-nrouter-test-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.Client(transport=transport),
    )


def _mock_async_client(seen_paths: list[str]) -> AsyncnRouter:
    async def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.raw_path.decode("ascii"))
        if request.url.path == "/v1/models":
            body = {
                "object": "list",
                "data": [
                    _gateway_model_payload("gpt-5.4-nano"),
                    _gateway_model_payload("openai/gpt-5.4-nano"),
                ],
            }
        else:
            model_id = request.url.path.removeprefix("/v1/models/")
            body = _gateway_model_payload(model_id)
        return httpx.Response(
            200,
            headers={
                "content-type": "application/json",
                "x-nr-request-id": "req-py-models-async-1",
            },
            content=json.dumps(body).encode("utf-8"),
        )

    transport = httpx.MockTransport(handler)
    return AsyncnRouter(
        api_key="sk-nrouter-test-key",
        base_url="https://api.nrouter.ai/v1",
        http_client=httpx.AsyncClient(transport=transport),
    )


def test_sync_models_list_and_retrieve_parse_gateway_shape():
    seen: list[str] = []
    with _mock_sync_client(seen) as client:
        listed = client.models.list()
        assert len(listed.data) == 2
        assert listed.data[0].id == "gpt-5.4-nano"
        assert listed.data[0].created == 0
        assert listed.data[0].owned_by == "nrouter"
        assert listed.data[0].nrouter_endpoints == ["/v1/chat/completions"]  # type: ignore[attr-defined]

        retrieved = client.models.retrieve("openai/gpt-5.4-nano")
        assert retrieved.created == 0
        assert retrieved.owned_by == "nrouter"
        assert retrieved.nrouter_endpoints == ["/v1/chat/completions"]  # type: ignore[attr-defined]

        native_single = client.nrouter_models.retrieve("gpt-5.4-nano")
        assert native_single["id"] == "gpt-5.4-nano"
        assert native_single["created"] == 0
        assert native_single["owned_by"] == "nrouter"
        assert native_single["nrouter_endpoints"] == ["/v1/chat/completions"]

        native_qualified = client.nrouter_models.get("openai/gpt-5.4-nano")
        assert native_qualified["id"] == "openai/gpt-5.4-nano"
        assert "/v1/models/gpt-5.4-nano" in seen
        assert "/v1/models/openai/gpt-5.4-nano" in seen


@pytest.mark.asyncio
async def test_async_models_list_and_retrieve_parse_gateway_shape():
    seen: list[str] = []
    async with _mock_async_client(seen) as client:
        listed = await client.models.list()
        assert len(listed.data) == 2
        assert listed.data[1].id == "openai/gpt-5.4-nano"
        assert listed.data[1].created == 0
        assert listed.data[1].owned_by == "nrouter"
        assert listed.data[1].nrouter_endpoints == ["/v1/chat/completions"]  # type: ignore[attr-defined]

        retrieved = await client.models.retrieve("openai/gpt-5.4-nano")
        assert retrieved.created == 0
        assert retrieved.owned_by == "nrouter"
        assert retrieved.nrouter_endpoints == ["/v1/chat/completions"]  # type: ignore[attr-defined]

        native_single = await client.nrouter_models.retrieve("gpt-5.4-nano")
        assert native_single["id"] == "gpt-5.4-nano"

        native_qualified = await client.nrouter_models.get("openai/gpt-5.4-nano")
        assert native_qualified["id"] == "openai/gpt-5.4-nano"
        assert "/v1/models/gpt-5.4-nano" in seen
        assert "/v1/models/openai/gpt-5.4-nano" in seen


@pytest.mark.parametrize("bad_id", BAD_MODEL_IDS)
def test_sync_rejects_traversal_and_injection_before_network(bad_id: str):
    seen: list[str] = []
    with _mock_sync_client(seen) as client:
        with pytest.raises(nRouterConfigurationError):
            client.nrouter_models.retrieve(bad_id)
        with pytest.raises(nRouterConfigurationError):
            client.nrouter_models.get(bad_id)
        with pytest.raises(nRouterConfigurationError):
            client.models.retrieve(bad_id)
    assert seen == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_id", BAD_MODEL_IDS)
async def test_async_rejects_traversal_and_injection_before_network(bad_id: str):
    seen: list[str] = []
    async with _mock_async_client(seen) as client:
        with pytest.raises(nRouterConfigurationError):
            await client.nrouter_models.retrieve(bad_id)
        with pytest.raises(nRouterConfigurationError):
            await client.nrouter_models.get(bad_id)
        with pytest.raises(nRouterConfigurationError):
            await client.models.retrieve(bad_id)
    assert seen == []


def test_guardrail_status_closed_seven_tokens():
    from nroutersdk import GUARDRAIL_STATUS_VALUES, GuardrailStatus, nRouterResponseMeta

    assert GUARDRAIL_STATUS_VALUES == (
        "none",
        "monitor",
        "redacted",
        "pass",
        "partial",
        "blocked",
        "unavailable",
    )
    for status in GuardrailStatus:
        meta = nRouterResponseMeta.from_headers({"x-nr-guardrails": status.value})
        assert meta.guardrails == status
        assert meta.guardrails == status.value
    assert nRouterResponseMeta.from_headers({}).guardrails is None


def test_compression_status_closed_four_tokens():
    from nroutersdk import COMPRESSION_STATUS_VALUES, CompressionStatus, nRouterResponseMeta

    assert COMPRESSION_STATUS_VALUES == (
        "applied",
        "not_requested",
        "off",
        "skipped",
    )
    for status in CompressionStatus:
        meta = nRouterResponseMeta.from_headers({"x-nr-compression": status.value})
        assert meta.compression == status
        assert meta.compression == status.value
        assert meta.compression_status is status
    assert CompressionStatus.from_wire("Applied") is None
    assert CompressionStatus.from_wire("unknown") is None
    assert CompressionStatus.from_wire(None) is None
    empty = nRouterResponseMeta.from_headers({})
    assert empty.compression is None
    assert empty.compression_status is None


def test_trace_and_trace_stages_headers_sync_and_async():
    from nroutersdk import (
        TRACE_HEADER,
        TRACE_LEVEL_VALUES,
        TRACE_STAGES_HEADER,
        AsyncnRouter,
        nRouter,
    )

    assert TRACE_HEADER == "x-nr-trace"
    assert TRACE_STAGES_HEADER == "x-nr-trace-stages"
    assert TRACE_LEVEL_VALUES == ("off", "stages", "verbose")

    sync_client = nRouter(
        api_key="sk-nrouter-test-1234567890",
        trace="stages",
        trace_stages="off",
    )
    assert sync_client._nrouter_extra_headers["x-nr-trace"] == "stages"
    assert sync_client._nrouter_extra_headers["x-nr-trace-stages"] == "off"

    async_client = AsyncnRouter(
        api_key="sk-nrouter-test-1234567890",
        trace="verbose",
        trace_stages="stages",
    )
    assert async_client._nrouter_extra_headers["x-nr-trace"] == "verbose"
    assert async_client._nrouter_extra_headers["x-nr-trace-stages"] == "stages"

    with pytest.raises(ValueError, match="CRLF"):
        nRouter(api_key="sk-nrouter-test-1234567890", trace="stages\r\nX-Inject: 1")
    with pytest.raises(ValueError, match="trace_stages"):
        nRouter(api_key="sk-nrouter-test-1234567890", trace_stages="invalid")


def test_format_trace_aliases_booleans_and_refusals():
    from nroutersdk import format_trace

    for level in ("off", "stages", "verbose", "0", "1", "true", "false"):
        assert format_trace(level) == level
    assert format_trace(True) == "true"
    assert format_trace(False, "trace_stages") == "false"
    assert format_trace("  stages  ") == "stages"
    with pytest.raises(ValueError, match="trace must be one of"):
        format_trace("Verbose")
    with pytest.raises(ValueError, match="trace_stages must be one of"):
        format_trace("", "trace_stages")
    with pytest.raises(ValueError, match="trace_stages must not contain CRLF"):
        format_trace("off\nX-Bad: 1", "trace_stages")
