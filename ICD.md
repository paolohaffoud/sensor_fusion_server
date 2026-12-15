# Sensor Integration ICD — Sensor Fusion Server

**Interface Control Document — sensor edge unit ↔ C2 server**
Status: v0 (draft). Audience: integrator building the edge processing of a
camera, a radar or an INS.
Companion: this document references `PROTOCOL.md` (the wire/message spec) for
all byte-level detail and does not duplicate it.

> Writing convention for this draft: facts and obligations are stated
> completely; *explanations* may be terse or deferred (marked
> `[elaborate later]`). Extending this to a self-contained third-party guide
> means adding explanation around facts that are already here — never
> restructuring.

---

## 1. Conceptual model — a sensor's role in the system

*What a sensor IS to this system, and why the interface looks the way it does.*

- The server is **sensor-agnostic**: it ingests a common message contract, not
  raw sensor output. Any sensor that speaks the contract participates.
- A sensor does **edge processing** and transmits **measurements**, NOT raw
  sensor data: the link is too narrow for raw data, so detection runs at the
  edge. Three kinds are specified:
  - a **camera** sends per-frame detections, a preview image and status;
  - a **radar** sends plots, not its own tracks;
  - an **INS** sends the pose of the platform it is fixed to.
- Each sensor is an independent **source**, identified by a `source_id`. The
  server keys all state by source.
- Fusion needs every measurement **placed in the world, with a known
  uncertainty**. Every sensor therefore declares its 1σ uncertainty; a camera
  or a radar also declares the frame of its angles and the INS it rides with,
  if any. The server holds the pose of a sensor that does not move
  (`PROTOCOL.md` §5.1).
- The server currently **validates, stores and forwards**. It does NOT yet
  place measurements in the world, track, fuse or alert. A sensor MUST NOT
  assume it does.

## 2. Edge-side responsibilities — what the sensor MUST produce

*The division of labour: what the sensor is obligated to do before it can emit
a valid message.*

Every edge unit MUST:
- Timestamp at **capture time**, not transmit time: fusion aligns sensors in
  time by `ts`.
- Declare itself in `hello` on connect, then send its measurements:

| | Camera | Radar | INS |
|---|---|---|---|
| Declares in `hello` | `kind`, picture size, field of view, `frame`, `sigma` | `kind`, `frame`, `sigma` | `kind`, `sigma` |
| Also, riding with an INS | `pose_source`, `mount` | `pose_source`, `mount` | — |
| Sends | `frame` and `detection` | `radar_plots` | `pose` |
| `PROTOCOL.md` | §5.1 to §5.3 | §5.1, §5.6 | §5.1, §5.7 |

`status` (`PROTOCOL.md` §5.4) is OPTIONAL for all three: the server knows a
sensor is alive from its messages arriving.

A camera's edge unit is also responsible for:
- Detection on the picture stream → per-frame **candidates**.
- Bounding boxes in the **original captured frame's pixel coordinate space**
  (`orig_size`), origin top-left: the picture may be sent smaller, the boxes
  must not depend on that.
- A preview image per frame (encoded, e.g. JPEG), sized `sent_size`, for human
  display only — NOT a scientific data product.
- Where the camera pointed (`pan_deg`, `tilt_deg`), with each `detection`.
- Assigning a `track_id` to detections IS OPTIONAL — a per-frame candidate id
  hint at most; the server does not depend on it.

## 3. Connection lifecycle — how a sensor joins and behaves

*The temporal contract: the sequence, not just the formats.*

1. Connect: WebSocket to `/ingest` (see `PROTOCOL.md` §2 for endpoint/auth).
2. First message: `hello` — declares `source_id`, processor name, and
   `sensor` info (§2). MUST be sent before any data: measurements that arrive
   before it cannot be placed in the world.
3. Steady state: send the messages of its kind (§4) as data is produced.
4. Malformed messages are logged and dropped by the server; the connection is
   NOT closed. A dropped message = lost data.
5. Reconnection: on disconnect, reconnect and re-send `hello`: the server may
   have restarted and lost the first one.
6. Text vs binary framing: messages with an image/binary payload go as binary
   frames (§3 of PROTOCOL.md); pure-metadata messages go as text. See §4.

## 4. Message reference (by reference to PROTOCOL.md)

*Which messages the sensor sends, and when. Byte/field detail lives in
PROTOCOL.md — do not duplicate it here.*

Messages conform to **PROTOCOL.md v1**. Sensor-relevant messages:

| Message       | Sent by | Frame type | When                            | PROTOCOL.md |
|---------------|---------|------------|---------------------------------|-------------|
| `hello`       | all     | text       | first, on every connect         | §5.1        |
| `frame`       | camera  | binary     | per captured frame (preview)    | §5.2        |
| `detection`   | camera  | text       | per frame with candidates       | §5.3        |
| `radar_plots` | radar   | text       | as plots are produced           | §5.6        |
| `pose`        | INS     | text       | 50 to 100 times a second        | §5.7        |
| `status`      | any     | text       | periodically (health), optional | §5.4        |
| `alert`       | —       | binary     | legacy; the server ignores it   | §5.5        |

