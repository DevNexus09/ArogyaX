import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consents.models import Consent, ConsentKind, ConsentText, ConsentTextStatus
from app.modules.users.models import Locale


async def latest_consents(session: AsyncSession, user_id: uuid.UUID) -> dict[ConsentKind, Consent]:
    """The most recent consent row per kind for one user (kinds never answered are absent)."""
    stmt = (
        select(Consent)
        .where(Consent.user_id == user_id)
        .ext(distinct_on(Consent.kind))
        .order_by(Consent.kind, Consent.at.desc(), Consent.id.desc())
    )
    return {row.kind: row for row in await session.scalars(stmt)}


async def has_consent(session: AsyncSession, user_id: uuid.UUID, kind: ConsentKind) -> bool:
    """True only if the user's latest answer for this kind is a grant. Check before gated work."""
    stmt = (
        select(Consent.granted)
        .where(Consent.user_id == user_id, Consent.kind == kind)
        .order_by(Consent.at.desc(), Consent.id.desc())
        .limit(1)
    )
    return bool(await session.scalar(stmt))


async def approved_texts(session: AsyncSession, locale: Locale) -> dict[ConsentKind, ConsentText]:
    """Newest approved text per kind in one locale. Drafts are never served (Global Constraints)."""
    stmt = (
        select(ConsentText)
        .where(ConsentText.locale == locale, ConsentText.status == ConsentTextStatus.APPROVED)
        .ext(distinct_on(ConsentText.kind))
        .order_by(ConsentText.kind, ConsentText.version.desc())
    )
    return {row.kind: row for row in await session.scalars(stmt)}


async def is_approved_version(session: AsyncSession, kind: ConsentKind, version: int) -> bool:
    stmt = select(ConsentText.id).where(
        ConsentText.kind == kind,
        ConsentText.version == version,
        ConsentText.status == ConsentTextStatus.APPROVED,
    )
    return (await session.scalar(stmt.limit(1))) is not None
