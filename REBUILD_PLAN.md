# C2 Sea-Skimming Server — Rebuild Blueprint (Consolidated)

The single source of truth for rebuilding `python_c2_server` as
`c2_sea_skimming` — atom by atom, from understanding, beside the existing
system. Includes the plan, all locked decisions, and the Phase 0 completion
record. Last updated: July 2026, at completion of Phase 0.

---

## 1. What we are building and why

A UAV-detection command-center server. An edge processing unit (Windows
laptop now, NVIDIA Jetson later) runs IR detection on a camera feed and
streams results — video frames, detections, status, alerts — to this server
over a WebSocket. The server holds latest state, projects detections from
pixels into world coordinates, records alerts to disk, and fans everything
out to browser viewers (live view, map, alert log).

Today it handles **one** source. The rebuild keeps single-source working at
every step while introducing seams for **multiple sources** (second camera,
radar) and an eventual **fusion** stage combining them into one summarized
picture. Eventual deployment target: a USV with a hard ~30 Mbps total link
budget; near-term target: consolidate the fixed-ground proof of concept.

Three goals, in priority order:

1. **Ownership** — you understand every line because you build it on pieces
   you already built.
2. **Simplification** — remove accidental complexity (keep essential
   complexity); the codebase gets smaller and clearer.
3. **Future-readiness** — multi-source and fusion become natural extensions,
   not rewrites; porting to Linux/Docker/Jetson is mechanical.

---

## 2. Method

**Build alongside, not in place.** The old `python_c2_server` keeps running
as the reference oracle. The new package `c2_sea_skimming` grows next to it.
You never lose a working system; you switch when the new one is complete.

**Strict dependency order — leaves first, build upward.** Build a piece only
once everything it depends on already exists and is understood. You never
meet a reference to something you haven't already built and verified.

**Verify every atom.**
- Leaves (`wire`, `projection`): the existing 19 unit tests are the
  executable spec; rebuilt versions must pass them.
- Middle (state, tracks, hub, routes): replay recorded traffic through old
  and new, compare output (see Phase 0 record, §10, for what is comparable).
- Front-end: compare rendered behavior against the old UI on the same replay.

**The prediction test.** Before seeing a step's code, you should be able to
predict roughly what it looks like. If you can't, slow down — that gap is
the point of the exercise.

**The simplification rule.** Never remove complexity you can't yet justify.
Understand *why something is there* before cutting it. (Example of essential
complexity: the drop-oldest viewer queues. Example of accidental: the
hand-painted pixel overlay.)

---

## 3. Target module structure

```
c2_sea_skimming/
├── pyproject.toml            # 5 honest core deps (see §7 decision 2)
├── README.md                 # what it is, how to run, protocol pointer
├── PROTOCOL.md               # THE contract: versioned, source_id-bearing
├── .env.example              # server settings template
├── src/c2_sea_skimming/
│   ├── __init__.py
│   ├── __main__.py           # entry point: load settings, run uvicorn
│   ├── config.py             # env-var settings (KEEP, light touch)
│   │
│   │  # ---- contract layer (pure leaves) ----
│   ├── wire.py               # binary framing (KEEP ~verbatim)
│   ├── schemas.py            # message models + source_id (CLEAN)
│   │
│   │  # ---- processing (pure) ----
│   ├── projection.py         # pixel→world geometry (KEEP ~verbatim)
│   ├── fusion.py             # NEW, later: associate + combine across sources
│   │
│   │  # ---- stateful core ----
│   ├── state.py              # NEW: SensorState per source_id
│   ├── tracks.py             # EXTRACTED: track/alert lifecycle logic
│   ├── alert_store.py        # was alerts.py: dumb disk storage (CLEAN)
│   ├── hub.py                # broker ONLY: viewers + fan-out (SHRINK)
│   │
│   │  # ---- web layer ----
│   ├── auth.py               # viewer/ingest auth (CLEAN)
│   ├── app.py                # FastAPI factory, no embedded HTML (CLEAN)
│   ├── routes/
│   │   ├── ingest_ws.py      # N connections, tag by source (CLEAN)
│   │   ├── stream_ws.py      # drain queue → socket (KEEP ~verbatim)
│   │   ├── config_api.py     # camera/target config REST (read at build)
│   │   └── alerts_api.py     # alert log REST (read at build)
│   └── static/               # FULL REBUILD, atom by atom
│       ├── index.html        # live view + map
│       ├── alerts.html       # alert log
│       ├── app.js            # wire decode, canvas, map, ws client
│       └── styles.css
└── tests/
    ├── test_wire.py          # PORT from existing (green baseline exists)
    ├── test_projection.py    # PORT from existing (green baseline exists)
    ├── test_schemas.py       # NEW: source_id contract
    ├── test_tracks.py        # NEW: lifecycle in isolation
    └── test_integration.py   # NEW, replay-based (old one hangs; see §10)
```

