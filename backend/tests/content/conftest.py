import json
import shutil
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.content import service
from app.modules.content.models import ContentItem, ContentVersion, Decision
from app.modules.users.models import User, UserRole
from tests.conftest import MakeUser

REPO = Path(__file__).resolve().parents[3]
FIXTURES = REPO / "ml" / "tests" / "fixtures"  # the ml tests' tree, so both sides hash one source

CONSENT = "---\nkind: online_ai\nversion: 1\nlocale: en\nauthoring_status: ready\n---\nTest text.\n"

Approve = Callable[..., Awaitable[None]]


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "content"
    shutil.copytree(FIXTURES / "content", root)
    return root


def edit_json(root: Path, rel: str, change: Callable[[Any], object]) -> None:
    data = json.loads((root / rel).read_text("utf-8"))
    change(data)
    (root / rel).write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def add_consent(root: Path, text: str = CONSENT) -> None:
    (root / "consents").mkdir(exist_ok=True)
    (root / "consents" / "online_ai.en.md").write_text(text, "utf-8")


@pytest.fixture
async def doctor(make_user: MakeUser) -> User:
    return await make_user(UserRole.REVIEWER, full_name="Dr Test", bmdc_reg_no="A-12345")


async def current_version(session: AsyncSession, key: str) -> ContentVersion:
    stmt = (
        select(ContentVersion)
        .join(ContentItem, ContentItem.id == ContentVersion.item_id)
        .where(ContentItem.item_key == key, ContentVersion.hash == ContentItem.current_hash)
    )
    return (await session.scalars(stmt)).one()


@pytest.fixture
def approve(db_session: AsyncSession, doctor: User) -> Approve:
    """Approve the current version of the given keys; no keys = everything."""

    async def _approve(*keys: str) -> None:
        wanted = keys or tuple(await db_session.scalars(select(ContentItem.item_key)))
        for key in wanted:
            version = await current_version(db_session, key)
            await service.decide(db_session, version.id, doctor, Decision.APPROVED, "")

    return _approve
