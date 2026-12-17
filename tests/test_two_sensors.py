"""Synthetic sensors through the real app: /ingest, /stream and /healthz."""

import json
import time
from itertools import islice
from pathlib import Path

import anyio
import pytest
from fastapi.testclient import TestClient

import fake_camera
import fake_ins
import fake_radar
from sensor_fusion_server.app import create_app
from sensor_fusion_server.config import Settings
from sensor_fusion_server.wire import decode_binary_frame

N = 5                      # ticks per sensor while all are connected
KEPT = {"hello", "pose"}   # stay on the server: nothing reaches the viewer


async def receive(stream, timeout=2.0):
    """The next message, or TimeoutError: a lost message fails the test instead of hanging it."""
    with anyio.fail_after(timeout):
        return await stream.receive()


@pytest.fixture
def rig():
    """The real app with one viewer connected: (client, store, send)."""
    app = create_app(Settings(poses_period_s=3600))   # no sensor_poses among the forwarded messages
    with TestClient(app) as client, client.websocket_connect("/stream") as viewer:

        def send(ws, message):
            """Send one message and wait for the viewer to get the same one:
            the server has then validated, stored and forwarded it."""
            if isinstance(message, bytes):
                ws.send_bytes(message)
            else:
                ws.send_text(message)
                if json.loads(message)["type"] in KEPT:
                    return
            got = viewer.portal.call(receive, viewer._send_rx)
            assert message == (got.get("bytes") or got.get("text"))

        yield client, app.state.store, send


def wait_for(condition, timeout=2.0):
    """For messages the viewer never gets: wait until the server has stored them."""
    end = time.monotonic() + timeout
    while not condition() and time.monotonic() < end:
        time.sleep(0.01)
    assert condition()


def test_two_cameras_are_ingested_side_by_side(rig):
    client, store, send = rig
    cam_a, cam_b = fake_camera.ticks("cam_a"), fake_camera.ticks("cam_b")

    with client.websocket_connect("/ingest") as b:
        with client.websocket_connect("/ingest") as a:
            for batch_a, batch_b in islice(zip(cam_a, cam_b), N):
                for message_a, message_b in zip(batch_a, batch_b):   # interleaved
                    send(a, message_a)
                    send(b, message_b)

            # both are known and neither has gone quiet
            sources = client.get("/healthz").json()["sources"]
            assert set(sources) == {"cam_a", "cam_b"}
            assert max(sources.values()) < 5

            # each holds its own data, and every detection was recorded
            for sid in ("cam_a", "cam_b"):
                src = store.get(sid)
                frame, _ = decode_binary_frame(src.latest_frame)
                assert src.info.kind == "camera"
                assert (frame["source_id"], frame["frame_id"]) == (sid, N - 1)
                assert src.latest_detection["source_id"] == sid
                assert src.latest_status["source_id"] == sid
                assert [d["frame_id"] for d in src.recent_detections] == list(range(N))

        # cam_a has disconnected; cam_b carries on
        for message in next(cam_b):
            send(b, message)
        assert len(store.get("cam_b").recent_detections) == N + 1
        assert len(store.get("cam_a").recent_detections) == N


def test_camera_radar_and_ins_are_ingested_side_by_side(rig):
    client, store, send = rig
    cam, radar, ins = fake_camera.ticks("cam_a"), fake_radar.ticks("radar_1"), fake_ins.ticks("ins_1")
    poses = lambda: len(s.poses) if (s := store.get("ins_1")) else 0

    with client.websocket_connect("/ingest") as c, client.websocket_connect("/ingest") as i:
        with client.websocket_connect("/ingest") as r:
            for batches in islice(zip(ins, cam, radar), N):
                for ws, batch in zip((i, c, r), batches):
                    for message in batch:
                        send(ws, message)   # 4. the viewer gets each one, and no hello or pose
            wait_for(lambda: poses() == N)

            # 1. all three are known and none has gone quiet
            sources = client.get("/healthz").json()["sources"]
            assert set(sources) == {"cam_a", "radar_1", "ins_1"}
            assert max(sources.values()) < 5

            # 2. each holds its own data and nothing of the others
            cam_s, radar_s, ins_s = (store.get(s) for s in ("cam_a", "radar_1", "ins_1"))
            assert (cam_s.info.kind, radar_s.info.kind, ins_s.info.kind) == ("camera", "radar", "ins")
            assert radar_s.info.pose_source == "ins_1"
            assert (cam_s.info.frame, cam_s.latest_detection["pan_deg"]) == ("sensor", 0.0)
            assert {d["type"] for d in cam_s.recent_detections} == {"detection"}
            assert {d["type"] for d in radar_s.recent_detections} == {"radar_plots"}
            assert {p.source_id for p in ins_s.poses} == {"ins_1"}
            assert not (cam_s.poses or radar_s.poses or ins_s.recent_detections)

            # 3. every measurement was recorded
            assert len(cam_s.recent_detections) == len(radar_s.recent_detections) == N
            assert len(radar_s.latest_detection["plots"]) == 3

        # 5. the radar has disconnected; the camera and the INS carry on
        for ws, batch in ((c, next(cam)), (i, next(ins))):
            for message in batch:
                send(ws, message)
        wait_for(lambda: poses() == N + 1)
        assert len(store.get("cam_a").recent_detections) == N + 1
        assert len(store.get("radar_1").recent_detections) == N


def test_viewers_get_the_pose_of_every_sensor():
    example = Path(__file__).parent.parent / "site.example.json"   # cam_a and cam_b
    app = create_app(Settings(poses_period_s=0.05, site_file=example))
    with TestClient(app) as client, client.websocket_connect("/stream") as viewer, \
            client.websocket_connect("/ingest") as ws:
        ws.send_text(next(fake_radar.ticks("radar_1"))[0])            # its hello: it rides with ins_1
        ws.send_text(json.dumps({"type": "status", "source_id": "cam_c", "ts": time.time()}))
        for batch in islice(fake_ins.ticks("ins_1"), 3):
            for message in batch:
                ws.send_text(message)

        for _ in range(100):   # until a message has the radar placed
            got = json.loads(viewer.portal.call(receive, viewer._send_rx)["text"])
            sensors = {s["source_id"]: s for s in got.get("sensors", [])}
            if "lat_deg" in sensors.get("radar_1", {}):
                break
        assert set(sensors) == {"radar_1", "cam_c", "ins_1", "cam_a", "cam_b"}
        assert sensors["cam_c"] == {"source_id": "cam_c"}             # heard from, not placed
        radar, ins, cam_a = (sensors[s] for s in ("radar_1", "ins_1", "cam_a"))
        assert (radar["origin"], radar["ts"]) == ("ins", ins["ts"])
        assert radar["alt_m"] == pytest.approx(12.4 + 4.5, abs=0.01)  # 4.5 m above its INS
        assert 0 <= radar["age_s"] < 2
        assert (cam_a["origin"], cam_a["age_s"], cam_a["ts"]) == ("site", 0.0, got["ts"])
