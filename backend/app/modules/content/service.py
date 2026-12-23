"""Import content files, record doctor decisions, and move decisions to and from git."""

import asyncio
import enum
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.ids import uuid7
from app.models.base import utcnow
from app.modules.audit import service as audit_service
from app.modules.consents.models import ConsentKind, ConsentText, ConsentTextStatus
from app.modules.content.hashing import ContentError, load_items, read_objects
from app.modules.content.models import (
    ContentItem,
    ContentItemType,
    ContentVersion,
    Decision,
    ReviewDecision,
)
from app.modules.users.models import Locale, User


class ReviewStatus(enum.StrEnum):
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


class ReviewConflict(Exception):
    """The decision cannot be recorded; the message says why."""


@dataclass
class ImportResult:
    new_items: int = 0
    new_versions: int = 0
    missing: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)


async def _consent_text(session: AsyncSession, key: str, body: dict[str, Any]) -> ConsentText:
    """The consent_texts row (new or draft) for this file; refuses a change to frozen wording."""
    try:
        meta = body["frontmatter"]
        kind, version = ConsentKind(meta["kind"]), int(meta["version"])
        locale = Locale(meta["locale"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ContentError(f"{key}: bad front-matter ({exc!r})") from exc
    row = await session.scalar(
        select(ConsentText).where(
            ConsentText.kind == kind,
            ConsentText.version == version,
            ConsentText.locale == locale,
        )
    )
    if row is None:
        return ConsentText(kind=kind, version=version, locale=locale, body=body["markdown"])
    if row.body != body["markdown"] and row.status != ConsentTextStatus.DRAFT:
        raise ContentError(
            f"{key}: version {version} is {row.status.value}; bump `version` to change its wording"
        )
    return row


async def import_content(
    session: AsyncSession, root: Path, source_commit: str | None, retire_missing: bool = False
) -> ImportResult:
    """Add a version for every new or changed file. Never deletes; the review starts again only for
    wording that no doctor has decided on yet."""
    sources = await asyncio.to_thread(load_items, root)
    items = {(i.item_type, i.item_key): i for i in await session.scalars(select(ContentItem))}
    versions = {
        (item_id, hash_)
        for item_id, hash_ in await session.execute(
            select(ContentVersion.item_id, ContentVersion.hash)
        )
    }
    result = ImportResult()
    for source in sources:
        if source.type == ContentItemType.CONSENT_TEXT:
            await _consent_text(session, source.key, source.body)
        item = items.pop((source.type, source.key), None)
        if item is None:
            item = ContentItem(
                id=uuid7(), item_type=source.type, item_key=source.key, current_hash=""
            )
            session.add(item)
            result.new_items += 1
        item.current_hash = source.hash
        item.retired_at = None
        if (item.id, source.hash) not in versions:
            await session.flush()  # the item row first: its version points to it
            session.add(
                ContentVersion(
                    item_id=item.id,
                    hash=source.hash,
                    body=source.body,
                    source_commit=source_commit,
                )
            )
            result.new_versions += 1
    for (type_, key), item in items.items():
        if item.retired_at is not None:
            continue
        if retire_missing:
            item.retired_at = utcnow()
        (result.retired if retire_missing else result.missing).append(f"{type_.value}:{key}")
    await session.commit()
    return result


_latest = aliased(
    ReviewDecision,
    select(ReviewDecision)
    .ext(distinct_on(ReviewDecision.version_id))
    .order_by(ReviewDecision.version_id, ReviewDecision.decided_at.desc(), ReviewDecision.id.desc())
    .subquery(),
)


def review_status(decision: ReviewDecision | None) -> ReviewStatus:
    return ReviewStatus(decision.decision.value) if decision else ReviewStatus.IN_REVIEW


async def current_items(
    session: AsyncSession, item_id: uuid.UUID | None = None
) -> list[tuple[ContentItem, ContentVersion, ReviewDecision | None]]:
    """Items in use, each with its current version and the latest decision on that version."""
    stmt = (
        select(ContentItem, ContentVersion, _latest)
        .join(
            ContentVersion,
            (ContentVersion.item_id == ContentItem.id)
            & (ContentVersion.hash == ContentItem.current_hash),
        )
        .outerjoin(_latest, _latest.version_id == ContentVersion.id)
        .where(ContentItem.retired_at.is_(None))
        .order_by(ContentItem.item_type, ContentItem.item_key)
    )
    if item_id is not None:
        stmt = stmt.where(ContentItem.id == item_id)
    return [(i, v, decision) for i, v, decision in await session.execute(stmt)]


@dataclass(frozen=True)
class QueueRow:
    id: uuid.UUID
    item_type: ContentItemType
    item_key: str
    version_id: uuid.UUID
    status: ReviewStatus


async def review_queue(
    session: AsyncSession,
    item_type: ContentItemType | None = None,
    status: ReviewStatus | None = None,
) -> list[QueueRow]:
    rows = [
        QueueRow(item.id, item.item_type, item.item_key, version.id, review_status(decision))
        for item, version, decision in await current_items(session)
    ]
    return [r for r in rows if item_type in (None, r.item_type) and status in (None, r.status)]


async def previous_approved(
    session: AsyncSession, current: ContentVersion
) -> ContentVersion | None:
    """The most recently approved other version of the same item, to diff against."""
    return await session.scalar(
        select(ContentVersion)
        .join(_latest, _latest.version_id == ContentVersion.id)
        .where(
            ContentVersion.item_id == current.item_id,
            ContentVersion.id != current.id,
            _latest.decision == Decision.APPROVED,
        )
        .order_by(_latest.decided_at.desc())
        .limit(1)
    )


async def _apply_to_consent_text(
    session: AsyncSession, item: ContentItem, version: ContentVersion
) -> None:
    """Patients are served consent_texts, so its status follows the latest decision."""
    if item.item_type != ContentItemType.CONSENT_TEXT:
        return
    await session.flush()
    latest = await session.scalar(
        select(ReviewDecision.decision)
        .where(ReviewDecision.version_id == version.id)
        .order_by(ReviewDecision.decided_at.desc(), ReviewDecision.id.desc())
        .limit(1)
    )
    row = await _consent_text(session, item.item_key, version.body)
    row.body = version.body["markdown"]
    if latest == Decision.APPROVED:
        row.status = ConsentTextStatus.APPROVED
    elif row.status == ConsentTextStatus.APPROVED:
        row.status = ConsentTextStatus.IN_REVIEW
    session.add(row)


async def decide(
    session: AsyncSession, version_id: uuid.UUID, reviewer: User, decision: Decision, comment: str
) -> ContentItem | None:
    """Record a decision on an item's current version. None if there is no such version."""
    version = await session.get(ContentVersion, version_id)
    if version is None:
        return None
    # Locked: an import must not swap the wording while the doctor's decision is being saved.
    item = await session.get(ContentItem, version.item_id, with_for_update=True)
    if item is None or item.retired_at is not None or item.current_hash != version.hash:
        raise ReviewConflict("This is no longer the current version: reload and review the new one")
    if not reviewer.full_name or not reviewer.bmdc_reg_no:
        raise ReviewConflict("Your name and BMDC number are not set: ask an admin to add them")
    session.add(
        ReviewDecision(
            version_id=version.id,
            reviewer_id=reviewer.id,
            reviewer_name=reviewer.full_name,
            reviewer_bmdc_no=reviewer.bmdc_reg_no,
            decision=decision,
            comment=comment,
        )
    )
    try:
        await _apply_to_consent_text(session, item, version)
    except ContentError as exc:
        raise ReviewConflict(str(exc)) from exc
    await audit_service.record_audit(
        session,
        reviewer,
        "review.decision",
        "content_version",
        version.id,
        meta={"item": f"{item.item_type.value}:{item.item_key}", "decision": decision.value},
    )
    await session.commit()
    return item


_NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ApprovalRecord(BaseModel):
    """One file in content/approvals/ (content/schemas/approval.schema.json)."""

    model_config = ConfigDict(extra="forbid")

    item_type: ContentItemType
    item_id: _NonBlank
    content_hash: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    reviewer_name: Annotated[_NonBlank, StringConstraints(max_length=120)]
    reviewer_bmdc_no: Annotated[_NonBlank, StringConstraints(max_length=32)]
    decision: Decision
    comment: str
    decided_at: AwareDatetime


async def export_approvals(session: AsyncSession, out: Path) -> int:
    """One file per decision, named so that exporting again rewrites the same files."""
    rows = (
        await session.execute(
            select(ContentItem, ContentVersion, ReviewDecision)
            .join(ContentVersion, ContentVersion.item_id == ContentItem.id)
            .join(ReviewDecision, ReviewDecision.version_id == ContentVersion.id)
        )
    ).all()

    def write() -> None:
        out.mkdir(parents=True, exist_ok=True)
        for item, version, decision in rows:
            record = ApprovalRecord(
                item_type=item.item_type,
                item_id=item.item_key,
                content_hash=version.hash,
                reviewer_name=decision.reviewer_name,
                reviewer_bmdc_no=decision.reviewer_bmdc_no,
                decision=decision.decision,
                comment=decision.comment,
                decided_at=decision.decided_at,
            ).model_dump(mode="json")
            stamp = f"{decision.decided_at:%Y%m%dT%H%M%S%f}"
            name = f"{item.item_type.value}.{item.item_key}.{version.hash[:12]}.{stamp}.json"
            text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
            (out / name).write_text(text, "utf-8")

    await asyncio.to_thread(write)
    return len(rows)


def _read_approvals(directory: Path) -> list[ApprovalRecord]:
    if not directory.is_dir():
        raise ContentError(f"{directory}: no such folder")
    records = []
    for path in sorted(directory.glob("*.json")):
        try:
            records += [ApprovalRecord.model_validate(obj) for obj in read_objects(path)]
        except (ValidationError, ValueError) as exc:
            raise ContentError(f"{path.name}: {exc}") from exc
    return records


@dataclass
class LoadResult:
    loaded: int = 0
    unknown: int = 0  # decisions on wording that was never imported here


async def load_approvals(session: AsyncSession, directory: Path) -> LoadResult:
    """Copy decisions from git into this database. Safe to repeat."""
    records = await asyncio.to_thread(_read_approvals, directory)
    versions = {
        (item.item_type, item.item_key, version.hash): (item, version)
        for item, version in await session.execute(
            select(ContentItem, ContentVersion).join(
                ContentVersion, ContentVersion.item_id == ContentItem.id
            )
        )
    }
    known = {
        (version_id, decided_at)
        for version_id, decided_at in await session.execute(
            select(ReviewDecision.version_id, ReviewDecision.decided_at)
        )
    }
    result = LoadResult()
    for record in records:
        found = versions.get((record.item_type, record.item_id, record.content_hash))
        if found is None:
            result.unknown += 1
            continue
        item, version = found
        if (version.id, record.decided_at) in known:
            continue
        known.add((version.id, record.decided_at))
        session.add(
            ReviewDecision(
                version_id=version.id,
                reviewer_name=record.reviewer_name,
                reviewer_bmdc_no=record.reviewer_bmdc_no,
                decision=record.decision,
                comment=record.comment,
                decided_at=record.decided_at,
            )
        )
        await _apply_to_consent_text(session, item, version)
        await audit_service.record_audit(
            session,
            None,
            "review.load_decision",
            "content_version",
            version.id,
            meta={"item": f"{item.item_type.value}:{item.item_key}"},
        )
        result.loaded += 1
    await session.commit()
    return result
