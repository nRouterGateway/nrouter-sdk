"""Model Context Protocol (MCP) support for the nRouter Python SDK.

Enables listing tools and invoking tool calls on remote MCP servers fronted
by the nRouter Gateway via POST /mcp and POST /mcp/{server_id}.
"""
from __future__ import annotations

from collections.abc import Mapping
import time
from typing import TYPE_CHECKING, Any, NoReturn
from urllib.parse import quote

if TYPE_CHECKING:
    try:
        import httpx2 as httpx
    except ImportError:
        import httpx as httpx  # type: ignore[no-redef]
    from nroutersdk.client import AsyncnRouter, nRouter
else:
    try:
        import openai._base_client as _oai_base
        _httpx = getattr(_oai_base, "httpx2", getattr(_oai_base, "httpx", None))
    except (ImportError, AttributeError):
        _httpx = None

    if _httpx is None:
        try:
            import httpx2 as _httpx
        except ImportError:
            import httpx as _httpx  # type: ignore[no-redef]

    httpx = _httpx

from nroutersdk._errors import (
    nRouterAuthenticationError,
    nRouterError,
    nRouterGuardrailBlockedError,
    nRouterRateLimitError,
    nRouterRequestError,
    nRouterServiceError,
    parse_retry_after,
)
from nroutersdk._response import nRouterResponseMeta


def _extract_request_id(res: Any) -> str | None:
    headers = getattr(res, "headers", None)
    if headers is None or not hasattr(headers, "get"):
        return None
    raw = headers.get("x-nr-request-id")
    return raw if isinstance(raw, str) and raw else None


def _coerce_httpx_response(res: Any, url: str) -> httpx.Response:
    """Coerce mock or non-httpx response objects into a real httpx.Response."""
    if isinstance(res, httpx.Response):
        return res
    raw_headers = getattr(res, "headers", None)
    headers = dict(raw_headers) if isinstance(raw_headers, Mapping) else {}
    raw_text = getattr(res, "text", "")
    text = raw_text if isinstance(raw_text, str) else str(raw_text or "")
    return httpx.Response(
        int(res.status_code),
        headers=headers,
        text=text,
        request=httpx.Request("POST", url),
    )


def _raise_mcp_http_error(client: Any, res: Any, url: str) -> NoReturn:
    """Classify and raise a typed nRouterError for non-200 MCP HTTP responses."""
    httpx_res = _coerce_httpx_response(res, url)
    err = client._make_status_error_from_response(httpx_res)
    if isinstance(err, nRouterError):
        raise err

    status = httpx_res.status_code
    request_id = _extract_request_id(httpx_res)
    meta = nRouterResponseMeta.from_headers(httpx_res.headers)
    msg = f"MCP request failed with HTTP {status}: {httpx_res.text}"

    if status == 400:
        if meta.guardrails == "blocked" or "guardrail" in httpx_res.text.lower():
            raise nRouterGuardrailBlockedError(
                msg, request_id=request_id, guardrails=meta.guardrails, meta=meta
            ) from err
        raise nRouterRequestError(
            msg, status_code=status, request_id=request_id, guardrails=meta.guardrails, meta=meta
        ) from err
    if status in (405, 408, 413, 414, 415, 422, 431):
        raise nRouterRequestError(
            msg, status_code=status, request_id=request_id, guardrails=meta.guardrails, meta=meta
        ) from err
    if status == 401:
        raise nRouterAuthenticationError(
            msg,
            request_id=request_id,
            auth_reason=httpx_res.headers.get("x-nr-auth-reason"),
            guardrails=meta.guardrails,
            meta=meta,
        ) from err
    if status == 429:
        raise nRouterRateLimitError(
            msg,
            request_id=request_id,
            limit_source=httpx_res.headers.get("x-nr-limit-source"),
            retry_after=parse_retry_after(httpx_res.headers.get("retry-after")),
            guardrails=meta.guardrails,
            meta=meta,
        ) from err
    if status in (500, 502, 503, 504):
        if status in (502, 504) and "too large" in httpx_res.text.lower():
            raise nRouterError(
                msg, status_code=status, request_id=request_id, guardrails=meta.guardrails, meta=meta
            ) from err
        raise nRouterServiceError(
            msg,
            status_code=status,
            request_id=request_id,
            retry_after=parse_retry_after(httpx_res.headers.get("retry-after")),
            guardrails=meta.guardrails,
            meta=meta,
        ) from err
    raise nRouterError(
        msg, status_code=status, request_id=request_id, guardrails=meta.guardrails, meta=meta
    ) from err


