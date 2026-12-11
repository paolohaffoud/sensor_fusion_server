"""Synthetic camera: a moving blob, its detection, and a status every second.

    python tools/fake_camera.py cam_a
    python tools/fake_camera.py cam_b --url ws://host:8080/ingest
"""
import argparse
import io
import json
import time

from PIL import Image, ImageDraw
from websockets.sync.client import connect

from sensor_fusion_server.wire import encode_binary_frame

ORIG, SENT = (1280, 1024), (640, 512)   # bbox space, picture sent
BOX = (48, 36)                          # target size, in ORIG pixels
SCALE = SENT[0] / ORIG[0]


def ticks(source_id, fps=10):
    """Yield, per frame, the messages to send: frame and detection, plus
    hello on the first frame and a status once a second."""
    y = 100 + sum(source_id.encode()) % 8 * 100   # each camera gets its own row
    n = 0
    while True:
        head = {"ts": time.time(), "source_id": source_id}
        x = n * 16 % (ORIG[0] - BOX[0])

        img = Image.new("L", SENT, 40)
        draw = ImageDraw.Draw(img)
        draw.text((8, 8), f"{source_id} #{n}", fill=255)
        draw.ellipse([v * SCALE for v in (x, y, x + BOX[0], y + BOX[1])], fill=255)
        jpeg = io.BytesIO()
        img.save(jpeg, "JPEG")

        batch = [
            encode_binary_frame({**head, "type": "frame", "frame_id": n,
                                 "orig_size": ORIG, "sent_size": SENT}, jpeg.getvalue()),
            json.dumps({**head, "type": "detection", "frame_id": n, "frame_size": ORIG,
                        "detections": [{"track_id": "t1", "bbox": [x, y, *BOX],
                                        "score": 0.9, "cls": "uav"}]}),
        ]
        if n == 0:
            batch.insert(0, json.dumps({
                **head, "type": "hello", "processor": "fake_camera",
                "sensor": {"kind": "camera", "frame_width_px": ORIG[0],
                           "frame_height_px": ORIG[1], "hfov_deg": 44.0, "vfov_deg": 35.2}}))
        if n % fps == 0:
            batch.append(json.dumps({
                **head, "type": "status", "camera": {"online": True},
                "processor": {"name": "fake_camera", "fps_in": fps, "fps_out": fps, "dropped": 0}}))
        yield batch
        n += 1


def main():
    parser = argparse.ArgumentParser(description="Synthetic camera for the sensor fusion server.")
    parser.add_argument("source_id")
    parser.add_argument("--url", default="ws://localhost:8080/ingest")
    parser.add_argument("--fps", type=int, default=10)
    args = parser.parse_args()

    with connect(args.url) as ws:
        for batch in ticks(args.source_id, args.fps):
            for message in batch:
                ws.send(message)
            time.sleep(1 / args.fps)


if __name__ == "__main__":
    main()