Compared to today: the Hub loses ~250 lines (alert machine → `tracks.py`);
`state.py` is new (per-source); `alerts.py` becomes dumb storage; embedded
HTML leaves Python entirely; `PROTOCOL.md` becomes a first-class artifact.

---

## 4. Data flow (target)

```
edge unit(s) ──/ingest──▶ ingest_ws ──▶ state.py (per source_id)
 (tagged source_id)        (validate,        │
                            tag, dispatch)    ├──▶ projection (per-source, pose=arg)
                                              ├──▶ tracks.py ──▶ alert_store (disk)
                                              └──▶ fusion.py (LATER)
                                                       │
                                              hub.py (broker: fan-out)
                                                       │
                                       stream_ws ──▶ browser viewer
```

The Hub's job collapses to: hold viewer queues, broadcast bytes/JSON, drop
oldest for slow viewers. Everything else is a component that *feeds* it.

---

## 5. The protocol (the keystone)

The contract between edge units and server governs the server refactor AND
all current/future edge code. It gets a versioned `PROTOCOL.md`, with the
Pydantic schemas as the single source of truth both sides build from.

**Change 1: `source_id`.**
- Add `source_id: str` to every inbound message, **defaulting to
  `"default"`** so the existing single processor keeps working unchanged.
- Formalize the `hello` handshake into a typed `SensorInfo` (id, kind,
  static geometry/pose for fixed installs) so a source *registers* on
  connect.
- Normalize vocabulary: `track_id` everywhere (today it's `id` in
  detections, `track_id` in alerts); `cls` everywhere (alias `class` on the
  wire — Python keyword).

**Change 2: typed payload descriptor (the scientific generalization).**
The schema stops assuming "the payload is a JPEG" and starts *describing*
payloads. The payload-bearing header declares `payload_kind`
(`jpeg_preview` | `h264_preview` | `raw_u16` | `radar_detections` | …) plus
dims, band count, dtype, byte order, and units-when-available for raw
science. JPEG-preview becomes one case among several, not the assumption.

**Three logical message families** (see §8 two-stream model):
- **Detection/track** — sensor-agnostic, in or projectable-to world coords.
  Cameras: edge-detect + project. Radar: native (§9). The fusion input; same
  shape regardless of source.
- **Preview** — per camera, display-only. PoC `jpeg_preview`; USV `h264`.
- **Scientific crop** — sparse, triggered, raw typed payload. The permanent
  scientific artifact; what alert records eventually store as arrays.

**Envelope + payload (enables shared edge code).** Common envelope
(`source_id`, `type`, `ts`, `seq/frame_id`) + per-type payload. Shared edge
code handles the envelope; sensor-specific code handles only its payload.

**The wire format does NOT change.** `wire.py` already carries an arbitrary
JSON header + arbitrary binary payload; a raw array travels through it as
easily as a JPEG. The generalization lives entirely in `schemas.py` /
`PROTOCOL.md` — the payoff of a clean framing layer.

---

## 6. Disposition of every file

