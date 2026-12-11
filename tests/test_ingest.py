import asyncio
import json
from types import SimpleNamespace

from sensor_fusion_server.hub import Hub
from sensor_fusion_server.routes.ingest_ws import handle_text, ingest_ws
from sensor_fusion_server.state import StateStore

# the PROTOCOL.md §5.6 example
SIGMA = {"range_m": 5.0, "azimuth_deg": 0.5, "elevation_deg": 1.5, "radial_speed_mps": 0.3}
RADAR_HELLO = {"type": "hello", "ts": 1796967000.0, "source_id": "radar_1",
               "sensor": {"kind": "radar", "frame": "sensor", "pose_source": "ins_1",
                          "mount": {"offset_m": [2.0, 0.0, -4.5]}, "sigma": SIGMA}}
PLOT = {"ts": 1796967001.12, "range_m": 3250.0, "azimuth_deg": 41.2, "elevation_deg": 1.8,
        "radial_speed_mps": -62.0, "snr_db": 17.5, "sigma": {"azimuth_deg": 0.9}}


def ingest(message):
    """Pass one text message to the server; return its state store."""
    store = StateStore()
    handle_text(store, Hub(store), json.dumps(message))
    return store


def radar_plots(*plots):
    return {"type": "radar_plots", "ts": 1796967001.25, "source_id": "radar_1", "plots": plots}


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


def test_radar_plots_are_stored_under_their_radar():
    src = ingest(radar_plots(PLOT)).get("radar_1")
    assert src.latest_detection["plots"] == [PLOT]
    assert len(src.recent_detections) == 1


def test_plot_with_negative_range_is_dropped():
    store = ingest(radar_plots({**PLOT, "range_m": -1.0}))
    assert store.get("radar_1") is None


def test_radar_hello_keeps_frame_mount_and_sigma():
    info = ingest(RADAR_HELLO).get("radar_1").info
    assert (info.frame, info.pose_source, info.sigma) == ("sensor", "ins_1", SIGMA)
    assert info.mount.offset_m == (2.0, 0.0, -4.5)
