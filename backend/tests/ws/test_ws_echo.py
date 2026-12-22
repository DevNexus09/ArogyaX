import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.main import create_app

URL = "/api/v1/ws/echo"


def test_echo_round_trip() -> None:
    with TestClient(create_app()).websocket_connect(URL) as ws:
        for text in ("ping", "বাংলা"):
            ws.send_text(text)
            assert ws.receive_text() == text


def test_not_mounted_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    client = TestClient(create_app())
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(URL):
        pass
