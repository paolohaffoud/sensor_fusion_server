from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from ..auth import authorize_viewer
from ..hub import Hub

log = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/stream")
async def stream_ws(ws: WebSocket) -> None:
    hub: Hub = ws.app.state.hub

    if not await authorize_viewer(ws):
        return

    await ws.accept()
    viewer = await hub.add_viewer()
    log.info("stream: viewer %d connected (%s)", viewer.id, ws.client)

    n_binary = n_text = 0
    try:
        while True:
            message = await viewer.queue.get()
            if isinstance(message, (bytes, bytearray)):
                n_binary += 1
                await ws.send_bytes(bytes(message))
            else:
                n_text += 1
                await ws.send_text(message)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # pragma: no cover — defensive
        log.exception("stream: viewer %d error: %s", viewer.id, exc)
    finally:
        hub.remove_viewer(viewer)
        log.info("stream: viewer %d disconnected (%s) — %d binary, %d text",
                 viewer.id, n_binary, n_text)


