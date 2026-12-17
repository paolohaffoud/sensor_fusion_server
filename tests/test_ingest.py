import asyncio
import json
import logging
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
# the PROTOCOL.md §5.7 example
POSE = {"type": "pose", "ts": 1796967001.12, "source_id": "ins_1",
        "lat_deg": 12.345678, "lon_deg": -45.678901, "alt_m": 12.4,
        "heading_deg": 87.35, "pitch_deg": -1.20, "roll_deg": 4.85,
        "velocity_ned_mps": [0.4, 6.1, 0.1], "source": "gnss"}
# the PROTOCOL.md §5.3 example
DETECTION = {"type": "detection", "ts": 1781856285.5, "frame_id": 47,
             "frame_size": [1280, 1024], "pan_deg": 31.5, "tilt_deg": 4.0,
             "detections": [{"track_id": "track-112", "bbox": [640, 512, 24, 18],
                             "score": 0.91, "cls": "uav"}]}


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
    app = SimpleNamespace(state=SimpleNamespace(store=store, hub=Hub(store), site={}))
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


def test_poses_are_stored_and_not_forwarded():
    store, forwarded = StateStore(), []
    hub = SimpleNamespace(broadcast=forwarded.append)
    for i in range(3):
        handle_text(store, hub, json.dumps({**POSE, "ts": POSE["ts"] + i / 100}))
    poses = store.get("ins_1").poses
    assert len(poses) == 3 and poses[-1].roll_deg == 4.85
    assert forwarded == []


def test_pose_with_impossible_latitude_is_dropped():
    assert ingest({**POSE, "lat_deg": 123.0}).get("ins_1") is None


def test_message_with_nan_or_infinity_is_dropped():
    for bad in ("NaN", "Infinity", "-Infinity", "1e999"):   # the last: too large for a number
        store = StateStore()
        handle_text(store, Hub(store), '{"type": "status", "ts": 1.0, "load": %s}' % bad)
        assert store.get("default") is None                 # even in a field the server does not read
    assert ingest({**POSE, "alt_m": float("nan")}).get("ins_1") is None


def test_detection_with_bad_pan_or_sigma_is_dropped():
    for bad in ({"pan_deg": "left"}, {"sigma": {"pan_deg": -0.1}}):
        assert ingest({**DETECTION, **bad}).get("default") is None


def pose_times(*times):
    """Send one pose per time; return the times of the poses the server kept."""
    store = StateStore()
    for ts in times:
        handle_text(store, Hub(store), json.dumps({**POSE, "ts": ts}))
    return [p.ts for p in store.get("ins_1").poses]


def test_pose_times_must_increase():
    assert pose_times(1.0, 1.02, 1.02, 1.04) == [1.0, 1.02, 1.04]   # a repeat is dropped
    assert pose_times(5.0, 5.02, 1.0, 1.02) == [1.0, 1.02]          # clock set back: history restarts


def test_site_entry_of_a_sensor_on_an_ins_is_logged_as_not_used(caplog):
    store = StateStore()
    with caplog.at_level(logging.WARNING):
        handle_text(store, Hub(store), json.dumps(RADAR_HELLO), {"cam_a": None})
        assert "not used" not in caplog.text                 # no entry for the radar
        handle_text(store, Hub(store), json.dumps(RADAR_HELLO), {"radar_1": None})
    assert "'radar_1' names an INS: its site file entry is not used" in caplog.text


def test_ins_with_a_site_entry_is_logged_at_its_first_pose(caplog):
    store = StateStore()
    with caplog.at_level(logging.WARNING):
        for ts in (1.0, 1.02):
            handle_text(store, Hub(store), json.dumps({**POSE, "ts": ts}), {"ins_1": None})
    assert caplog.text.count("'ins_1' sends poses and has a site file entry") == 1
