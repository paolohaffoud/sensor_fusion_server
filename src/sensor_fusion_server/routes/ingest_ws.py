"""Edge -> server ingest endpoint (/ingest).

Receives sensor messages over a WebSocket and routes each through the system:
decode -> validate against schemas -> update per-source state -> broadcast to
viewers.

Design note (transport boundary): the message *handling* logic
(``handle_binary`` / ``handle_text``) is deliberately separate from the
WebSocket *receive loop*. The loop's only job is to pull messages off the
socket; the handlers are transport-agnostic — given raw bytes or text they do
the decode/validate/update/broadcast work without knowing a WebSocket
delivered them. If the transport ever changes (e.g. UDP for a constrained
link), the loop is replaced and the handlers are reused unchanged.
"""

from __future__ import annotations

import logging
import time
from typing import Container

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from ..auth import authorize_ingest
from ..hub import Hub
from ..state import StateStore
from ..wire import decode_binary_frame, loads
from ..schemas import (
    DetectionMessage,
    FrameHeader,
    HelloMessage,
    PoseMessage,
    RadarPlotsMessage,
    StatusMessage,
)

log = logging.getLogger(__name__)
router = APIRouter()

# measurement messages, stored the same way: latest plus history
MEASUREMENTS = {"detection": DetectionMessage, "radar_plots": RadarPlotsMessage}


def handle_text(state: StateStore, hub: Hub, raw: str, site: Container[str] = ()) -> None:
    """Handle a text (JSON) message: hello / detection / radar_plots / pose / status.

    Transport-agnostic: takes a raw JSON string, does everything, returns
    nothing. Malformed or unknown messages are logged and dropped (per
    PROTOCOL.md), never raised. ``site`` holds the source_ids of the site file.
    """
    try:
        msg = loads(raw)
    except ValueError as exc:
        log.warning("ingest: dropping non-JSON text message: %s", exc)
        return
    if not isinstance(msg, dict):
        log.warning("ingest: dropping non-object text message")
        return

    mtype = msg.get("type")

    if mtype == "hello":
        try:
            hello = HelloMessage.model_validate(msg)
        except ValidationError as exc:
            log.warning("ingest: invalid hello dropped: %s", exc)
            return
        state.register(hello.source_id, hello.sensor)   # for the server: not forwarded
        log.info("ingest: hello from source %r (processor=%r)",
                 hello.source_id, hello.processor)
        info = hello.sensor
        if info and info.kind == "radar" and not (info.frame and info.sigma):
            log.warning("ingest: radar %r declares no frame or sigma; "
                        "its plots cannot be fused", hello.source_id)
        if info and info.pose_source and hello.source_id in site:
            log.warning("ingest: %r names an INS: its site file entry is not used",
                        hello.source_id)

    elif mtype in MEASUREMENTS:
        try:
            meas = MEASUREMENTS[mtype].model_validate(msg)
        except ValidationError as exc:
            log.warning("ingest: invalid %s dropped: %s", mtype, exc)
            return
        src = state.get_or_create(meas.source_id)
        src.record_detection(msg)   # updates latest + rolling history buffer
        hub.broadcast(raw)

    elif mtype == "pose":
        try:
            pose = PoseMessage.model_validate(msg)
        except ValidationError as exc:
            log.warning("ingest: invalid pose dropped: %s", exc)
            return
        src = state.get_or_create(pose.source_id)
        if not src.poses and pose.source_id in site:   # its first pose
            log.warning("ingest: %r sends poses and has a site file entry: it is shown at "
                        "the entry, the sensors riding with it follow its poses",
                        pose.source_id)
        if src.poses and pose.ts <= src.poses[-1].ts:
            if pose.ts == src.poses[-1].ts:
                return   # a repeat
            log.warning("ingest: clock of %r went back %.3f s: its pose history restarts",
                        pose.source_id, src.poses[-1].ts - pose.ts)
            src.poses.clear()   # the older messages are on another time scale
        src.poses.append(pose)   # server's use only: not forwarded
        src.pose_seen = time.monotonic()

    elif mtype == "status":
        try:
            st = StatusMessage.model_validate(msg)
        except ValidationError as exc:
            log.warning("ingest: invalid status dropped: %s", exc)
            return
        src = state.get_or_create(st.source_id)
        src.latest_status = msg
        hub.broadcast(raw)

    else:
        log.debug("ingest: ignoring text message of type %r", mtype)


def handle_binary(state: StateStore, hub: Hub, raw: bytes) -> None:
    """Handle a binary message: frame (JSON header + payload) or alert.

    Transport-agnostic. Malformed messages are logged and dropped.
    """
    try:
        header, _payload = decode_binary_frame(raw)
    except ValueError as exc:
        log.warning("ingest: dropping malformed binary frame: %s", exc)
        return

    mtype = header.get("type")

    if mtype == "frame":
        try:
            meta = FrameHeader.model_validate(header)
        except ValidationError as exc:
            log.warning("ingest: invalid frame header dropped: %s", exc)
            return
        src = state.get_or_create(meta.source_id)
        # Store the whole wire message so viewers get the exact bytes to render.
        src.latest_frame = raw
        src.latest_frame_meta = header
        hub.broadcast(raw)

    elif mtype == "alert":
        # Alerting is deferred (pipeline slot 3). Log and drop for now; proper
        # handling arrives in Phase 7 with tracking + fusion.
        log.info("ingest: alert message received (alerting deferred) — ignored")

    else:
        log.debug("ingest: ignoring binary message of type %r", mtype)


@router.websocket("/ingest")
async def ingest_ws(ws: WebSocket) -> None:
    """WebSocket receive loop. Pulls messages off the socket and dispatches
    each to the transport-agnostic handlers above."""
    state: StateStore = ws.app.state.store
    hub: Hub = ws.app.state.hub
    site = ws.app.state.site

    if not await authorize_ingest(ws):
        return  # authorize_ingest closed the socket if it rejected

    await ws.accept()
    log.info("ingest: connection open (%s)", ws.client)

    n_text = n_binary = 0
    try:
        while True:
            message = await ws.receive()

            if message.get("type") == "websocket.disconnect":
                break

            try:
                if message.get("bytes") is not None:
                    n_binary += 1
                    handle_binary(state, hub, message["bytes"])
                elif message.get("text") is not None:
                    n_text += 1
                    handle_text(state, hub, message["text"], site)
            except Exception as exc:
                log.exception("ingest: message dropped: %s", exc)

    except WebSocketDisconnect:
        pass
    except Exception as exc:  # pragma: no cover — defensive
        log.exception("ingest: unexpected error: %s", exc)
    finally:
        log.info("ingest: connection closed (%s) — %d binary, %d text",
                 ws.client, n_binary, n_text)