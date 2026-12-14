"""Two synthetic cameras through the real app: /ingest, /stream and /healthz."""

from itertools import islice

from fastapi.testclient import TestClient

from fake_camera import ticks
from sensor_fusion_server.app import create_app
from sensor_fusion_server.wire import decode_binary_frame

N = 5   # frames per camera while both are connected


def test_two_cameras_are_ingested_side_by_side():
    app = create_app()
    store = app.state.store
    cam_a, cam_b = ticks("cam_a"), ticks("cam_b")

    with (TestClient(app) as client,
          client.websocket_connect("/stream") as viewer,
          client.websocket_connect("/ingest") as b):

        def send(ws, message):
            """Send one message and wait for the viewer to get the same one:
            the server has then validated, stored and forwarded it.
            A hello stays on the server, so there is nothing to wait for."""
            if isinstance(message, bytes):
                ws.send_bytes(message)
            else:
                ws.send_text(message)
                if '"hello"' in message:
                    return
            got = viewer.receive()
            assert message == (got.get("bytes") or got.get("text"))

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