- Every message carries the common envelope (`type`, `source_id`, `ts`) —
  PROTOCOL.md §4.
- `source_id` may be omitted → server treats as `"default"` (single-sensor).
- Legacy field names (`id`→`track_id`, `class`→`cls`) are accepted —
  PROTOCOL.md §7.

## 5. Obligations and constraints — the "MUST" and "MUST NOT"

*The non-obvious requirements. Violating these produces a sensor that appears
to work but corrupts downstream processing (silent failures).*

- **Placing:** a camera or a radar MUST declare `frame` and `sigma`, and
  where its pose comes from: `pose_source` and `mount` (`PROTOCOL.md` §5.1)
  when it rides with an INS, the hand-over below when it does not move.
  Without them its measurements are stored and forwarded, and never placed
  in the world.
- **Angles:** MUST be measured as the declared `frame` says, with the senses
  of `PROTOCOL.md` (§5.3, §5.6). Declaring `north` while sending angles
  relative to the platform is the typical silent failure.
- **Uncertainty:** every `sigma` MUST be an honest 1σ. There are no quality
  flags: a degraded value is sent with a larger `sigma`, a doubtful one is
  not sent. An understated `sigma` makes fusion trust the sensor too much.
- **A sensor that does not move** does not send its pose. The integrator
  gives the server's operator its surveyed position and orientation, and how
  well each is known, to be recorded under its `source_id`. The format is
  not defined yet.
- **Timestamps:** `ts` MUST be capture time, Unix seconds (float), from a
  clock synchronised externally (NTP, PTP or GPS): fusion aligns sensors by
  `ts`, so an error in time becomes an error in position.
- **`source_id`:** stable and unique per physical sensor for the sensor's
  lifetime; do NOT reuse one id for two sensors. It is also how a sensor
  names its INS (`pose_source`) and how the server finds a surveyed pose: a
  changed or mistyped id leaves the sensor unplaced.
- **Coordinate space:** detection bboxes MUST be in `orig_size` pixel space;
  `frame`/`detection` MUST report `orig_size` / `frame_size` truthfully: a
  wrong size silently mis-scales every box.
- **`track_id` scope:** only unique WITHIN a source; the server keys tracks by
  `(source_id, track_id)`. Sensors MUST NOT coordinate track_ids across
  sensors: matching targets across sensors is the server's job.
- **Payload honesty:** `payload_kind` MUST describe the payload truthfully
  (`jpeg_preview` now; `raw_u16` reserved).
- **Bandwidth:** the link is narrow. Send encoded previews, not raw sensor
  data.

## 6. What the sensor can expect FROM the server

*The reverse direction of the contract — managing assumptions.*

- The server accepts the ingest connection (auth per PROTOCOL.md §2; currently
  a deferred stub — allows all).
- The server validates, stores latest-per-source state, buffers recent
  candidates, and broadcasts messages to viewers.
- The server currently sends **nothing back** to sensors over `/ingest`.
- The server does NOT (yet) return tracks, fused tracks, or alerts to sensors.
  [reserved: future — no return channel is defined.]

## 7. Conformance — worked example + checklist

*What turns this spec into something an integrator can verify.*

### Minimal valid sensor session
[elaborate later: a concrete step-by-step — connect → hello → N×(frame +
detection) → periodic status → disconnect — with example message payloads
drawn from PROTOCOL.md.]

### Integration checklist
- [ ] Connects to `/ingest` over WebSocket
- [ ] Sends `hello` first, with `source_id` + `sensor` optics
- [ ] bboxes in `orig_size` coordinate space, origin top-left
- [ ] `orig_size` / `sent_size` / `frame_size` reported truthfully
- [ ] `ts` = capture time, Unix seconds, clock synced externally
- [ ] preview encoded (JPEG), `payload_kind` truthful
- [ ] frames sent as binary frames, detection/status/hello as text
- [ ] stable unique `source_id`; `track_id` (if sent) unique within source
- [ ] tolerates dropped malformed messages; reconnects + re-hellos
- [ ] does not assume any server→sensor return data

---

## Appendix: per-sensor annex template (fill one per real sensor)

*The ICD above is sensor-INDEPENDENT. Each concrete sensor gets a short annex
instantiating it. Not filled in now — this is the template.*

- **Sensor name / kind:** (e.g. IR camera, radar)
- **`source_id`:** the stable id this sensor uses
- **`sensor` info sent in hello:** kind, hardware_model, frame_width_px,
  frame_height_px, hfov_deg, vfov_deg
- **Native resolution / `orig_size`:**
- **Preview encoding / typical `sent_size`:**
- **Detection classes it emits (`cls` vocabulary):**
- **Status fields it populates:**
- **Known quirks / deviations:**
