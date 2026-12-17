"""Tests for Model Context Protocol (MCP) support in the nRouter Python SDK."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, AsyncMock, patch

import httpx2
import pytest

from nroutersdk import (
    AsyncnRouter,
    is_retryable,
    nRouter,
    nRouterAuthenticationError,
    nRouterError,
    nRouterRateLimitError,
    nRouterRequestError,
    nRouterServiceError,
)
from nroutersdk.mcp import _MCP, _AsyncMCP

KEY = "sk-nrouter-test-only-not-a-real-key"


@pytest.fixture
def client():
    c = nRouter(api_key=KEY, base_url="http://127.0.0.1:4000/v1")
    yield c
    c.close()


@pytest.fixture
def async_client():
    c = AsyncnRouter(api_key=KEY, base_url="http://127.0.0.1:4000/v1")
    yield c


def test_mcp_attribute_present(client, async_client):
    """Verify client.mcp is mounted and instantiated properly."""
    assert hasattr(client, "mcp")
    assert isinstance(client.mcp, _MCP)
    assert hasattr(async_client, "mcp")
    assert isinstance(async_client.mcp, _AsyncMCP)


def test_mcp_list_tools_sync(client):
    """Test sync client.mcp.list() sends JSON-RPC tools/list."""
    mock_tools = [
        {"name": "execute_sql", "description": "Run BigQuery SQL"},
        {"name": "get_table_info", "description": "Fetch schema"},
    ]
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"tools": mock_tools},
    }

    with patch.object(client._client, "post", return_value=mock_response) as mock_post:
        tools = client.mcp.list(server_id="bigquery-gcp")

        assert tools == mock_tools
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert args[0] == "http://127.0.0.1:4000/mcp/bigquery-gcp"
        assert kwargs["json"]["method"] == "tools/list"


def test_mcp_call_tool_sync(client):
    """Test sync client.mcp.call() invokes tools/call with arguments."""
    mock_result = {
        "content": [{"type": "text", "text": "Dataset count: 3"}],
        "isError": False,
    }
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": mock_result,
    }

    with patch.object(client._client, "post", return_value=mock_response) as mock_post:
        res = client.mcp.call(
            "execute_sql",
            {"query": "SELECT count(*) FROM datasets"},
            server_id="bigquery-gcp",
        )

        assert res == mock_result
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert args[0] == "http://127.0.0.1:4000/mcp/bigquery-gcp"
        assert kwargs["json"]["method"] == "tools/call"
        assert kwargs["json"]["params"] == {
            "name": "execute_sql",
            "arguments": {"query": "SELECT count(*) FROM datasets"},
        }


def test_mcp_unwraps_json_rpc_error(client):
    """Test that JSON-RPC errors returned with HTTP 200 are unwrapped into nRouterRequestError."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {"code": -32601, "message": "Method not found"},
    }

    with patch.object(client._client, "post", return_value=mock_response):
        with pytest.raises(nRouterRequestError, match="Method not found"):
            client.mcp.rpc("unknown_method", {})


@pytest.mark.asyncio
async def test_mcp_list_and_call_async(async_client):
    """Test async client.mcp.list() and client.mcp.call()."""
    mock_tools = [{"name": "list_datasets"}]
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"tools": mock_tools},
    }

    with patch.object(async_client._client, "post", AsyncMock(return_value=mock_response)) as mock_post:
        tools = await async_client.mcp.list("bigquery-gcp")
        assert tools == mock_tools
        mock_post.assert_called_once()


