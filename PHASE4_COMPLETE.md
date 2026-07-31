# Phase 4 — Web Layer — COMPLETE

Append to / file alongside REBUILD_PLAN.md. Completed after Phase 3.

## What was built

The pieces from Phases 1–3 are now wired into a RUNNING SERVER.

- **config.py** — `Settings` (Pydantic), env-var-driven with defaults
  (host, port, viewer_queue_max, alerts_dir). `from_env()` classmethod;
  env vars are strings so int/Path conversion is explicit.
- **auth.py** — DEFERRED stub. `authorize_ingest` / `authorize_viewer` return
  True (allow all). The single documented seam where real token checks go
  later; endpoints already call them, so no route restructuring needed.
- **routes/ingest_ws.py** — the sensor front door (/ingest). Transport
  boundary discipline: `handle_text` / `handle_binary` are transport-agnostic
  (decode → validate → update state → broadcast), separate from the WebSocket
  receive loop. Malformed messages logged + dropped (per PROTOCOL.md).
  Alerts logged + ignored (deferred). hello registers source; detection uses
  record_detection (latest + rolling buffer); frame stores wire bytes.
- **routes/stream_ws.py** — the viewer drain (/stream). Dumb: authorize →
  accept → add_viewer → drain queue (bytes→send_bytes, str→send_text) →
  remove_viewer in finally. Disconnect surfaces as a send exception, not a
  queue item (the mirror-image insight vs ingest's receive loop).
- **app.py** — `create_app(settings)` factory: makes StateStore + Hub, stashes
  on app.state, includes both routers, adds /healthz.
- **__main__.py** — entry point: logging.basicConfig, Settings.from_env,
  create_app, uvicorn.run. `python -m c2_sea_skimming` runs it.

config_api / alerts_api deliberately SKIPPED (config-editing + alert UI are
non-critical polish; add when needed).

## Verification against real data

Started the server (`python -m c2_sea_skimming` → Uvicorn on :8080) and
replayed the Phase 0 recording (session1.c2rec, 2510 real messages) into it
via the old project's replay harness. Results:

- Server received and handled the full stream: "connection closed — 1211
  binary, 1299 text" = all 2510 messages.
- hello registered as source 'default' (recording has no source_id →
  defaulting works as designed).
- 3 alerts hit the deferred-alert path, logged + ignored cleanly.
- Viewer output tally (per single run ~): TEXT:detection ~1140, BIN:frame
  ~1140, TEXT:status ~80, TEXT:hello 1. ALL message types flow end to end,
  binary/text distinction preserved.

The full pipeline works on real hardware traffic: ingest → decode → validate
→ state → hub → broadcast → stream → viewer. First run, no errors.

## Learnings locked in

- FastAPI machinery: APIRouter (endpoints per file, included into app),
  @router.websocket decorator, app.state (shared objects between factory and
  routes), ws.accept() (explicit handshake, after auth check), the receive
  event dict ({"type":"websocket.receive","bytes"/"text":...}) vs the
  application message.
- Logging must be configured (logging.basicConfig in __main__) or module
  loggers are silent — Uvicorn configures its own, yours don't by default.
- Receive loop vs send loop are mirror images: ingest inspects incoming
  WebSocket event dicts; stream forwards raw queue items (bytes/str) and
  learns of disconnect via a send exception.

## Verdict

The system RUNS and handles real traffic. Major milestone: first time the
rebuilt server is a working whole, verified against recorded hardware data.
~28 tests plus a live end-to-end real-data check. Ready for Phase 5
(front-end — functional, not cosmetic) or Phase 6 (Docker), per priority.
