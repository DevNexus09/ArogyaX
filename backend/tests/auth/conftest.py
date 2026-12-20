import pytest

from app.core import mailer
from tests.auth.helpers import Mail


@pytest.fixture
def outbox(monkeypatch: pytest.MonkeyPatch) -> list[Mail]:
    sent: list[Mail] = []

    async def fake_send(to: str, subject: str, text: str, html: str | None = None) -> None:
        sent.append(Mail(to, subject, text, html))

    monkeypatch.setattr(mailer, "send_email", fake_send)
    return sent
