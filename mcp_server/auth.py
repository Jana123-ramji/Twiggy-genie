"""Bearer-token authentication middleware and request context for the Twiggy MCP Server."""
from __future__ import annotations

from contextvars import ContextVar
from typing import Optional

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.auth.deps import resolve_user_from_token
from backend.app.database import SessionLocal

_current_user_id: ContextVar[Optional[str]] = ContextVar("mcp_current_user_id", default=None)
_current_bearer_token: ContextVar[Optional[str]] = ContextVar("mcp_current_bearer_token", default=None)


def get_mcp_user_id() -> str:
    user_id = _current_user_id.get()
    if not user_id:
        raise PermissionError("Unauthenticated MCP request: missing verified Bearer token.")
    return user_id


def get_mcp_bearer_token() -> str:
    token = _current_bearer_token.get()
    if not token:
        raise PermissionError("Missing Bearer token in MCP context.")
    return token


class MCPBearerAuthMiddleware:
    """ASGI middleware that requires a valid Bearer JWT for every request hitting /mcp."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow CORS preflight OPTIONS without auth header
        if scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            response = JSONResponse(
                status_code=401,
                content={"error": "Missing Bearer authentication token for /mcp."},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        raw_token = auth_header[7:].strip()
        if not raw_token:
            response = JSONResponse(
                status_code=401,
                content={"error": "Empty Bearer authentication token."},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        try:
            with SessionLocal() as db:
                user = resolve_user_from_token(db, raw_token)
                verified_user_id = user.id
        except Exception as exc:
            detail = getattr(exc, "detail", "Invalid or expired Bearer token.")
            response = JSONResponse(
                status_code=401,
                content={"error": str(detail)},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        tok_uid = _current_user_id.set(verified_user_id)
        tok_raw = _current_bearer_token.set(raw_token)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_user_id.reset(tok_uid)
            _current_bearer_token.reset(tok_raw)
