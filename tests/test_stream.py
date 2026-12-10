import asyncio
from types import SimpleNamespace

from sensor_fusion_server.hub import Hub
from sensor_fusion_server.routes.stream_ws import stream_ws
from sensor_fusion_server.state import StateStore


class FakeSocket:
    """A viewer socket that only ever reports its own disconnect."""

    def __init__(self, hub):
        self.app = SimpleNamespace(state=SimpleNamespace(hub=hub))
        self.client = "test"
        self.closed = asyncio.Event()
        self.sent = []

    async def accept(self):
        pass

    async def send(self, message):
        self.sent.append(message)

    send_bytes = send_text = send

    async def receive(self):
        await self.closed.wait()
        return {"type": "websocket.disconnect"}


def test_closed_viewer_is_forgotten():
    async def scenario():
        hub = Hub(StateStore())
        ws = FakeSocket(hub)
        task = asyncio.create_task(stream_ws(ws))
        await asyncio.sleep(0)
        assert hub.viewer_count == 1
        ws.closed.set()
        await asyncio.wait_for(task, timeout=1)
        return hub.viewer_count

    assert asyncio.run(scenario()) == 0


def test_snapshot_survives_early_live_messages():
    async def scenario():
        state = StateStore()
        for name in ("a", "b"):
            src = state.register(name)
            src.latest_status = {"type": "status"}
            src.latest_frame = b"FRAME"
            src.latest_detection = {"type": "detection"}
        hub = Hub(state)                       # queue of 8 = the snapshot's size
        ws = FakeSocket(hub)
        task = asyncio.create_task(stream_ws(ws))
        await asyncio.sleep(0)
        assert ws.sent == []                   # viewer added, nothing sent yet
        for i in range(3):
            hub.broadcast(f"live{i}")
        await asyncio.sleep(0.01)              # let the sender drain
        ws.closed.set()
        await task
        return ws.sent

    sent = asyncio.run(scenario())
    assert len(sent) == 11                     # 8 snapshot, then 3 live
    assert sent[8:] == ["live0", "live1", "live2"]
