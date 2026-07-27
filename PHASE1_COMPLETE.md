# Phase 1 — Contract Layer — COMPLETE

Append to / file alongside REBUILD_PLAN.md. Completed after Phase 0.

## What was accomplished

- **1.1 — Scaffold.** New sibling project `c2_sea_skimming` with src-layout,
  its own venv, editable install. 5 core deps: FastAPI, Uvicorn, Pydantic,
  Pillow, numpy. Package imports cleanly as installed. Git initialised.
- **1.2 — wire.py.** Binary framing (`encode_binary_frame` /
  `decode_binary_frame`), rebuilt from understanding, not copied. Explicit
  error handling: length-check `if`s for predictable failures, `try/except`
  only for parse failures (UTF-8 + JSON caught together). 4/4 wire tests
  green.
- **1.3 — schemas.py.** All message models with the two big design changes:
  `source_id` (defaulted to `"default"`) on every inbound message, and
  vocabulary normalization (`track_id` via `id` alias, `cls` via `class`
  alias, `populate_by_name=True`). Typed `payload_kind` replaces `encoding`.
  Config models (`CameraConfig`, `TargetConfig`, `ServerConfig`).
  **Validated against real traffic: 2510/2510 recorded messages pass.**
- **1.4 — PROTOCOL.md.** The versioned contract (v1). Sections: overview,
  transport, wire format (with worked byte example), common envelope, all 5
  message types, multi-source semantics, legacy/deprecated fields,
  versioning. Documents known weaknesses honestly (JPEG-concatenation in
  alerts; live-pose vs static-config mismatch) and reserves names for future
  work (`raw_u16`, `h264`, `radar_detections`).

## Key learnings / decisions locked in during Phase 1

1. **`Optional[X]` ≠ optional field.** `Optional[X]` means the value may be
   None; a field is only skippable if it has a default (`= None`). Both
   needed for "optional field."
2. **Default when you can name the right fallback; require otherwise.**
   `source_id`/`encoding`/`payload_kind` default honestly; `orig_size`/
   `sent_size`/`ts` are required because only the sender knows them and a
   wrong-but-plausible default hides failures.
3. **`Literal` for protocol keywords, open types for domain values.**
   `type: Literal["frame"]` (structure, must be stable); `cls: Optional[str]`
   (vocabulary, grows over time — pinning it would reject valid future data).
4. **Transport boundary discipline (for Phase 4).** Keep decode→validate→
   handoff as a transport-agnostic function separate from the WebSocket
   receive loop. This is the insurance policy that makes a future UDP switch
   a localized change, not a spreading refactor. Everything behind the
   handoff consumes parsed messages, never raw sockets.
5. **Framing layers.** TCP = boundary-less byte stream; WebSocket re-adds
   message boundaries (so app code receives whole messages); wire.py's length
   prefix divides one message into header+payload. Two boundary problems, two
   layers.

## Open architectural question raised (not yet decided)

- **ROS on the edge/onboard system?** ROS 2 overlaps heavily with the
  onboard multi-sensor + moving-platform + Jetson world (pub/sub, tf2 for
  transforms, rosbag, fusion packages). Decision deferred to the edge-code
  refactor. Leaning: server stays FastAPI + own protocol; ROS is a candidate
  for the *onboard* system, speaking this protocol over the downlink. Check
  current ROS2-on-Jetson-Thor state before deciding.

## Verdict

Both pure leaves of the dependency graph (wire, schemas) are built, owned,
and verified against reality (tests + 2510 real messages). The contract is
documented. Ready for Phase 2 (projection.py — the third pure leaf).
