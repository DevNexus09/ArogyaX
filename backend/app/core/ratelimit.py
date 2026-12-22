import jwt
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from limits import parse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.requests import HTTPConnection

from app.core.errors import error_response
from app.core.security import decode_access_token


def user_or_ip(request: HTTPConnection) -> str:
    """Per-user key when a valid access token is sent, else per client IP."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        try:
            return "user:" + str(decode_access_token(auth[7:])["sub"])
        except jwt.InvalidTokenError:
            pass
    # Only reads .client, which WebSockets have too.
    return "ip:" + get_remote_address(request)  # type: ignore[arg-type]


# shortcut: in-memory limiter, move to Postgres/Redis if >1 instance
limiter = Limiter(key_func=user_or_ip, headers_enabled=False)
_DEFAULT_LIMIT = parse("120/minute")
_TOO_MANY = "Too many requests, please wait and try again"

# Routes that are hit before login get their own, stricter per-IP limits.
LOGIN_LIMIT = "10/minute"
REGISTER_LIMIT = "5/minute"
FORGOT_PASSWORD_LIMIT = "3/minute"  # noqa: S105 — a rate, not a password
per_ip = get_remote_address


async def default_rate_limit(request: HTTPConnection) -> None:
    """App-wide dependency: 120/min per user (or per IP before login).

    Not slowapi's middleware: it cannot see routes FastAPI 0.168 keeps inside included routers,
    so it would silently limit nothing. Same storage as the decorators, so limiter.reset() clears
    both. Takes an HTTPConnection so that it also covers WebSocket handshakes.
    """
    # Every open app polls /health without a token, and many can share one IP (carrier NAT): on the
    # common counter those polls would lock everyone there out of logging in.
    bucket = "health" if request.url.path == "/api/v1/health" else "default"
    if not limiter.limiter.hit(_DEFAULT_LIMIT, bucket, user_or_ip(request)):
        raise HTTPException(429, _TOO_MANY, headers={"Retry-After": "60"})


async def rate_limit_exceeded(request: Request, exc: Exception) -> JSONResponse:
    """Handler for slowapi's per-route decorators."""
    assert isinstance(exc, RateLimitExceeded)
    return error_response(429, "rate_limited", _TOO_MANY, headers={"Retry-After": "60"})