def _unwrap_rpc_result(res: Any, method: str) -> dict[str, Any]:
    """Extract the JSON-RPC 2.0 result or raise nRouterRequestError on JSON-RPC error."""
    request_id = _extract_request_id(res)
    data = res.json()
    if "error" in data and data["error"] is not None:
        err = data["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raw_code = err.get("code") if isinstance(err, dict) else None
        code = str(raw_code) if raw_code is not None else None
        raise nRouterRequestError(
            f"MCP {method} failed: {msg}",
            code=code,
            request_id=request_id,
        )

    result = data.get("result", {})
    return result if isinstance(result, dict) else {}


class _MCP:
    """Synchronous client resource for Model Context Protocol (MCP) servers."""

    def __init__(self, client: nRouter) -> None:
        self._client = client

    def list(self, server_id: str | None = None) -> list[dict[str, Any]]:
        """List the tools an MCP server exposes.

        Args:
            server_id: The identifier of the server, or None when only one is configured.
        """
        res = self.rpc("tools/list", {}, server_id=server_id)
        tools = res.get("tools")
        return tools if isinstance(tools, list) else []

    def call(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        server_id: str | None = None,
    ) -> dict[str, Any]:
        """Invoke an MCP tool on the specified or default MCP server.

        Args:
            name: The tool name to invoke (e.g. 'execute_sql', 'get_dataset_info').
            arguments: The arguments dictionary matching the tool's input schema.
            server_id: Optional MCP server ID (e.g. 'bigquery-gcp').
        """
        return self.rpc(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            server_id=server_id,
        )

    def rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        server_id: str | None = None,
    ) -> dict[str, Any]:
        """Send a JSON-RPC 2.0 request to an MCP server fronted by the gateway."""
        path = f"/mcp/{quote(server_id, safe='')}" if server_id else "/mcp"
        url = f"{self._client._nrouter_base}{path}"
        payload = {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000),
            "method": method,
            "params": params or {},
        }
        res = self._client._client.post(
            url,
            json=payload,
            headers=self._client._nrouter_headers,
        )
        if res.status_code != 200:
            _raise_mcp_http_error(self._client, res, url)
        return _unwrap_rpc_result(res, method)


class _AsyncMCP:
    """Asynchronous client resource for Model Context Protocol (MCP) servers."""

    def __init__(self, client: AsyncnRouter) -> None:
        self._client = client

    async def list(self, server_id: str | None = None) -> list[dict[str, Any]]:
        """List the tools an MCP server exposes asynchronously."""
        res = await self.rpc("tools/list", {}, server_id=server_id)
        tools = res.get("tools")
        return tools if isinstance(tools, list) else []

    async def call(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        server_id: str | None = None,
    ) -> dict[str, Any]:
        """Invoke an MCP tool asynchronously."""
        return await self.rpc(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
            server_id=server_id,
        )

    async def rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        server_id: str | None = None,
    ) -> dict[str, Any]:
        """Send a JSON-RPC 2.0 request asynchronously."""
        path = f"/mcp/{quote(server_id, safe='')}" if server_id else "/mcp"
        url = f"{self._client._nrouter_base}{path}"
        payload = {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000),
            "method": method,
            "params": params or {},
        }
        res = await self._client._client.post(
            url,
            json=payload,
            headers=self._client._nrouter_headers,
        )
        if res.status_code != 200:
            _raise_mcp_http_error(self._client, res, url)
        return _unwrap_rpc_result(res, method)
