"""Authentication — DEFERRED (stub).

Authentication is postponed for the current POC. These functions are the
single, documented seam where real auth will go: each ingest/stream endpoint
calls one of them before accepting a connection. Right now they allow every
connection.

When cybersecurity is implemented, the token/credential check goes HERE and
nowhere else — the endpoints already call these, so no route restructuring is
needed. See PROTOCOL.md §2 for the intended token scheme (query param or
Authorization: Bearer header, close code 4401 on failure).
"""

from __future__ import annotations

import logging

from fastapi import WebSocket

log = logging.getLogger(__name__)


async def authorize_ingest(ws: WebSocket) -> bool:
    """Authorise an incoming /ingest connection.

    STUB: allows all. Returns True if the connection may proceed. A real
    implementation would check a token and, on failure, close the socket
    (e.g. ``await ws.close(code=4401)``) and return False.
    """
    return True


async def authorize_viewer(ws: WebSocket) -> bool:
    """Authorise an incoming /stream (viewer) connection.

    STUB: allows all. Same contract as authorize_ingest.
    """
    return True