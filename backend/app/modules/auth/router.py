import uuid
from datetime import timedelta
from functools import cache

import jwt
import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core import mailer
from app.core.config import get_settings
from app.core.errors import AUTH_ERRORS, error_responses
from app.core.ids import uuid7
from app.core.ratelimit import (
    FORGOT_PASSWORD_LIMIT,
    LOGIN_LIMIT,
    REGISTER_LIMIT,
    limiter,
    per_ip,
)
from app.core.security import (
    create_access_token,
    create_email_token,
    create_reset_token,
    decode_email_token,
    decode_reset_token,
    hash_password,
    hash_token,
    new_refresh_token,
    reset_token_user_id,
    verify_password,
)
from app.models.base import utcnow
from app.modules.audit import service as audit_service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.auth.passwords import password_problem
from app.modules.auth.schemas import (
    ForgotPasswordIn,
    LoginIn,
    LogoutIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    VerifyEmailIn,
)
from app.modules.users.models import Locale, RefreshToken, User, UserStatus
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
log = structlog.get_logger()

MAX_FAILED_LOGINS = 5
LOCK_DURATION = timedelta(minutes=15)
# One message for wrong email, wrong password and locked account: no user enumeration.
LOGIN_FAILED = "Invalid email or password, or the account is temporarily locked"


@cache
def _dummy_hash() -> str:
    return hash_password("timing-equaliser-not-a-real-password")


def _verification_mail(user: User, token: str) -> tuple[str, str]:
    link = f"{get_settings().frontend_url}/verify-email?token={token}"
    if user.locale == Locale.BN:
        return (
            "ArogyaX — আপনার ইমেইল যাচাই করুন",
            f"আপনার ArogyaX অ্যাকাউন্ট চালু করতে এই লিংকটি খুলুন (২৪ ঘণ্টা বৈধ):\n{link}\n",
        )
    return (
        "ArogyaX — verify your email",
        f"Open this link to activate your ArogyaX account (valid for 24 hours):\n{link}\n",
    )


async def _issue_tokens(
    session: SessionDep, user: User, family_id: uuid.UUID | None, device_label: str | None
) -> tuple[TokenOut, RefreshToken]:
    raw, token_hash = new_refresh_token()
    row = RefreshToken(
        id=uuid7(),
        user_id=user.id,
        family_id=family_id or uuid7(),
        token_hash=token_hash,
        device_label=device_label,
        expires_at=utcnow() + timedelta(days=get_settings().refresh_ttl_days),
    )
    session.add(row)
    out = TokenOut(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=raw,
        expires_in=get_settings().jwt_access_ttl_min * 60,
        user=UserOut.model_validate(user),
    )
    return out, row


@router.post("/register", status_code=status.HTTP_201_CREATED, responses=error_responses(409))
@limiter.limit(REGISTER_LIMIT, key_func=per_ip)
async def register(request: Request, body: RegisterIn, session: SessionDep) -> UserOut:
    user = User(email=body.email, password_hash=hash_password(body.password), locale=body.locale)
    session.add(user)
    try:
        await session.commit()  # citext unique index catches any case-variant duplicate
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered") from exc
    await session.refresh(user)

    subject, text = _verification_mail(user, create_email_token(user.id))
    try:
        await mailer.send_email(user.email, subject, text)
    except Exception:
        # shortcut: no resend endpoint or outbox yet, so a failed send leaves the user pending;
        # Phase 11's email_outbox adds retries.
        log.exception("verification_email_failed", user_id=str(user.id))
    return UserOut.model_validate(user)


@router.post("/verify-email", responses=error_responses(400))
async def verify_email(body: VerifyEmailIn, session: SessionDep) -> UserOut:
    try:
        user_id = decode_email_token(body.token)
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired token") from exc
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired token")
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    if user.status == UserStatus.PENDING_VERIFICATION:
        user.status = UserStatus.ACTIVE
    await session.flush()
    out = UserOut.model_validate(user)
    await session.commit()
    return out


@router.post("/login", responses=error_responses(401, 403))
@limiter.limit(LOGIN_LIMIT, key_func=per_ip)
async def login(request: Request, body: LoginIn, session: SessionDep) -> TokenOut:
    user = (
        await session.execute(select(User).where(User.email == body.email).with_for_update())
    ).scalar_one_or_none()
    if user is None:
        verify_password(body.password, _dummy_hash())  # same cost as a real check
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, LOGIN_FAILED)

    now = utcnow()
    if user.locked_until is not None and user.locked_until > now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, LOGIN_FAILED)

    if not verify_password(body.password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = now + LOCK_DURATION
            user.failed_login_count = 0
        await session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, LOGIN_FAILED)

    user.failed_login_count = 0
    user.locked_until = None
    if user.status == UserStatus.PENDING_VERIFICATION:
        await session.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Email address is not verified yet")
    if user.status != UserStatus.ACTIVE:
        await session.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is suspended")

    out, _ = await _issue_tokens(session, user, None, body.device_label)
    await session.commit()
    return out


