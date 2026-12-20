import uuid

import pytest
from fastapi import HTTPException

from app.core.authz import ensure_owner_or_roles, require_roles
from app.modules.users.models import User, UserRole

R = UserRole


def _user(role: UserRole) -> User:
    return User(id=uuid.uuid4(), email="x@example.com", password_hash="x", role=role)


def test_owner_is_allowed() -> None:
    user = _user(R.PATIENT)
    ensure_owner_or_roles(user.id, user)


def test_listed_role_is_allowed_on_someone_elses_resource() -> None:
    ensure_owner_or_roles(uuid.uuid4(), _user(R.DOCTOR), R.DOCTOR, R.ADMIN)


@pytest.mark.parametrize("owner", [uuid.uuid4(), None])
def test_other_user_without_role_is_403(owner: uuid.UUID | None) -> None:
    with pytest.raises(HTTPException) as exc:
        ensure_owner_or_roles(owner, _user(R.PATIENT), R.DOCTOR)
    assert exc.value.status_code == 403


def test_no_roles_means_owner_only() -> None:
    with pytest.raises(HTTPException):
        ensure_owner_or_roles(uuid.uuid4(), _user(R.ADMIN))


async def test_require_roles_returns_user_or_403() -> None:
    guard = require_roles(R.ADMIN, R.REVIEWER)
    reviewer = _user(R.REVIEWER)
    assert await guard(reviewer) is reviewer
    with pytest.raises(HTTPException) as exc:
        await guard(_user(R.DOCTOR))
    assert exc.value.status_code == 403