def test_mcp_propagates_request_id_and_escapes_server_id(client):
    """Transport parity: x-nr-request-id is surfaced on errors and slashes in server_id are encoded."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.headers = {"x-nr-request-id": "req_mcp_123"}
    mock_response.json.return_value = {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {"code": -32601, "message": "Method not found"},
    }

    with patch.object(client._client, "post", return_value=mock_response) as mock_post:
        with pytest.raises(nRouterRequestError) as exc_info:
            client.mcp.rpc("unknown_method", {}, server_id="../escape/id")
        assert exc_info.value.request_id == "req_mcp_123"
        assert exc_info.value.code == "-32601"
        args, _ = mock_post.call_args
        assert args[0] == "http://127.0.0.1:4000/mcp/..%2Fescape%2Fid"


def test_mcp_http_error_surfaces_request_id_and_redacts_keys(client):
    """HTTP errors carry x-nr-request-id and redact any echoed virtual key."""
    mock_response = MagicMock()
    mock_response.status_code = 503
    mock_response.headers = {"x-nr-request-id": "req_mcp_503"}
    mock_response.text = "upstream failed with sk-nrouter-secretvalue123456"

    with patch.object(client._client, "post", return_value=mock_response):
        with pytest.raises(nRouterServiceError) as exc_info:
            client.mcp.list("bigquery-gcp")
        assert exc_info.value.status_code == 503
        assert exc_info.value.request_id == "req_mcp_503"
        assert "secretvalue123456" not in str(exc_info.value)


# --- the same contract through a real httpx2 request ------------------------


def _transport_client(
    response: httpx2.Response, *, is_async: bool = False
) -> tuple[Any, list[httpx2.Request]]:
    """A client that really builds and sends its requests, to a MockTransport."""
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return response

    transport = httpx2.MockTransport(handler)
    base_url = "http://127.0.0.1:4000/v1"
    if is_async:
        async_http = httpx2.AsyncClient(transport=transport)
        return AsyncnRouter(api_key=KEY, base_url=base_url, http_client=async_http), seen
    http = httpx2.Client(transport=transport)
    return nRouter(api_key=KEY, base_url=base_url, http_client=http), seen


def _rpc_error(error, headers=None):
    return httpx2.Response(
        200, headers=headers, json={"jsonrpc": "2.0", "id": 1, "error": error}
    )


@pytest.mark.asyncio
async def test_async_rpc_error_carries_code_and_request_id_and_escapes_server_id():
    response = _rpc_error(
        {"code": -32602, "message": "Invalid params"},
        {"X-NR-Request-Id": "req_async_rpc"},
    )
    c, seen = _transport_client(response, is_async=True)
    with pytest.raises(nRouterRequestError, match="Invalid params") as exc_info:
        await c.mcp.call("t", {}, server_id="../escape/id")
    await c.close()

    assert exc_info.value.code == "-32602"
    assert exc_info.value.request_id == "req_async_rpc"
    assert seen[0].url.raw_path == b"/mcp/..%2Fescape%2Fid"


@pytest.mark.asyncio
async def test_async_http_error_carries_status_and_request_id_and_redacts_the_key():
    response = httpx2.Response(
        503,
        headers={"x-nr-request-id": "req_async_503"},
        text="upstream failed with sk-nrouter-secretvalue123456",
    )
    c, _ = _transport_client(response, is_async=True)
    with pytest.raises(nRouterServiceError) as exc_info:
        await c.mcp.list("srv")
    await c.close()

    assert exc_info.value.status_code == 503
    assert exc_info.value.request_id == "req_async_503"
    assert "secretvalue123456" not in str(exc_info.value)


def test_sync_escaped_server_id_survives_url_normalisation():
    response = httpx2.Response(
        200, json={"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}
    )
    c, seen = _transport_client(response)
    assert c.mcp.list("../escape/id") == []
    c.close()
    assert seen[0].url.raw_path == b"/mcp/..%2Fescape%2Fid"


@pytest.mark.parametrize(
    ("error", "message"),
    [({"message": "no code"}, "no code"), ("plain text failure", "plain text failure")],
)
def test_rpc_error_without_code_keeps_the_class_default_and_no_request_id(error, message):
    c, _ = _transport_client(_rpc_error(error))
    with pytest.raises(nRouterRequestError, match=message) as exc_info:
        c.mcp.rpc("tools/list")
    c.close()

    assert exc_info.value.code == "invalid_request"
    assert exc_info.value.request_id is None


def test_rpc_error_code_zero_is_kept():
    c, _ = _transport_client(_rpc_error({"code": 0, "message": "zero"}))
    with pytest.raises(nRouterRequestError) as exc_info:
        c.mcp.rpc("tools/list")
    c.close()
    assert exc_info.value.code == "0"


def test_an_empty_request_id_header_is_reported_as_absent():
    c, _ = _transport_client(
        _rpc_error({"code": 1, "message": "m"}, {"x-nr-request-id": ""})
    )
    with pytest.raises(nRouterRequestError) as exc_info:
        c.mcp.rpc("tools/list")
    c.close()
    assert exc_info.value.request_id is None


def _http_error_cases():
    return [
        (
            400,
            {"x-nr-request-id": "req_mcp_400"},
            {"error": {"type": "invalid_request_error", "code": "invalid_request", "message": "bad params"}},
            nRouterRequestError,
            False,
        ),
        (
            401,
            {"x-nr-request-id": "req_mcp_401", "x-nr-auth-reason": "key_route_not_allowed"},
            {"error": {"type": "authentication_error", "code": "invalid_api_key", "message": "unauthorized"}},
            nRouterAuthenticationError,
            False,
        ),
        (
            403,
            {"x-nr-request-id": "req_mcp_403", "x-nr-auth-reason": "model_denied_by_key"},
            {"error": {"type": "permission_error", "code": "model_denied_by_key", "message": "forbidden"}},
            nRouterError,
            False,
        ),
        (
            429,
            {"x-nr-request-id": "req_mcp_429", "retry-after": "17", "x-nr-limit-source": "rpm"},
            {"error": {"type": "rate_limit_error", "code": "rate_limit_exceeded", "message": "slow down"}},
            nRouterRateLimitError,
            True,
        ),
        (
            503,
            {"x-nr-request-id": "req_mcp_503", "retry-after": "3"},
            {"error": {"type": "service_unavailable", "code": "service_unavailable", "message": "try again"}},
            nRouterServiceError,
            True,
        ),
    ]


@pytest.mark.parametrize(
    ("status", "headers", "body", "expected_cls", "expected_retryable"),
    _http_error_cases(),
)
def test_mcp_sync_http_errors_classify_and_preserve_metadata(
    client, status, headers, body, expected_cls, expected_retryable
):
    mock_response = MagicMock()
    mock_response.status_code = status
    mock_response.headers = headers
    mock_response.text = json.dumps(body)

    with patch.object(client._client, "post", return_value=mock_response):
        with pytest.raises(expected_cls) as exc_info:
            client.mcp.rpc("tools/list")

    err = exc_info.value
    assert type(err) is expected_cls
    assert err.status_code == status
    assert err.request_id == headers["x-nr-request-id"]
    assert is_retryable(err) is expected_retryable
    if status == 401:
        assert err.auth_reason == "key_route_not_allowed"
        assert err.meta is not None
        assert err.meta.auth_reason == "key_route_not_allowed"
    if status == 403:
        assert err.meta is not None
        assert err.meta.auth_reason == "model_denied_by_key"
    if status == 429:
        assert err.retry_after == 17
        assert err.limit_source == "rpm"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "headers", "body", "expected_cls", "expected_retryable"),
    _http_error_cases(),
)
async def test_mcp_async_http_errors_classify_and_preserve_metadata(
    status, headers, body, expected_cls, expected_retryable
):
    response = httpx2.Response(status, headers=headers, json=body)
    c, _ = _transport_client(response, is_async=True)
    with pytest.raises(expected_cls) as exc_info:
        await c.mcp.rpc("tools/list")
    await c.close()

    err = exc_info.value
    assert type(err) is expected_cls
    assert err.status_code == status
    assert err.request_id == headers["x-nr-request-id"]
    assert is_retryable(err) is expected_retryable
    if status == 401:
        assert err.auth_reason == "key_route_not_allowed"
        assert err.meta is not None
        assert err.meta.auth_reason == "key_route_not_allowed"
    if status == 403:
        assert err.meta is not None
        assert err.meta.auth_reason == "model_denied_by_key"
    if status == 429:
        assert err.retry_after == 17
        assert err.limit_source == "rpm"


@pytest.mark.asyncio
async def test_mcp_async_mock_response_is_coerced_and_classified(async_client):
    mock_response = MagicMock()
    mock_response.status_code = 401
    mock_response.headers = {"x-nr-request-id": "req_async_mock_401", "x-nr-auth-reason": "invalid_key"}
    mock_response.text = json.dumps({"error": {"type": "authentication_error", "message": "bad key"}})

    with patch.object(async_client._client, "post", AsyncMock(return_value=mock_response)):
        with pytest.raises(nRouterAuthenticationError) as exc_info:
            await async_client.mcp.rpc("tools/list")

    assert exc_info.value.auth_reason == "invalid_key"
    assert exc_info.value.meta is not None
    assert exc_info.value.meta.auth_reason == "invalid_key"
    assert is_retryable(exc_info.value) is False
