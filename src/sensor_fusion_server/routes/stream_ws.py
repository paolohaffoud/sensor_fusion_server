from __future__ import annotations

import asyncio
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

    async def send(message) -> None:
        nonlocal n_binary, n_text
        if isinstance(message, (bytes, bytearray)):
            n_binary += 1
            await ws.send_bytes(bytes(message))
        else:
            n_text += 1
            await ws.send_text(message)

    async def send_loop() -> None:
        try:
            for message in viewer.snapshot:
                await send(message)
            viewer.snapshot.clear()   # free the frames
            while True:
                await send(await viewer.queue.get())
        except WebSocketDisconnect:
            pass
        except Exception as exc:  # pragma: no cover — defensive
            log.exception("stream: viewer %d error: %s", viewer.id, exc)

    sender = asyncio.create_task(send_loop())
    try:
        # viewers send nothing; receive() returns only to report the disconnect
        while (await ws.receive())["type"] != "websocket.disconnect":
            pass
    finally:
        sender.cancel()
        hub.remove_viewer(viewer)
        log.info("stream: viewer %d disconnected (%s) — %d binary, %d text",
                 viewer.id, ws.client, n_binary, n_text)


