import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.models.base import utcnow

_ALGORITHM = "HS256"
_EMAIL_TOKEN_TTL = timedelta(hours=24)
_RESET_TOKEN_TTL = timedelta(minutes=30)
_hasher = PasswordHasher()  # argon2id with the library's current recommended parameters


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _encode(sub: str, typ: str, ttl: timedelta, **claims: Any) -> str:
    now = utcnow()
    payload = {"sub": sub, "typ": typ, "iat": now, "exp": now + ttl, **claims}
    return jwt.encode(payload, get_settings().jwt_secret.get_secret_value(), algorithm=_ALGORITHM)


def _decode(token: str, typ: str, required: list[str]) -> dict[str, Any]:
    """Raises jwt.InvalidTokenError on a bad signature, expiry, missing claim or wrong type."""
    claims: dict[str, Any] = jwt.decode(
        token,
        get_settings().jwt_secret.get_secret_value(),
        algorithms=[_ALGORITHM],
        options={"require": ["sub", "typ", "iat", "exp", *required]},
    )
    # typ keeps an email-verification token from ever working as an access token, and back.
    if claims["typ"] != typ:
        raise jwt.InvalidTokenError("wrong token type")
    return claims


def create_access_token(user_id: uuid.UUID, role: str) -> str:
    ttl = timedelta(minutes=get_settings().jwt_access_ttl_min)
    return _encode(str(user_id), "access", ttl, role=role, jti=uuid.uuid4().hex)


def decode_access_token(token: str) -> dict[str, Any]:
    return _decode(token, "access", ["role", "jti"])


def create_email_token(user_id: uuid.UUID) -> str:
    return _encode(str(user_id), "verify_email", _EMAIL_TOKEN_TTL)


def decode_email_token(token: str) -> uuid.UUID:
    try:
        return uuid.UUID(_decode(token, "verify_email", [])["sub"])
    except ValueError as exc:
        raise jwt.InvalidTokenError("bad subject") from exc


def _password_fingerprint(password_hash: str) -> str:
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def create_reset_token(user_id: uuid.UUID, password_hash: str) -> str:
    """30-minute password-reset token. It carries a fingerprint of the current password hash, so
    it stops working as soon as the password changes: single-use without a token table."""
    return _encode(
        str(user_id), "reset_password", _RESET_TOKEN_TTL, pwf=_password_fingerprint(password_hash)
    )


def reset_token_user_id(token: str) -> uuid.UUID:
    """Subject of a valid, unexpired reset token (the fingerprint is checked separately)."""
    try:
        return uuid.UUID(_decode(token, "reset_password", ["pwf"])["sub"])
    except ValueError as exc:
        raise jwt.InvalidTokenError("bad subject") from exc


def decode_reset_token(token: str, password_hash: str) -> uuid.UUID:
    claims = _decode(token, "reset_password", ["pwf"])
    if not hmac.compare_digest(claims["pwf"], _password_fingerprint(password_hash)):
        raise jwt.InvalidTokenError("password already changed")
    return reset_token_user_id(token)


def hash_ip(ip: str | None) -> str | None:
    """Keyed hash (HMAC-SHA256) of a client IP: lets abuse be correlated without storing the IP."""
    if not ip:
        return None
    key = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(key, f"ip:{ip}".encode(), hashlib.sha256).hexdigest()


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """Returns (raw token for the client, sha256 hex to store)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)
