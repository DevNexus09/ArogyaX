import logging
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

import structlog
from fastapi import Request, Response

REQUEST_ID_HEADER = "X-Request-ID"
# Client IP for this request, for audit ip_hash. Kept out of structlog's context on purpose:
# raw IPs must not land in every log line.
client_ip_var: ContextVar[str | None] = ContextVar("client_ip", default=None)


def configure_logging(level: int = logging.INFO) -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # Accept a caller-supplied id (trimmed, so it can't flood logs) or make one.
    request_id = request.headers.get(REQUEST_ID_HEADER, "")[:64] or uuid.uuid4().hex
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    client_ip_var.set(request.client.host if request.client else None)
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
