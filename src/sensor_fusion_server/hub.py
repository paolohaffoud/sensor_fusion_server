"""The broker: fan messages out to connected browser viewers.

This is all that remains of the original monolithic Hub. State lives in
state.py, alert persistence in alert_store.py, and the (deferred) intelligence
in pipeline.py. The Hub's sole job is now pub/sub fan-out: hold the set of
connected viewers and push each broadcast message onto their queues, dropping
the oldest message for any viewer that cannot keep up (so one slow browser
never stalls the server or the other viewers).

Messages are broadcast as-is: bytes are sent to the browser as binary frames,
JSON-serialisable objects as text frames. The viewer's send loop (in
routes/stream_ws.py) drains the queue and does the actual socket send.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
from typing import Optional, Union

from .state import StateStore

log = logging.getLogger(__name__)

# A broadcastable message is either raw bytes (binary frame) or a JSON string.
Message = Union[bytes, str]


class Viewer:
    """One connected browser. Owns a bounded queue the Hub pushes into and the
    stream route drains."""

    _ids = itertools.count(1)

    def __init__(self, queue_max: int) -> None:
        self.id: int = next(Viewer._ids)
        # maxsize is enforced manually in Hub.broadcast (drop-oldest), NOT by
        # asyncio.Queue's blocking behaviour — we never want to block a
        # producer waiting on a slow viewer.
        self.queue: asyncio.Queue[Message] = asyncio.Queue()
        self.queue_max = queue_max
        self.snapshot: list[Message] = []   # sent first, never dropped


class Hub:
    def __init__(self, state: StateStore, queue_max: int = 8) -> None:
        self._state = state
        self._queue_max = queue_max
        self._viewers: set[Viewer] = set()
        self._dropped = 0  # total messages dropped across all viewers (metric)

    # ----- viewer lifecycle ------------------------------------------------

    async def add_viewer(self) -> Viewer:
        """Register a new viewer and give it a snapshot of the
        current per-source state, so a browser connecting mid-stream sees the
        current picture immediately instead of a blank screen."""
        viewer = Viewer(self._queue_max)
        self._viewers.add(viewer)
        await self._send_snapshot(viewer)
        log.info("viewer %d connected (%d total)", viewer.id, len(self._viewers))
        return viewer

    def remove_viewer(self, viewer: Viewer) -> None:
        self._viewers.discard(viewer)
        log.info("viewer %d disconnected (%d total)", viewer.id, len(self._viewers))

    # ----- broadcast -------------------------------------------------------

    def broadcast(self, message: Message) -> None:
        """Push a message onto every viewer's queue. For any viewer whose
        queue is full, drop its OLDEST queued message to make room, so a slow
        viewer loses stale frames rather than stalling ingest.

        Synchronous by design: putting onto an unbounded asyncio.Queue never
        awaits, so this can be called from anywhere without `await`.
        """
        for viewer in self._viewers:
            q = viewer.queue
            if q.qsize() >= viewer.queue_max:
                # Drop oldest to make room. get_nowait never blocks here because
                # the queue is non-empty (qsize >= queue_max >= 1).
                try:
                    q.get_nowait()
                    self._dropped += 1
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(message)

    def broadcast_json(self, obj) -> None:
        """Serialise a JSON-able object and broadcast it as a text message."""
        self.broadcast(json.dumps(obj))

    # ----- snapshot for new viewers ---------------------------------------

    async def _send_snapshot(self, viewer: Viewer) -> None:
        """Collect current state for a freshly connected viewer: for each known
        source, its latest status, frame, and detection (whatever exists),
        then how long it has been silent. Kept apart from the queue so live
        messages cannot push it out."""
        # freshest first: a viewer shows the first source it hears from
        for src in sorted(self._state.all_sources(), key=lambda s: s.silent_s):
            if src.latest_status is not None:
                viewer.snapshot.append(json.dumps(src.latest_status))
            if src.latest_frame is not None:
                viewer.snapshot.append(src.latest_frame)
            if src.latest_detection is not None:
                viewer.snapshot.append(json.dumps(src.latest_detection))
            viewer.snapshot.append(json.dumps(
                {"type": "last_seen", "source_id": src.source_id, "age_s": src.silent_s}))

    # ----- metrics ---------------------------------------------------------

    @property
    def viewer_count(self) -> int:
        return len(self._viewers)

    @property
    def dropped_count(self) -> int:
        return self._dropped