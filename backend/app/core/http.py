"""HTTP hardening: security headers (pure ASGI middleware) and the default body size limit."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

# Passed to FastAPI(max_body_size=…), which also covers chunked bodies; upload routes override it.
MAX_BODY_BYTES = 1024 * 1024

_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
}
_HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(_HEADERS)
                if get_settings().app_env == "production":
                    headers["Strict-Transport-Security"] = _HSTS
                # No server banner (uvicorn's own header is off via --no-server-header).
                del headers["server"]
            await send(message)

        await self.app(scope, receive, send_with_headers)
