from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.core.errors import AUTH_ERRORS, error_responses
from app.modules.audit import service as audit_service
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.profiles.models import PatientProfile
from app.modules.profiles.schemas import ProfileFields, ProfileIn, ProfileOut
from app.modules.sync.changelog import lock_owner

router = APIRouter(prefix="/me", tags=["profile"], responses=AUTH_ERRORS)
_FIELDS = tuple(ProfileFields.model_fields)


async def _own_profile(session: SessionDep, user: CurrentUser) -> PatientProfile | None:
    stmt = select(PatientProfile).where(
        PatientProfile.user_id == user.id, PatientProfile.deleted_at.is_(None)
    )
    return (await session.execute(stmt.with_for_update())).scalar_one_or_none()


@router.get("/profile", responses=error_responses(404))
async def get_profile(user: CurrentUser, session: SessionDep) -> ProfileOut:
    profile = await _own_profile(session, user)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No profile yet")
    return ProfileOut.model_validate(profile)


@router.put("/profile", responses=error_responses(409))
async def put_profile(body: ProfileIn, user: CurrentUser, session: SessionDep) -> ProfileOut:
    await lock_owner(session, user.id)  # same lock order as sync push
    profile = await _own_profile(session, user)
    server_version = profile.version if profile else 0
    if body.version != server_version:
        # Optimistic concurrency (design §7): server wins, the client gets the server copy.
        server = ProfileOut.model_validate(profile).model_dump(mode="json") if profile else None
        raise HTTPException(status.HTTP_409_CONFLICT, detail={"server": server})

    values = body.model_dump(include=set(_FIELDS))
    if profile is None:
        profile = PatientProfile(user_id=user.id, owner_id=user.id, **values)
        if body.id is not None:
            profile.id = body.id
        session.add(profile)
        action, changed = "profile.create", sorted(body.model_fields_set & set(_FIELDS))
    else:
        changed = sorted(k for k, v in values.items() if getattr(profile, k) != v)
        for key in changed:
            setattr(profile, key, values[key])
        profile.version += 1
        action = "profile.update"

    await session.flush()
    await audit_service.record_audit(
        session, user, action, "patient_profile", profile.id, meta={"fields": changed}
    )
    await session.refresh(profile)  # server-side updated_at / defaults
    out = ProfileOut.model_validate(profile)
    await session.commit()
    return out
