import asyncio
from types import SimpleNamespace

from sensor_fusion_server.hub import Hub
from sensor_fusion_server.routes.ingest_ws import ingest_ws
from sensor_fusion_server.state import StateStore


class FakeSocket:
    """A sensor socket that delivers the given messages, then disconnects."""

    def __init__(self, app, messages):
        self.app, self.client = app, "test"
        self._messages = iter(messages)

    async def accept(self):
        pass

    async def receive(self):
        return next(self._messages, {"type": "websocket.disconnect"})


def test_bad_message_does_not_end_the_connection():
    store = StateStore()
    app = SimpleNamespace(state=SimpleNamespace(store=store, hub=Hub(store)))
    ws = FakeSocket(app, [{"text": '{"n": %s}' % ("1" * 5000)},
                          {"text": '{"type": "status", "ts": 1.0}'}])
    asyncio.run(ingest_ws(ws))
    assert store.get("default") is not None