| File | Disposition | Notes |
|------|-------------|-------|
| `wire.py` | **Keep ~verbatim** | Clean, pure, tested. Re-type it to own it. |
| `projection.py` | **Keep ~verbatim** | Excellent. Pose stays an argument (the USV seam: today pose comes from static config; on a moving platform it becomes live telemetry — swap the *source* of the argument, not the math). |
| `stream_ws.py` | **Keep ~verbatim** | Dumb viewer drain; payload-agnostic = future-proof. |
| `config.py` | **Keep, light** | Align default port (code says 8000, reality is 8080); explicit paths (Docker). |
| `hub.py` | **Shrink hard** | Broker only. Alert machine → `tracks.py`; state → `state.py`; delete its duplicate hand-rolled wire-decode (use `decode_binary_frame`). |
| `schemas.py` | **Clean** | Add `source_id`; formalize `hello`; normalize names; typed payload descriptor. |
| `ingest_ws.py` | **Clean** | Allow N connections (today: exactly one, enforced); tag by source. |
| `alerts.py` → `alert_store.py` | **Clean** | Replace pixel-painting with `ImageDraw`; unhardcode 1280×1024; batch metadata writes (today: full-file rewrite per frame); move overlay work off the ingest hot path (see §10 finding 3). |
| `app.py` | **Clean** | Extract all embedded HTML to `static/`; unify page handling. |
| `auth.py` | **Read, then clean** | Move token out of URL where feasible. |
| `config_api.py`, `alerts_api.py` | **Read at build** | Standard REST; not yet inspected. |
| `static/*` | **Full rebuild** | Atom by atom; vanilla JS (decision 5). |
| `tests/*` | **Port leaves + build new** | Old integration tests hang (§10); replaced by replay-based verification. |
| `fusion.py` | **Build new (last)** | Associate by world proximity; combine weighted by source reliability. |

---

## 7. Locked decisions

1. **Package name:** `c2_sea_skimming`.
2. **Pillow + numpy: BOTH core**, each confined to its job:
   - numpy = scientific-data representation (raw 16-bit crops, fusion
     inputs). NOT pixel-painting.
   - Pillow = display-side preview/overlay generation ONLY. The path overlay
     moves from hand-painted numpy loops to `ImageDraw.line`/`.ellipse`.
   - Core deps therefore: FastAPI, Uvicorn, Pydantic, Pillow, numpy.
3. **`source_id`: defaulted to `"default"`** — existing processor needs zero
   changes until you choose to give it a real id.
4. **Alert storage: JSON metadata + files, batched writes.** SQLite noted as
   a later option. Scientific crops in records eventually become raw arrays;
   JPEG for the PoC.
5. **Front-end: vanilla HTML/JS/canvas, no build step.** Every line visible;
   nothing hidden behind a framework. The UI (live view, map, list) is
   squarely in vanilla's comfort zone.
6. **Fusion: structured for now, built last** (Phase 7), against real
   multi-source behavior rather than imagined inputs.

---

## 8. The governing data-model principle

**Design the protocol for the heterogeneous, two-stream, 30 Mbps reality
from day one; implement the simple JPEG-on-LAN path first.** The contract is
expensive to change, so it's designed right immediately; bandwidth-optimized
streams come later when the USV makes them necessary.

**The link budget forces this.** USV ceiling ≈ 30 Mbps for ALL sensors. One
raw 16-bit 1280×1024 frame ≈ 21 Mbit. Two cameras raw (30 + 15 FPS) ≈
943 Mbps — ~30× over budget before radar. Per-frame JPEG at full rate is
also over budget. Conclusions: continuous full-rate raw is physically
impossible on the USV link; detection MUST run at the edge; live video
needs proper encoding (H.264/H.265), not per-frame images.

**Two streams, different jobs:**
- **Stream A — situational-awareness video** (lossy, encoded, cheap). Per
  camera. PoC: per-frame JPEG on LAN. USV: H.264/H.265 (browsers decode
  natively). For human eyes ONLY — never the scientific source of truth,
  never feeds fusion.
- **Stream B — scientific data** (lossless, sparse, triggered). Raw 16-bit
  crops around detections/alerts only — a 64×64 raw-16 crop ≈ 8 KB,
  negligible. The scientific artifact: what fusion and re-analysis consume;
  what alert records store.