def _reset_mail(user: User, token: str) -> tuple[str, str]:
    link = f"{get_settings().frontend_url}/reset-password?token={token}"
    if user.locale == Locale.BN:
        return (
            "ArogyaX — পাসওয়ার্ড নতুন করে সেট করুন",
            "পাসওয়ার্ড নতুন করে সেট করতে এই লিংকটি খুলুন (৩০ মিনিট বৈধ, একবারই ব্যবহার করা যাবে):\n"
            f"{link}\n\nআপনি এটি না চাইলে এই ইমেইলটি উপেক্ষা করুন।\n",
        )
    return (
        "ArogyaX — reset your password",
        f"Open this link to choose a new password (valid for 30 minutes, works once):\n{link}\n\n"
        "If you did not ask for this, ignore this email.\n",
    )


async def _send_quietly(to: str, subject: str, text: str) -> None:
    try:
        await mailer.send_email(to, subject, text)
    except Exception:
        log.exception("email_send_failed")


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(FORGOT_PASSWORD_LIMIT, key_func=per_ip)
async def forgot_password(
    request: Request, body: ForgotPasswordIn, session: SessionDep, background: BackgroundTasks
) -> None:
    """Always 202. Mail goes out in the background, so response time does not reveal whether
    the account exists."""
    user = (
        await session.execute(select(User).where(User.email == body.email))
    ).scalar_one_or_none()
    if user is not None and user.status == UserStatus.ACTIVE:
        subject, text = _reset_mail(user, create_reset_token(user.id, user.password_hash))
        background.add_task(_send_quietly, user.email, subject, text)


@router.post(
    "/reset-password", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(400)
)
async def reset_password(body: ResetPasswordIn, session: SessionDep) -> None:
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired token")
    try:
        user = await session.get(User, reset_token_user_id(body.token), with_for_update=True)
        if user is None or user.status != UserStatus.ACTIVE:
            raise invalid
        decode_reset_token(body.token, user.password_hash)  # fails once the password changed
    except jwt.InvalidTokenError as exc:
        raise invalid from exc

    problem = password_problem(body.new_password, user.email)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)

    user.password_hash = hash_password(body.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    # Whoever knew the old password may hold sessions: end them all.
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    await audit_service.record_audit(session, user, "user.password_reset", "user", user.id)
    await session.commit()


async def _token_row(session: SessionDep, raw: str) -> RefreshToken | None:
    stmt = select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw))
    return (await session.execute(stmt.with_for_update())).scalar_one_or_none()


async def _unused_replacement(
    session: SessionDep, row: RefreshToken, request_id: uuid.UUID | None
) -> RefreshToken | None:
    """The token issued for `row` by this same request, if still unused: its answer was lost."""
    if request_id is None or row.rotated_by_request != request_id or row.replaced_by is None:
        return None
    new = await session.get(RefreshToken, row.replaced_by, with_for_update=True)
    return new if new is not None and new.revoked_at is None else None


@router.post("/refresh", responses=error_responses(401))
async def refresh(body: RefreshIn, session: SessionDep) -> TokenOut:
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    row = await _token_row(session, body.refresh_token)
    if row is None:
        raise invalid

    now = utcnow()
    lost = await _unused_replacement(session, row, body.request_id)
    if row.revoked_at is not None and lost is None:
        # A revoked token came back: it was stolen or replayed. Kill the whole family.
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        log.warning("refresh_token_reuse", user_id=str(row.user_id), family=str(row.family_id))
        await session.commit()
        raise invalid

    user = await session.get(User, row.user_id)
    if row.expires_at <= now or user is None or user.status != UserStatus.ACTIVE:
        raise invalid

    out, new_row = await _issue_tokens(session, user, row.family_id, row.device_label)
    await session.flush()  # new row must exist before the old one points at it
    if lost is not None:
        lost.revoked_at = now
    row.revoked_at = now
    row.replaced_by = new_row.id
    row.rotated_by_request = body.request_id
    await session.commit()
    return out


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: LogoutIn, session: SessionDep) -> None:
    row = await _token_row(session, body.refresh_token)
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        await session.commit()


@router.get("/me", responses=AUTH_ERRORS)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
