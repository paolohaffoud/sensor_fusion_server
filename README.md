# sensor_fusion_server

UAV-detection command-and-control server.
Sensors push frames, detections and status over a WebSocket; the server keeps
per-sensor state and streams it to a live web viewer.

Status: ingest, per-sensor state, the sensor pose, the viewer and Docker
packaging work.
Authentication, world projection, tracking/fusion and alerting are stubs.

## Run

    pip install -e ".[dev]"
    python -m sensor_fusion_server     # viewer at http://localhost:8080
    pytest

Or `docker compose up --build`. Add `?source=<id>` to the viewer address to
pick a sensor.

No sensor at hand: `python tools/fake_camera.py cam_a` sends a synthetic
picture and detections. Start a second one with another id.
`tools/fake_radar.py radar_1` and `tools/fake_ins.py ins_1` do the same for a
radar and its INS.

Settings (environment): `C2_HOST`, `C2_PORT`, `C2_VIEWER_QUEUE_MAX`, `C2_ALERTS_DIR`,
`C2_SITE_FILE` (the poses of the sensors that do not move; see
`site.example.json` and `SENSOR_POSE.md` §4).

In Docker, put the site file at `docker-data/site.json` and set
`C2_SITE_FILE=/data/site.json`, in the shell or in `.env`. A fault in the
file makes the container restart until the file is put right;
`docker compose logs` shows the fault.

## Documents

- `PROTOCOL.md` — wire format and messages
- `ICD.md` — what a sensor must do to connect
- `SENSOR_POSE.md` — the sensor pose: where each sensor is, and how the server works it out
- `PLACING.md` — placing measurements in the world: design in progress, nothing built
- `REBUILD_PLAN.md` — design and phase plan; `PHASE*_COMPLETE.md` — notes per phase
- `BACKLOG.md` — open work

## Licence

No licence is granted; all rights reserved.
