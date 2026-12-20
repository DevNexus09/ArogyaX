from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.consents.models import (
    Consent,
    ConsentKind,
    ConsentText,
    ConsentTextStatus,
)
from app.modules.consents.service import has_consent
from app.modules.users.models import Locale
from tests.conftest import MakeUser, auth_header

URL = "/api/v1/me/consents"


async def _text(
    db: AsyncSession,
    kind: ConsentKind = ConsentKind.ONLINE_AI,
    version: int = 1,
    locale: Locale = Locale.BN,
    status: ConsentTextStatus = ConsentTextStatus.APPROVED,
) -> ConsentText:
    row = ConsentText(
        kind=kind, version=version, locale=locale, body=f"{kind} v{version} {locale}", status=status
    )
    db.add(row)
    await db.flush()
    return row


async def test_consents_require_token(db_client: AsyncClient) -> None:
    assert (await db_client.get(URL)).status_code == 401
    res = await db_client.post(URL, json={"kind": "online_ai", "granted": True, "text_version": 1})
    assert res.status_code == 401


async def test_initial_state_lists_every_kind_not_granted(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    await _text(db_session, ConsentKind.ONLINE_AI, status=ConsentTextStatus.DRAFT)
    await _text(db_session, ConsentKind.VOICE_SERVER)
    res = await db_client.get(URL, headers=auth_header(await make_user()))
    assert res.status_code == 200
    items = {i["kind"]: i for i in res.json()}
    assert set(items) == {k.value for k in ConsentKind}
    assert all(not i["granted"] and i["at"] is None for i in items.values())
    # Only approved text is ever served: online_ai has only a draft.
    assert items["online_ai"]["text"] is None
    assert items["voice_server"]["text"] == {
        "version": 1,
        "locale": "bn",
        "body": "voice_server v1 bn",
    }


async def test_text_follows_user_locale_and_latest_approved_version(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    await _text(db_session, locale=Locale.EN, version=1)
    await _text(db_session, locale=Locale.EN, version=2)
    await _text(db_session, locale=Locale.EN, version=3, status=ConsentTextStatus.DRAFT)
    await _text(db_session, locale=Locale.BN, version=2)
    user = await make_user(locale=Locale.EN)
    items = {i["kind"]: i for i in (await db_client.get(URL, headers=auth_header(user))).json()}
    assert items["online_ai"]["text"]["version"] == 2
    assert items["online_ai"]["text"]["locale"] == "en"


async def test_grant_then_revoke_keeps_history_and_latest_wins(
    db_client: AsyncClient,
    db_session: AsyncSession,
    make_user: MakeUser,
    audits: list[dict[str, Any]],
) -> None:
    await _text(db_session)
    user = await make_user()
    headers = auth_header(user)

    res = await db_client.post(
        URL, json={"kind": "online_ai", "granted": True, "text_version": 1}, headers=headers
    )
    assert res.status_code == 201
    assert res.json()["granted"] is True and res.json()["text_version"] == 1
    assert await has_consent(db_session, user.id, ConsentKind.ONLINE_AI)

    res = await db_client.post(
        URL, json={"kind": "online_ai", "granted": False, "text_version": 1}, headers=headers
    )
    assert res.status_code == 201
    assert not await has_consent(db_session, user.id, ConsentKind.ONLINE_AI)

    rows = (await db_session.scalars(select(Consent).where(Consent.user_id == user.id))).all()
    assert [r.granted for r in sorted(rows, key=lambda r: r.at)] == [True, False]
    assert all(r.ip_hash and len(r.ip_hash) == 64 for r in rows)  # hashed, never the raw IP

    items = {i["kind"]: i for i in (await db_client.get(URL, headers=headers)).json()}
    assert items["online_ai"]["granted"] is False
    assert [a["action"] for a in audits] == ["consent.grant", "consent.revoke"]
    assert audits[0]["meta"] == {"kind": "online_ai", "text_version": 1}


async def test_grant_needs_an_approved_text_version(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    await _text(db_session, version=1, status=ConsentTextStatus.DRAFT)
    headers = auth_header(await make_user())
    for version in (1, 2):  # draft, missing
        res = await db_client.post(
            URL,
            json={"kind": "online_ai", "granted": True, "text_version": version},
            headers=headers,
        )
        assert res.status_code == 422, version
    # Revoking is always allowed, even with no approved text.
    res = await db_client.post(
        URL, json={"kind": "online_ai", "granted": False, "text_version": 1}, headers=headers
    )
    assert res.status_code == 201


async def test_bad_kind_is_422(db_client: AsyncClient, make_user: MakeUser) -> None:
    res = await db_client.post(
        URL,
        json={"kind": "marketing", "granted": True, "text_version": 1},
        headers=auth_header(await make_user()),
    )
    assert res.status_code == 422


async def test_has_consent_is_per_user_and_per_kind(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    await _text(db_session)
    alice, bob = await make_user(), await make_user()
    await db_client.post(
        URL,
        json={"kind": "online_ai", "granted": True, "text_version": 1},
        headers=auth_header(alice),
    )
    assert await has_consent(db_session, alice.id, ConsentKind.ONLINE_AI)
    assert not await has_consent(db_session, alice.id, ConsentKind.RECORD_SHARE)
    assert not await has_consent(db_session, bob.id, ConsentKind.ONLINE_AI)
