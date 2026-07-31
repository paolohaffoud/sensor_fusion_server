# Phase 3 — Stateful Core — COMPLETE

Append to / file alongside REBUILD_PLAN.md. Completed after Phase 2.

## The decomposition (the point of this phase)

The original ~400-line Hub did four jobs at once. It has been split into four
focused modules, each tested:

- **state.py** — per-source state. `SensorState` (one source's latest
  frame/detection/status + a bounded `recent_detections` rolling buffer for
  future tracking) and `StateStore` (dict keyed by source_id;
  register / get_or_create / get / all_sources; auto-create-with-warning for
  data from an unregistered source). 5 tests.
- **alert_store.py** — dumb, generalized alert persistence. Artifacts are now
  a typed list (`AlertArtifact`: kind/path/media_type/metadata) instead of two
  fixed crop/DoG fields, so a record can hold any number/kind of artifacts
  (images, raw data cubes, none). No drawing here (overlay deferred to the
  viewer). Batched writes (flush on create/complete, not per frame). 5 tests.
- **pipeline.py** — the DEFERRED intelligence layer, as a documented stub.
  Three slots (tracker → fusion → alerting) with a clear data contract but no
  algorithms. Captures the holistic decision (see below).
- **hub.py** — the lean broker (~90 lines). Viewer management + drop-oldest
  fan-out (never blocks on a slow viewer) + new-viewer state snapshot. 5 tests.

## Major architectural decision made this phase

**Edge/track/alert cut point.** The edge tracker is being rebuilt, which frees
the cut point. Decision: move the cut EARLIER — the edge will send *candidates*
(per-frame detections), and tracking + fusion happen server-side (better for
cross-sensor fusion, which loses information if each sensor commits to tracks
before fusion sees the evidence). BUT the algorithms are deferred: build the
plumbing now (candidate buffer + documented slots), implement tracking/fusion/
alerting together in Phase 7 with a clear vision.

Consequence: the old "track" (edge-committed identity) and old "alert"
(edge-flagged track + DoG image) are treated as inherited baggage, not
requirements. Alerting's very definition is left open until the fused picture
exists. `alert_store.py` is built and parked, ready for whatever alerting
becomes.

Current POC server role: multi-sensor live view + candidate conduit +
prepared slots. No server-side tracking/fusion/alerting yet.

## Learnings locked in

- **Pydantic Field vs dataclass field:** Pydantic (BaseModel) validates data at
  trust boundaries (messages, config) — Field carries constraints/aliases.
  dataclass field is for internal state objects — mainly `default_factory` for
  mutable defaults (list/dict/deque) to avoid the shared-instance bug.
- **asyncio safety:** single-threaded cooperative concurrency means code
  between `await`s is effectively atomic — no locks needed for shared state
  like `_viewers`, PROVIDED no `await` sits inside a loop over that state.
  Would need locks if the server ever moved to real threads.
- **Async tests without a plugin:** wrap async logic in an inner coroutine and
  run via `asyncio.run(...)` inside a synchronous test function. Avoids adding
  pytest-asyncio for a small number of async tests.

## Verdict

Entire stateful core built and tested (20 tests across wire/state/alert_store/
hub). The hardest, most conceptual phase is done. Ready for Phase 4 (web
layer) — wiring these finished pieces to WebSocket/HTTP endpoints, which is
assembly rather than new design.
