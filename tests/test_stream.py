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

    async def accept(self):
        pass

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
