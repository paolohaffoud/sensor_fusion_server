# Phase 0 — Safety Net — COMPLETE

Status of the pre-rebuild safety net. Append to / file alongside REBUILD_PLAN.md.

## What was accomplished

- **0.1 — Leaf tests green.** `test_wire.py` + `test_projection.py`: 19/19 pass,
  <0.1s. These are the executable spec for the two modules kept ~verbatim.
- **0.2 — Real traffic recorded.** `recordings/session1.c2rec`, 14 MB, 2478
  messages from the real `ir-pipeline` processor over the network:
  1193 frames, 1193 detections, 88 status, 3 alerts, 1 hello. All message
  paths covered, including a full alert lifecycle.
- **0.3 — Replay harness built + validated.** `_replay.py` plays a recording
  into a running server and captures the server's /stream output for
  old-vs-new comparison. Two tools:
  - **fast mode** (default): sub-second, deterministic (306 out, identical
    across runs). Good for frame/detection/projection logic.
  - **realtime mode** (`--realtime`): full duration, near-complete capture
    (1805 frames, 1803 detections, plus alerts). Required for the alert path.

## Key findings (evidence-backed reasons the rebuild matters)

1. **The alert lifecycle is wall-clock driven.** Alerts fire only when a track
   goes unseen past a ~5s timeout. Fast replay collapses time, so it CANNOT
   exercise alerts (0 captured). Realtime replay CAN (6 alert + 5 alert_crop
   captured). Rule: **use realtime replay to verify anything alert-related.**

2. **Drop-oldest backpressure is real and load-dependent.** Fast mode floods the
   bounded viewer queue → 145/1193 frames survive. Realtime keeps up →
   1805 survive. The frame-drop count is therefore NOT a stable thing to diff;
   compare the deterministic message types (config, status, detections,
   alerts) instead.

3. **Synchronous path-overlay generation stalls ingest for MINUTES.** The
   hand-painted pixel overlay (`_generate_path_overlay`) blocked the event loop
   for 36s (121 points) and ~3min (649 points) during realtime replay, making
   a 100s recording take 489s. This is the flagged Rube-Goldberg artifact,
   now with hard evidence. Rebuild fix: use `ImageDraw`, and move overlay work
   off the ingest hot path.

## Operating notes learned

- Token/config drift bites repeatedly. For all local Phase-0 work: launch the
  server with `C2_INGEST_TOKEN=dev-token C2_REQUIRE_VIEWER_AUTH=false` and
  replay with `--token dev-token`. (Consolidated config is a rebuild goal.)
- Stop the processor/replay BEFORE the server. If port 8080 is stuck:
  `lsof -nP -iTCP:8080 -sTCP:LISTEN` then `kill <PID>`.
- Two terminals: server in one, replay in the other. `venv/bin/python`
  everywhere (no venv activation needed).

## Small outstanding tidy (non-blocking)

- Apply the two `ping_interval=None` edits to `_replay.py` so realtime replay
  is reliably crash-free (it currently survives by luck when a viewer keeps the
  connection warm). Optional `max_gap` sleep-cap also nice-to-have.

## Verdict

Safety net established. We can now feed identical input to old and new servers
and compare deterministic output. Ready for Phase 1 (rebuild the contract
layer: wire.py, schemas.py, PROTOCOL.md).