These don't compete: fidelity lives in B, bandwidth-thrift in A, because
they carry different things for different consumers.

**Sensor data products:** camera (current): uncalibrated RAW 16-bit
1280×1024 (calibration not critical for detection); second camera similar;
radar: native product likely unavailable → structured detection packets (§9).

---

## 9. Radar detection schema (proposed standard)

Radar enters as sensor-agnostic detections already in world-relative
coordinates — the same frame camera detections get projected INTO. Fusion's
setup done for free, carrying exactly what cameras can't measure.

Message: `source_id`, `type: "radar_detections"`, `ts`, `scan_id`, plus a
`detections` list. Each detection:

| Field | Meaning | Fusion role |
|-------|---------|-------------|
| `track_id` | id if radar self-tracks, else null | normalized, matches camera path |
| `range_m` | measured distance | **corrects camera's *inferred* range** |
| `bearing_deg` | azimuth, North-CW | shares projection.py's angular frame |
| `elevation_deg` | optional (2D radars lack it), nullable | — |
| `velocity_radial_ms` | Doppler radial velocity | camera can't measure it; sea-skimmer discriminator |
| `rcs_dbsm` | radar cross-section, nullable | size/material proxy |
| `snr_db` / `confidence` | detection strength | weighting in fusion |
| `cls` | classification if provided, usually null | normalized, matches camera |

Works for detection-level and track-level radars alike. Fusion takes
range/velocity from radar, class/fine-position from camera,
confidence-weighted. Kilobytes per scan — trivially under the <5 Mbps radar
target.

---

## 10. Phase 0 — Safety net — ✅ COMPLETE

### Accomplished
- **0.1 Leaf tests green:** `test_wire.py` + `test_projection.py`, 19/19,
  <0.1s. The executable spec for the verbatim-keep modules.
- **0.2 Real traffic recorded:** `recordings/session1.c2rec`, 14 MB, 2478
  messages from the real `ir-pipeline` processor over the network: 1193
  frames, 1193 detections, 88 status, 3 alerts, 1 hello. All paths covered,
  including a full alert lifecycle.
- **0.3 Replay harness built + validated:** `_record.py` (tap in ingest,
  gated on `C2_RECORD_PATH`) + `_replay.py` (plays a recording into a
  running server, captures /stream output). Two calibrated modes:
  - **fast** (default): sub-second, deterministic (306 out, identical across
    runs). For frame/detection/projection logic.
  - **realtime** (`--realtime`): full duration, near-complete capture (1805
    frames, 1803 detections, 6 alert, 5 alert_crop). Required for alerts.

### Key findings (evidence-backed reasons the rebuild matters)
1. **Alert lifecycle is wall-clock driven.** Alerts fire when a track goes
   unseen past ~5s. Fast replay collapses time → 0 alerts captured. Realtime
   → alerts captured. Rule: **verify anything alert-related in realtime.**
2. **Drop-oldest backpressure is load-dependent.** Fast mode floods the
   bounded queue → 145/1193 frames survive; realtime → 1805. Frame-drop
   counts are NOT diffable; compare deterministic message types (config,
   status, detections, alerts) instead.
3. **Synchronous overlay generation stalls ingest for MINUTES.** The
   hand-painted pixel overlay blocked the event loop 36s (121 points) and
   ~3min (649 points), turning a 100s replay into 489s. Hard evidence for
   the `ImageDraw` + off-hot-path fix.
4. The old `test_integration.py` hangs (sync TestClient vs async WebSocket
   flow) — quarantined; its behavioral intent (the exact expected viewer
   message sequence) is preserved as the spec for the replay-based tests.

### Operating notes
- Local Phase-0 launches: server with
  `C2_INGEST_TOKEN=dev-token C2_REQUIRE_VIEWER_AUTH=false venv/bin/python -m c2_server`;
  replay with `--token dev-token`. Two terminals: server in one, replay in
  the other. `venv/bin/python` everywhere (no activation needed).
- Stop the processor/replay BEFORE the server. Stuck port 8080:
  `lsof -nP -iTCP:8080 -sTCP:LISTEN` → `kill <PID>`.
