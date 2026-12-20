"""Admin CLI: `arogyax create-admin`, `arogyax set-role`, `arogyax seed-consents`."""

import asyncio
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.db import build_engine
from app.core.security import hash_password
from app.models.base import utcnow
from app.modules.audit import service as audit_service
from app.modules.auth.passwords import password_problem
from app.modules.consents.seed import CONSENTS_DIR, SeedError, seed_consent_texts
from app.modules.users.models import User, UserRole, UserStatus

app = typer.Typer(no_args_is_help=True, help="ArogyaX admin tools.")


def _sessions() -> async_sessionmaker[AsyncSession]:
    # Separate from the API's pooled engine: one short-lived process, one event loop.
    engine = build_engine(get_settings().database_url, poolclass=NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


def _fail(message: str) -> typer.Exit:
    typer.secho(message, fg=typer.colors.RED, err=True)
    return typer.Exit(1)


async def _find(session: AsyncSession, email: str) -> User | None:
    return (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()


@app.command("create-admin")
def create_admin(
    email: Annotated[str, typer.Option(help="Admin email address")],
    password: Annotated[str, typer.Option(prompt=True, hide_input=True, confirmation_prompt=True)],
) -> None:
    """Create an active, verified admin account."""
    problem = password_problem(password, email)
    if problem:
        raise _fail(problem)

    async def run() -> None:
        async with _sessions()() as session:
            if await _find(session, email):
                raise _fail(f"{email} already exists; use `arogyax set-role` to change its role")
            user = User(
                email=email,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
                status=UserStatus.ACTIVE,
                email_verified_at=utcnow(),
            )
            session.add(user)
            await session.flush()
            await audit_service.record_audit(session, None, "user.create_admin", "user", user.id)
            await session.commit()

    asyncio.run(run())
    typer.echo(f"Admin {email} created.")


@app.command("set-role")
def set_role(
    email: Annotated[str, typer.Option(help="Existing account email")],
    role: Annotated[UserRole, typer.Option(help="New role")],
) -> None:
    """Change an existing account's role."""

    async def run() -> None:
        async with _sessions()() as session:
            user = await _find(session, email)
            if user is None:
                raise _fail(f"No account with email {email}")
            user.role = role
            await audit_service.record_audit(
                session, None, "user.update", "user", user.id, meta={"fields": ["role"]}
            )
            await session.commit()

    asyncio.run(run())
    typer.echo(f"{email} is now {role.value}.")


@app.command("seed-consents")
def seed_consents(
    directory: Annotated[Path, typer.Option("--dir", help="Folder of <kind>.<locale>.md files")] = (
        CONSENTS_DIR
    ),
) -> None:
    """Load consent texts from content/consents as drafts (a reviewer approves them later)."""

    async def run() -> dict[str, int]:
        async with _sessions()() as session:
            return await seed_consent_texts(session, directory)

    try:
        counts = asyncio.run(run())
    except SeedError as exc:
        raise _fail(str(exc)) from exc
    typer.echo(f"Consent texts: {counts['created']} created, {counts['updated']} updated.")
