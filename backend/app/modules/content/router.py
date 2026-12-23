import uuid
from datetime import datetime
from typing import Annotated, Any, Self

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import require_roles
from app.core.errors import AUTH_ERRORS, error_responses
from app.modules.auth.deps import SessionDep
from app.modules.content import service
from app.modules.content.models import ContentItemType, ContentPack, ContentPackStatus, Decision
from app.modules.content.service import ReviewStatus
from app.modules.users.models import User, UserRole

review_router = APIRouter(prefix="/review", tags=["review"], responses=AUTH_ERRORS)
manifest_router = APIRouter(tags=["manifest"])

ReviewReader = Annotated[User, Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN))]
# Only the doctor approves medical content; an admin can look but not decide.
Reviewer = Annotated[User, Depends(require_roles(UserRole.REVIEWER))]

# Raise it when a pack or model needs a newer app than the one people have installed.
MIN_APP_VERSION = "0.1.0"


class QueueItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_type: ContentItemType
    item_key: str
    version_id: uuid.UUID
    status: ReviewStatus


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    hash: str
    body: dict[str, Any]
    created_at: datetime
    source_commit: str | None


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: Decision
    comment: str
    reviewer_name: str
    reviewer_bmdc_no: str
    decided_at: datetime


class SourceOut(BaseModel):
    name: str
    url: str
    accessed: str


class ReviewItemOut(BaseModel):
    id: uuid.UUID
    item_type: ContentItemType
    item_key: str
    status: ReviewStatus
    current: VersionOut
    latest_decision: DecisionOut | None
    previous_approved: VersionOut | None
    sources: list[SourceOut]


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""

    @model_validator(mode="after")
    def _say_what_to_change(self) -> Self:
        if self.decision == Decision.CHANGES_REQUESTED and not self.comment:
            raise ValueError("A comment is required when requesting changes")
        return self


# shortcut: no paging, a row is ~200 bytes and content/ has a few hundred items; page it past ~2000.
@review_router.get("/queue")
async def list_review_queue(
    _: ReviewReader,
    session: SessionDep,
    item_type: Annotated[ContentItemType | None, Query(alias="type")] = None,
    review_status: Annotated[ReviewStatus | None, Query(alias="status")] = None,
) -> list[QueueItemOut]:
    rows = await service.review_queue(session, item_type, review_status)
    return [QueueItemOut.model_validate(row) for row in rows]


async def _item_out(session: AsyncSession, item_id: uuid.UUID) -> ReviewItemOut:
    rows = await service.current_items(session, item_id)
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    item, version, decision = rows[0]
    previous = await service.previous_approved(session, version)
    sources = version.body.get("frontmatter", {}).get("sources", [])
    return ReviewItemOut(
        id=item.id,
        item_type=item.item_type,
        item_key=item.item_key,
        status=service.review_status(decision),
        current=VersionOut.model_validate(version),
        latest_decision=DecisionOut.model_validate(decision) if decision else None,
        previous_approved=VersionOut.model_validate(previous) if previous else None,
        sources=[SourceOut(**source) for source in sources],
    )


@review_router.get("/items/{item_id}", responses=error_responses(404))
async def get_review_item(
    item_id: uuid.UUID, _: ReviewReader, session: SessionDep
) -> ReviewItemOut:
    return await _item_out(session, item_id)


@review_router.post("/versions/{version_id}/decision", responses=error_responses(404, 409))
async def decide_version(
    version_id: uuid.UUID, body: DecisionIn, reviewer: Reviewer, session: SessionDep
) -> ReviewItemOut:
    try:
        item = await service.decide(session, version_id, reviewer, body.decision, body.comment)
    except service.ReviewConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
    return await _item_out(session, item.id)


class PackRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: str
    url: str
    sha256: str
    size: int


class ManifestOut(BaseModel):
    content_pack: PackRef | None
    models: list[dict[str, Any]]  # typed when the model registry exists (Task 5.9)
    min_app_version: str


@manifest_router.get("/manifest")
async def get_manifest(session: SessionDep, response: Response) -> ManifestOut:
    """What a device should download. Public: it lists published, doctor-approved content only."""
    pack = await session.scalar(
        select(ContentPack)
        .where(ContentPack.status == ContentPackStatus.PUBLISHED)
        .order_by(ContentPack.published_at.desc())
        .limit(1)
    )
    response.headers["Cache-Control"] = "public, max-age=300"
    return ManifestOut(
        content_pack=PackRef.model_validate(pack) if pack else None,
        models=[],
        min_app_version=MIN_APP_VERSION,
    )