- Outstanding tidy (non-blocking): add `ping_interval=None` to both
  `websockets.connect(...)` calls in `_replay.py` (realtime currently
  survives ping timeouts by luck when a viewer keeps the connection warm);
  optional 2s `max_gap` sleep-cap.

---

## 11. Phased atomic sequence

Each phase ends with a working, verified system.

### Phase 0 — Safety net ✅ COMPLETE (see §10)

### Phase 1 — The contract layer (pure leaves) ← NEXT
- 1.1 Scaffold `c2_sea_skimming` package + `pyproject.toml` (5 core deps).
- 1.2 Rebuild `wire.py`; port `test_wire.py`; prove green.
- 1.3 Rebuild `schemas.py` with `source_id` + normalized names + typed
  payload descriptor; new `test_schemas.py`.
- 1.4 Write `PROTOCOL.md` from the schemas.

### Phase 2 — Processing (pure)
- 2.1 Rebuild `projection.py`; port `test_projection.py`; prove green.
  (Pose stays an argument — the USV seam, unbuilt but ready.)

### Phase 3 — Stateful core
- 3.1 `state.py`: `SensorState` per `source_id`.
- 3.2 `alert_store.py`: dumb disk storage, `ImageDraw` overlay, no hardcoded
  dims, batched writes.
- 3.3 `tracks.py`: lifecycle logic extracted from the Hub, in isolation;
  new `test_tracks.py` (the big structural win — test it hard).
- 3.4 `hub.py`: broker only — viewers, queues, fan-out, drop-oldest.

### Phase 4 — Web layer
- 4.1 `config.py`, `auth.py` (clean).
- 4.2 `routes/ingest_ws.py`: N connections, tag by source, wire state +
  tracks + projection together.
- 4.3 `routes/stream_ws.py` (near-verbatim).
- 4.4 `routes/config_api.py`, `alerts_api.py` (read originals first).
- 4.5 `app.py`: factory, routers, static mounted, no embedded HTML.
- 4.6 Replay `session1.c2rec` through the new server; compare deterministic
  output against `captures/old*.c2rec` (fast for logic, realtime for
  alerts).

### Phase 5 — Front-end (full rebuild, atom by atom)
- 5.1 `app.js`: WebSocket client + wire decode (JS mirror of `wire.py`).
- 5.2 Live frame rendering (canvas).
- 5.3 Detection overlay (boxes + projected positions).
- 5.4 Map view (FoV wedge, world-positioned detections).
- 5.5 Alert log page.
- 5.6 `styles.css`; verify against old UI on the same replay.

### Phase 6 — Portability
- 6.1 Explicit data-volume paths (no cwd-relative).
- 6.2 Dockerfile; run containerized on the Mac.
- 6.3 Confirm the Linux/Jetson port is now mechanical.

### Phase 7 — Multi-source + fusion
- 7.1 Second simulated source; confirm per-source isolation.
- 7.2 Radar ingest: implement §9 schema; simulated radar feeding
  world-coordinate detections.
- 7.3 `fusion.py`: associate by world proximity; combine (range/velocity
  from radar, class/fine-position from camera, confidence-weighted); emit a
  `fused` message type.
- 7.4 Front-end consumes `fused` through unchanged stream/wire plumbing.

### Phase 8 — Bandwidth-optimized streams (when the USV constraint is real)
- 8.1 Typed scientific-crop path: triggered raw-16 crops (Stream B), stored
  losslessly in alert records.
- 8.2 H.264/H.265 encoded preview (Stream A) replacing per-frame JPEG.
- 8.3 Verify total link budget ≤ 30 Mbps across two cameras + radar.

---

## 12. What "done" looks like

A smaller, clearer codebase you could have written yourself — because you
did. Single-source works identically to today. A second source connects
without touching the first. The fusion slot is real and filled. The whole
thing containerizes for Linux/Jetson with no surgery. The protocol is a
documented, versioned contract governing every edge unit you'll ever build.

The measure isn't that it runs. It's that nothing in it is a black box to
you.
