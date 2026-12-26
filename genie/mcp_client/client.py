"""Real MCP Python SDK Streamable HTTP client used by Genie AI Agent.

Supports both one-shot calls and a reusable session() context manager so multi-tool
Genie turns pay the HTTP/MCP initialize handshake only ONCE instead of per tool call.
"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from backend.app.config import get_settings


def _extract_tool_payload(result: Any) -> Dict[str, Any]:
    """Parse CallToolResult from MCP SDK into a clean Python dictionary."""
    if getattr(result, "structured_content", None) and isinstance(result.structured_content, dict):
        return result.structured_content
    if getattr(result, "structuredContent", None) and isinstance(result.structuredContent, dict):
        return result.structuredContent

    content = getattr(result, "content", None) or []
    texts: List[str] = []
    for block in content:
        txt = getattr(block, "text", None)
        if txt:
            texts.append(txt)
    if texts:
        joined = "\n".join(texts).strip()
        try:
            parsed = json.loads(joined)
            if isinstance(parsed, dict):
                return parsed
            return {"ok": not bool(getattr(result, "isError", False)), "result": parsed}
        except json.JSONDecodeError:
            return {"ok": not bool(getattr(result, "isError", False)), "text": joined}

    return {"ok": not bool(getattr(result, "isError", False)), "content": []}


class TwiggyMCPClient:
    """Authenticates to /mcp via Bearer JWT using the official MCP Streamable HTTP client."""

    def __init__(self, bearer_token: str, mcp_url: Optional[str] = None) -> None:
        import os

        settings = get_settings()
        port = os.getenv("PORT", "").strip()
        raw_url = (mcp_url or settings.mcp_server_url or "").strip()
        if "$PORT" in raw_url:
            raw_url = raw_url.replace("$PORT", port or "8000")
        if port and port != "8000" and raw_url in ("", "http://127.0.0.1:8000/mcp", "http://127.0.0.1:8000/mcp/"):
            raw_url = f"http://127.0.0.1:{port}/mcp"
        self.mcp_url = raw_url.rstrip("/")
        if not self.mcp_url.endswith("/"):
            self.mcp_url = self.mcp_url + "/"
        self.bearer_token = bearer_token
        self.headers = {"Authorization": f"Bearer {bearer_token}"}
        self._active_session: Optional[ClientSession] = None

    @asynccontextmanager
    async def session(self) -> AsyncIterator["TwiggyMCPClient"]:
        """Open a single persistent MCP Streamable HTTP session reused across multiple tool calls."""
        async with create_mcp_http_client(headers=self.headers) as http_client:
            async with streamable_http_client(self.mcp_url, http_client=http_client) as streams:
                read_stream, write_stream = streams[0], streams[1]
                async with ClientSession(read_stream, write_stream) as mcp_session:
                    await mcp_session.initialize()
                    self._active_session = mcp_session
                    try:
                        yield self
                    finally:
                        self._active_session = None

    async def list_tools(self) -> List[Dict[str, Any]]:
        if self._active_session is not None:
            tools_resp = await self._active_session.list_tools()
        else:
            async with self.session():
                return await self.list_tools()
        return [
            {
                "name": t.name,
                "description": t.description or "",
                "inputSchema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {},
            }
            for t in tools_resp.tools
        ]

    async def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        args = {k: v for k, v in (arguments or {}).items() if v is not None}
        if self._active_session is not None:
            result = await self._active_session.call_tool(name, args)
            return _extract_tool_payload(result)
        async with self.session():
            return await self.call_tool(name, args)
