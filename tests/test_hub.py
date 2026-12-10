"""Tests for hub.py (the broker).

The Hub has async methods (add_viewer, _send_snapshot), so each test wraps its
async logic in a small coroutine and runs it with asyncio.run(). This avoids
adding the pytest-asyncio plugin for the current handful of async tests; the
test functions themselves stay ordinary synchronous pytest functions.
"""

import asyncio
import json

from sensor_fusion_server.hub import Hub
from sensor_fusion_server.state import StateStore


def test_drop_oldest_keeps_newest():
    """A viewer whose queue overflows keeps the NEWEST queue_max messages and
    drops the oldest, and the drop is counted."""
    async def scenario():
        hub = Hub(StateStore(), queue_max=8)
        viewer = await hub.add_viewer()      # no sources -> empty snapshot

        for i in range(20):
            hub.broadcast(f"msg{i}")

        items = []
        while not viewer.queue.empty():
            items.append(viewer.queue.get_nowait())
        return items, hub.dropped_count

    items, dropped = asyncio.run(scenario())
    assert len(items) == 8                    # capped at queue_max
    assert items[0] == "msg12"                # oldest kept is msg12
    assert items[-1] == "msg19"               # newest is msg19
    assert dropped == 12                      # 20 sent, 8 kept, 12 dropped


def test_slow_viewer_does_not_affect_others():
    """Two viewers cap independently; a slow (undrained) viewer does not
    consume or block a second viewer's queue."""
    async def scenario():
        hub = Hub(StateStore(), queue_max=8)
        slow = await hub.add_viewer()
        fast = await hub.add_viewer()
        for i in range(20):
            hub.broadcast(f"x{i}")
        return slow.queue.qsize(), fast.queue.qsize()

    slow_size, fast_size = asyncio.run(scenario())
    assert slow_size == 8
    assert fast_size == 8


def test_new_viewer_gets_state_snapshot():
    """A viewer connecting mid-stream is primed with each source's latest
    status, frame, and detection — status/detection as JSON text, frame as
    raw bytes."""
    async def scenario():
        state = StateStore()
        src = state.register("cam_fwd")
        src.latest_status = {"type": "status", "online": True}
        src.latest_frame = b"FRAMEBYTES"
        src.latest_detection = {"type": "detection", "frame_id": 5}

        hub = Hub(state, queue_max=8)
        viewer = await hub.add_viewer()

        snap = []
        while not viewer.queue.empty():
            snap.append(viewer.queue.get_nowait())
        return snap

    snap = asyncio.run(scenario())
    assert len(snap) == 4                 # the three, then last_seen
    # the frame stays raw bytes; status and detection are JSON strings
    assert any(isinstance(m, (bytes, bytearray)) for m in snap)
    assert any(isinstance(m, str) and "status" in m for m in snap)
    assert any(isinstance(m, str) and "detection" in m for m in snap)


def test_snapshot_tells_how_long_a_source_was_silent():
    async def scenario():
        state = StateStore()
        state.register("cam").last_seen -= 10        # silent for 10 s
        viewer = await Hub(state).add_viewer()
        return json.loads(viewer.queue.get_nowait())

    msg = asyncio.run(scenario())
    assert (msg["type"], msg["source_id"]) == ("last_seen", "cam")
    assert 10 <= msg["age_s"] < 11


def test_snapshot_sends_the_freshest_source_first():
    async def scenario():
        state = StateStore()
        old, new = state.register("old"), state.register("new")
        old.latest_frame, new.latest_frame = b"OLD", b"NEW"
        old.last_seen -= 10                          # silent for 10 s
        viewer = await Hub(state).add_viewer()
        return viewer.queue.get_nowait()

    assert asyncio.run(scenario()) == b"NEW"


def test_empty_snapshot_when_no_sources():
    """A viewer connecting before any source exists gets an empty queue."""
    async def scenario():
        hub = Hub(StateStore(), queue_max=8)
        viewer = await hub.add_viewer()
        return viewer.queue.qsize()

    assert asyncio.run(scenario()) == 0


def test_remove_viewer_stops_delivery():
    """After removal, a viewer no longer receives broadcasts."""
    async def scenario():
        hub = Hub(StateStore(), queue_max=8)
        viewer = await hub.add_viewer()
        hub.remove_viewer(viewer)
        hub.broadcast("after-removal")
        return viewer.queue.qsize(), hub.viewer_count

    size, count = asyncio.run(scenario())
    assert size == 0        # removed viewer received nothing
    assert count == 0       # and is no longer counted