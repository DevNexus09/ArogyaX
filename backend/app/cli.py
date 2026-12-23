"""Admin CLI: `arogyax create-admin`, `set-role`, `seed-consents` and `content …`."""

import asyncio
import subprocess
from collections.abc import Awaitable, Callable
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
from app.modules.content import pack, service
from app.modules.content.hashing import ContentError
from app.modules.users.models import User, UserRole, UserStatus

app = typer.Typer(no_args_is_help=True, help="ArogyaX admin tools.")
content_app = typer.Typer(no_args_is_help=True, help="Doctor-reviewed content and content packs.")
app.add_typer(content_app, name="content")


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
    name: Annotated[str | None, typer.Option(help="Full name (reviewers need one)")] = None,
    bmdc: Annotated[str | None, typer.Option(help="BMDC number (reviewers need one)")] = None,
) -> None:
    """Change an existing account's role, and a reviewer's name and BMDC number."""

    async def run() -> None:
        async with _sessions()() as session:
            user = await _find(session, email)
            if user is None:
                raise _fail(f"No account with email {email}")
            changes = {"role": role, "full_name": name, "bmdc_reg_no": bmdc}
            changes = {k: v for k, v in changes.items() if v}
            for field, value in changes.items():
                setattr(user, field, value)
            await audit_service.record_audit(
                session, None, "user.update", "user", user.id, meta={"fields": sorted(changes)}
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


def _content[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run one content command in its own session; a ContentError becomes a plain message."""

    async def run() -> T:
        async with _sessions()() as session:
            return await work(session)

    try:
        return asyncio.run(run())
    except ContentError as exc:
        raise _fail(str(exc)) from exc


def _git_commit(path: Path) -> str | None:
    """The commit the files come from ("-dirty" if edited since), or None outside a checkout."""
    cmd = ["git", "-C", str(path), "describe", "--always", "--abbrev=40", "--dirty", "--exclude=*"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)  # noqa: S603
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


ExistingDir = typer.Option(exists=True, file_okay=False)


@content_app.command("import")
def content_import(
    path: Annotated[Path, ExistingDir],
    retire_missing: Annotated[
        bool, typer.Option("--retire-missing", help="Retire items that are no longer in the files")
    ] = False,
) -> None:
    """Load new and changed content files into the review queue. Never deletes anything."""
    commit = _git_commit(path)
    result = _content(lambda s: service.import_content(s, path, commit, retire_missing))
    typer.echo(f"{result.new_items} new items, {result.new_versions} new versions.")
    for item in result.retired:
        typer.echo(f"retired: {item}")
    for item in result.missing:
        typer.echo(f"not in the files, still in use (--retire-missing retires it): {item}")


@content_app.command("export-approvals")
def content_export_approvals(out: Annotated[Path, typer.Option(file_okay=False)]) -> None:
    """Write every review decision to its own JSON file, to commit to git."""
    typer.echo(f"{_content(lambda s: service.export_approvals(s, out))} decisions in {out}.")


@content_app.command("load-approvals")
def content_load_approvals(path: Annotated[Path, ExistingDir]) -> None:
    """Load decisions from git into this database (import the content first)."""
    result = _content(lambda s: service.load_approvals(s, path))
    typer.echo(f"{result.loaded} decisions loaded, {result.unknown} for wording not imported here.")


@content_app.command("build-pack")
def content_build_pack(
    out: Annotated[Path, typer.Option(file_okay=False)],
    version: Annotated[str, typer.Option(help="X.Y.Z")],
) -> None:
    """Build content-pack-X.Y.Z.json from approved items only."""
    file, built = _content(lambda s: pack.write_pack(s, version, out))
    typer.echo(f"{file}: {built.item_count} items.")
    if built.left_out:
        typer.secho(f"{len(built.left_out)} left out, not approved:", fg=typer.colors.YELLOW)
        for item in built.left_out:
            typer.echo(f"  {item}")


@content_app.command("publish-pack")
def content_publish_pack(
    file: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
) -> None:
    """Upload a pack to Hugging Face and make it the one in /manifest."""
    row = _content(lambda s: pack.publish_pack(s, file))
    typer.echo(f"Published {row.version}: {row.url}")
