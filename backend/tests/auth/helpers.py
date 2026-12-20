import re
from dataclasses import dataclass
from typing import Any

from httpx import AsyncClient

PASSWORD = "correct-horse-battery-9"


@dataclass
class Mail:
    to: str
    subject: str
    text: str
    html: str | None


def token_from(mail: Mail) -> str:
    match = re.search(r"token=([\w\-.]+)", mail.text)
    assert match, mail.text
    return match.group(1)


async def register(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post(
        "/api/v1/auth/register", json={"email": email, "password": password, "locale": "en"}
    )


async def register_verified(client: AsyncClient, outbox: list[Mail], email: str) -> None:
    assert (await register(client, email)).status_code == 201
    res = await client.post("/api/v1/auth/verify-email", json={"token": token_from(outbox[-1])})
    assert res.status_code == 200


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> Any:
    return await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "device_label": "test phone"},
    )
