"""WebSocket echo: proves that WebSockets get through the dev proxy and the tunnel (Task 2.5).

Mounted outside production only (app/main.py).
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(prefix="/ws", tags=["dev"])


@router.websocket("/echo")
async def ws_echo(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.send_text(await websocket.receive_text())
    except WebSocketDisconnect:
        pass
