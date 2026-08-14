# Phase 5 — Front-End (core) — COMPLETE

Append to / file alongside REBUILD_PLAN.md. Completed after Phase 4.

## Decision: vanilla three-layer foundation, React deferred to layer 3

Framework question (reopened at start of Phase 5) resolved: build the
front-end as three clean, decoupled VANILLA JS layers now; adopt a framework
(React, the career/ecosystem choice) LATER, slotting it in at layer 3 only,
when the UI grows enough to need it. Rationale weighed two user criteria:
(1) best to LEARN / career value → React eventually; (2) SOTA for real-time
dashboards → compiled/fine-grained (Svelte/Solid) technically better, but the
decisive insight from research is that the STATE-OWNERSHIP + DATA-FLOW
architecture matters more than the framework, and that is framework-agnostic.
So: build the pipes by hand (max ownership + learning), defer the framework
until the requirement is concrete. Expect "many views" eventually → the
three-layer split makes the later framework adoption a layer-3-only change.

## What was built (src/c2_sea_skimming/web/)

Static serving first: app.py mounts web/ via StaticFiles(html=True), AFTER the
routers (catch-all "/" must be last or it swallows /ingest, /stream).

Three layers + page:
- **js/wire.js** — LAYER 1 leaf. decodeBinaryFrame(ArrayBuffer) -> {header,
  payload}. JS mirror of wire.py. DataView.getUint32(0, false) for the
  big-endian length; Uint8Array slices for header/payload; TextDecoder +
  JSON.parse for the header. Two guards (too short; header overruns).
- **js/connection.js** — LAYER 1. Owns the WebSocket to /stream (the ONLY
  file that touches the socket — transport boundary, front-end edition).
  binaryType="arraybuffer". Pub/sub via on()/emit(). handleMessage branches
  binary (frame/alert via decodeBinaryFrame) vs text (hello/detection/status
  via JSON.parse), emits a typed event per message type. Unknown types
  console.warn'd, not thrown (robust receiver).
- **js/state.js** — LAYER 2. ViewerState: sources keyed by source_id
  (getSource = get-or-create, mirrors StateStore). updateFrame/Detections/
  Status store latest per source. Stores whole messages (keep options open).
- **js/render.js** — LAYER 3, deliberately crude. Renderer(canvas, statusEl).
  setFrame(payload): JPEG bytes -> Blob(type image/jpeg) -> objectURL ->
  Image (browser's built-in decoder does the work); onload captures it +
  revokeObjectURL. draw(sourceState): clearRect, drawImage, drawBoxes,
  status text. drawBoxes scales bbox from frame_size coords to canvas coords
  (the orig_size/display-size scaling flagged since Phase 1).
- **index.html** — assembly. <script type=module> imports the 3 layers,
  creates them, WIRES connection events to state+renderer, runs a
  requestAnimationFrame draw loop for source "default". Builds ws URL from
  location (ws/wss + host). source_id defaulted browser-side with
  `?? "default"` (server defaults via Pydantic but broadcasts the RAW
  message, so the browser must default too, else keying breaks).

## Verified LIVE

Server + realtime replay of session1.c2rec (2510 real messages, ~8 min):
frames streamed and rendered normally in the browser — real IR footage with
detection boxes, end to end. Fast-mode replay confirms full ingest (1211
binary, 1299 text) and console shows "connection: open" + "source connected:
default ir-pipeline". The complete pipeline works: recording -> rebuilt
server -> browser -> hand-written 3-layer front-end -> pixels on screen.

## Learnings locked in

- JS binary: ArrayBuffer + DataView (read a value; getUint32(off, false) =
  big-endian) vs Uint8Array (slice a range). Mirrors struct.unpack vs
  byte-slicing.
- JS vs Python syntax: else if (not elif); const/let (no bare assignment);
  === ; destructuring const {a,b}=obj / const [a,b]=arr; imports at top;
  ?? for defaulting (like "A if not None else B").
- Browser image pipeline: MIME type "image/jpeg" routes bytes to the
  browser's built-in decoder (you don't write it); img.onload is a
  browser-watched slot (not a local var); img.src = url is a TRIGGER
  (assigning starts the load), so set onload before src.
- Static mount order: catch-all "/" goes last.
- Defaulting happens server-side (Pydantic) but the server broadcasts the RAW
  message, so the browser sees no source_id and must default too.

## Verdict

The system is ALIVE and visible: a working live viewer over a fully rebuilt,
owned server. Three clean layers, framework deferred behind them. Phase 5 core
complete. Remaining/optional: multi-source display, cosmetic polish, Phase 6
(Docker), or the deferred Phase 7 cluster (tracking/fusion/alerting).
