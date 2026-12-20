from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.core.errors import AUTH_ERRORS
from app.core.security import hash_ip
from app.modules.audit import service as audit_service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.consents.models import Consent, ConsentKind
from app.modules.consents.service import approved_texts, is_approved_version, latest_consents
from app.modules.users.models import Locale

router = APIRouter(prefix="/me", tags=["consent"], responses=AUTH_ERRORS)


class ConsentTextOut(BaseModel):
    version: int
    locale: Locale
    body: str


class ConsentState(BaseModel):
    kind: ConsentKind
    granted: bool
    text_version: int | None
    at: datetime | None
    text: ConsentTextOut | None = None  # newest approved text to show; None until approved


class ConsentIn(BaseModel):
    kind: ConsentKind
    granted: bool
    text_version: int = Field(ge=1)


@router.get("/consents")
async def list_consents(user: CurrentUser, session: SessionDep) -> list[ConsentState]:
    latest = await latest_consents(session, user.id)
    texts = await approved_texts(session, user.locale)
    states = []
    for kind in ConsentKind:
        row, text = latest.get(kind), texts.get(kind)
        states.append(
            ConsentState(
                kind=kind,
                granted=bool(row and row.granted),
                text_version=row.text_version if row else None,
                at=row.at if row else None,
                text=ConsentTextOut(version=text.version, locale=text.locale, body=text.body)
                if text
                else None,
            )
        )
    return states


@router.post("/consents", status_code=status.HTTP_201_CREATED)
async def record_consent(
    body: ConsentIn, request: Request, user: CurrentUser, session: SessionDep
) -> ConsentState:
    # A grant must point at wording a reviewer approved. Revoking is always allowed.
    if body.granted and not await is_approved_version(session, body.kind, body.text_version):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "No approved consent text for this version"
        )
    row = Consent(
        user_id=user.id,
        kind=body.kind,
        text_version=body.text_version,
        granted=body.granted,
        ip_hash=hash_ip(request.client.host if request.client else None),
    )
    session.add(row)
    await session.flush()
    await audit_service.record_audit(
        session,
        user,
        "consent.grant" if body.granted else "consent.revoke",
        "consent",
        row.id,
        meta={"kind": body.kind.value, "text_version": body.text_version},
    )
    out = ConsentState(kind=row.kind, granted=row.granted, text_version=row.text_version, at=row.at)
    await session.commit()
    return out
