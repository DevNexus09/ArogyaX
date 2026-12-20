"""Load content/consents/<kind>.<locale>.md into consent_texts. New rows are always `draft`."""

import asyncio
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consents.models import ConsentKind, ConsentText, ConsentTextStatus
from app.modules.users.models import Locale

# backend/app/modules/consents/seed.py -> repo root. Not in the Docker image: seed from a checkout.
CONSENTS_DIR = Path(__file__).resolve().parents[4] / "content" / "consents"


class SeedError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedConsent:
    kind: ConsentKind
    version: int
    locale: Locale
    body: str


def parse_consent_file(path: Path) -> ParsedConsent:
    text = path.read_text(encoding="utf-8")
    # shortcut: flat `key: value` front-matter only; switch to python-frontmatter (Phase 4 adds it
    # to the ml workspace) if these files ever need lists or nesting.
    parts = text.split("---\n", 2)
    if len(parts) != 3 or parts[0].strip():
        raise SeedError(f"{path.name}: missing --- front-matter block")
    meta = dict(
        (k.strip(), v.strip())
        for k, _, v in (line.partition(":") for line in parts[1].splitlines() if line.strip())
    )
    body = parts[2].strip()
    try:
        parsed = ParsedConsent(
            kind=ConsentKind(meta.get("kind", "")),
            version=int(meta.get("version", "")),
            locale=Locale(meta.get("locale", "")),
            body=body,
        )
    except ValueError as exc:
        raise SeedError(f"{path.name}: bad front-matter ({exc})") from exc
    if not body or parsed.version < 1:
        raise SeedError(f"{path.name}: empty body or version < 1")
    return parsed


def load_consent_dir(directory: Path) -> list[tuple[Path, ParsedConsent]]:
    return [(p, parse_consent_file(p)) for p in sorted(directory.glob("*.*.md"))]


async def seed_consent_texts(
    session: AsyncSession, directory: Path = CONSENTS_DIR
) -> dict[str, int]:
    """Insert new (kind, version, locale) rows as draft; update a draft's body if it changed.

    Refuses to change the body of a version already in review, approved or retired: wording that
    patients may have agreed to never changes silently. Commits only if every file is valid.
    """
    counts = {"created": 0, "updated": 0}
    items = await asyncio.to_thread(load_consent_dir, directory)  # all files valid first
    for path, item in items:
        row = await session.scalar(
            select(ConsentText).where(
                ConsentText.kind == item.kind,
                ConsentText.version == item.version,
                ConsentText.locale == item.locale,
            )
        )
        if row is None:
            session.add(
                ConsentText(
                    kind=item.kind,
                    version=item.version,
                    locale=item.locale,
                    body=item.body,
                    status=ConsentTextStatus.DRAFT,
                )
            )
            counts["created"] += 1
        elif row.body != item.body:
            if row.status != ConsentTextStatus.DRAFT:
                message = (
                    f"{path.name}: version {item.version} is {row.status.value}; "
                    "bump `version` to change its wording"
                )
                await session.rollback()  # expires row: build the message first
                raise SeedError(message)
            row.body = item.body
            counts["updated"] += 1
    await session.commit()
    return counts
