# Sensor Fusion Server Protocol v1

## 1. Overview

This document defines the message format for the communications between the edge processing unit(s) (in charge of sending the sensor data) and the C2 server over a WebSocket.
§9 lists what the server sends on to viewers.

## 2. Transport

Edge units connect to the server over a WebSocket.

**Endpoint:** `ws://<server-host>:<port>/ingest`
(default port 8080; use `wss://` when the server is behind a TLS-terminating
proxy or tunnel)

**Authentication:** not enforced yet — the server accepts every connection
(`auth.py` is a stub). The intended scheme: a shared token sent as
`/ingest?token=<TOKEN>` or `Authorization: Bearer <TOKEN>`, with close code
4401 on failure.

**Message framing.** Two kinds of WebSocket message are used:

- **Text frames** carry a single JSON object and nothing else. Used for
  messages with no binary payload: `hello`, `detection`, `status`,
  `radar_plots`, `pose`.
- **Binary frames** carry a JSON header *plus* a binary payload (e.g. a JPEG),
  packed using the framing described in §3. Used for: `frame`, `alert`.

The rule: if a message has image or other binary data attached, it goes as a
binary frame; otherwise it goes as a text frame.

**Numbers.** `NaN` and `Infinity` are not JSON: a message that carries one,
in any field, is dropped whole. A value that is not known is left out.

## 3. Wire format (binary framing)

Binary WebSocket messages carry a JSON header followed by a binary payload,
packed into a single message using a fixed 4-byte length prefix.

### Layout

+----------------+------------------------+------------------------+
| 4 bytes        | N bytes                | rest of message        |
| header length  | JSON header (UTF-8)    | binary payload         |
| (uint32, BE)   |                        | (e.g. JPEG bytes)      |
+----------------+------------------------+------------------------+
^                ^                        ^
byte 0         byte 4                  byte 4+N


### Fields

**Header length (bytes 0–3).** An unsigned 32-bit integer, **big-endian**
(network byte order). 
Its value `N` is the length in bytes of the JSON header
*only* — it does **not** include the 4 prefix bytes, and it does **not**
include the payload.

**JSON header (bytes 4 to 4+N).** Exactly `N` bytes of UTF-8 encoded JSON.
It must decode to a JSON **object** (`{...}`), not an array or scalar. Its
contents are the message fields defined in §5. Every header includes a `type`
field identifying the message kind.

**Payload (bytes 4+N to end).** All remaining bytes of the message. There is
no payload length field — the payload is defined as "everything after the
header", so its length is `total_message_length - 4 - N`. The payload may be
empty. Its interpretation depends on the message type and, where present, the
header's `payload_kind` field.

### Worked example

A frame header of `{"type":"frame","frame_id":7}` is 28 bytes of UTF-8, so
`N = 28` (`0x1C`). With a 5-byte payload `HELLO`, the complete message is:

00 00 00 1C ← N = 28, big-endian uint32
7B 22 74 79 70 65 22 3A 22 66 72 61 6D 65 22 ← {"type":"frame"
2C 22 66 72 61 6D 65 5F 69 64 22 3A 37 7D ← ,"frame_id":7}
48 45 4C 4C 4F ← HELLO (payload)


Total message length: 4 + 28 + 5 = 37 bytes.

### Encoding procedure

1. Serialise the header object to JSON, then encode to UTF-8 → `header_bytes`.
2. Compute `N = len(header_bytes)`; pack as big-endian uint32 → 4 bytes.
3. Concatenate: `prefix + header_bytes + payload`.

Compact JSON (no insignificant whitespace) is recommended to reduce overhead,
but not required — the length prefix makes any valid encoding parseable.

### Decoding procedure

1. If the message is shorter than 4 bytes → **malformed**.
2. Read bytes 0–3 as a big-endian uint32 → `N`.
3. If `4 + N` exceeds the message length → **malformed**.
4. Decode bytes 4 to 4+N as UTF-8, parse as JSON. If either step fails, or the
   result is not an object → **malformed**.
5. The payload is bytes 4+N to the end.

### Error conditions

A receiver must reject a message as malformed in these cases:

| Condition                                  | Meaning                                     |
|--------------------------------------------|---------------------------------------------|
| Message shorter than 4 bytes               | Cannot contain a length prefix              |
| `4 + N` > message length                   | Declared header length overruns the message |
| Header bytes are not valid UTF-8           | Corrupt header                              |
| Header is not valid JSON, or not an object | Corrupt or wrong-shaped header              |

The server logs and drops malformed messages; it does not close the
connection. Senders should treat this as a bug on their side, since a
malformed message is silently discarded and its data lost.


## 4. Common envelope

Every message (text / binary) carries the same three envelope fields at the top level of its JSON object. Together they answer:
*what kind of message is this, who sent it, and when.*

**`type`** — string, **required**.
The message kind: one of `hello`, `frame`, `detection`, `status`, `alert`, `radar_plots`, `pose`.
This is the routing key of the entire protocol. A receiver reads `type` first and dispatches to the appropriate handler. A message whose `type` is unrecognised is ignored rather than treated as an error, so that a newer sender can introduce message kinds an older server does not yet understand.

**`source_id`** — string, optional, defaults to `"default"`.
Identifies which sensor produced this message. Omitting it is equivalent to sending `"default"`. Full semantics in §6.

**`ts`** — number, **required**.
Seconds since the Unix epoch (1970-01-01 UTC), as a floating-point value —
for example `1781856285.5`. This is the time the underlying data was captured
or the event occurred, **not** the time the message was transmitted; senders
should timestamp at the source so that latency through the pipeline does not
distort the record.

Clocks are not synchronised by this protocol. Where cross-sensor time
alignment matters (notably for fusion across sources), sensors should be
synchronised externally — e.g. NTP, PTP (IEEE 1588), or per-device GPS.

### Message-specific fields

Beyond the envelope, each message type adds its own fields, defined in §5.
For binary messages (`frame`, `alert`) the envelope and message-specific fields all live in the JSON header described in §3; the binary payload carries only the image or data bytes.

### Unknown fields

Receivers **must ignore** fields they do not recognise rather than rejecting the message. This allows a sender to add fields and a newer edge unit to talk to an older server without coordinated upgrades. (The server implements this via Pydantic's `extra="ignore"`.)

## 5. Message types

Each message carries the envelope fields from §4 plus the type-specific fields below. Fields marked **required** must be present; optional fields may be omitted entirely (they are not required to be sent as `null`).

---

### 5.1 `hello`

Sent first, on every connection, to identify the source. Carries no binary payload. Send as a **text** WebSocket frame.

**`processor`** — string, optional.
Human-readable name of the edge pipeline, e.g. `"ir-pipeline"`.

**`version`** — string, optional.
Version of the edge software.

**`sensor`** — object, optional.
Declares the sensor's own properties. All sub-fields optional:

- `kind` — string, e.g. `"ir_camera"`, `"radar"`, `"ins"`
- `hardware_model` — string, e.g. `"atr_1280hd"`
- `frame_width_px` — integer, native sensor width
- `frame_height_px` — integer, native sensor height

Sub-fields that place a sensor's measurements in the world. The server works
out the sensor's pose from `pose_source`, `mount` and an INS's `sigma`
(`SENSOR_POSE.md`); it stores the others and does not use them yet:

- `frame` — string, **required for a radar and for a camera**. What its
  angles are relative to: `sensor` (its own axes as mounted; for a camera,
  those of its base), `level` (roll and pitch already removed, direction
  still relative to the platform) or `north` (level, direction from true
  North).
- `mount` — object, **required with `pose_source`** and only used with it:
  without it the sensor has no pose. Where the sensor sits relative to the
  INS reference point: `offset_m` as `[forward, right, down]` in metres, and
  `yaw_deg`, `pitch_deg`, `roll_deg`, applied in that order. A part left out
  is zero. For a camera, of its base.
- `sigma` — object, **required for a radar, a camera and an INS**. Nominal
  1σ uncertainty; keys in §5.3, §5.6 and §5.7.
- `pose_source` — string. The `source_id` of the INS on the same platform:
  the sensor's pose comes from that INS and `mount`. Omit for a sensor that
  does not move: the server reads its pose from its site file, by
  `source_id`. With neither, measurements are stored but not placed in the
  world.
- `hfov_deg`, `vfov_deg` — numbers, **required for a camera**. Horizontal
  and vertical field of view of the whole picture, in degrees.

Example:
```json
{"type": "hello", "ts": 1781856285.5, "source_id": "cam_fwd",
 "processor": "ir-pipeline", "version": "0.1",
 "sensor": {"kind": "ir_camera", "frame_width_px": 1280,
            "frame_height_px": 1024, "hfov_deg": 44.0, "vfov_deg": 35.2,
            "frame": "sensor", "sigma": {"pan_deg": 0.05, "tilt_deg": 0.05}}}
```

---

### 5.2 `frame`

One video frame. Sent as a **binary** WebSocket frame using the §3 framing: the JSON header below, followed by the encoded image bytes as payload.

**`frame_id`** — integer ≥ 0, **required**.
Monotonically increasing frame counter. Used to correlate a frame with its `detection` message and to detect gaps. The server does *not* deduplicate repeated `frame_id` values; every frame received is forwarded.

**`orig_size`** — `[width, height]`, integers, **required**.
Dimensions of the *original* captured frame. Detection bounding boxes are expressed in this coordinate space, so it is required for correct overlay and projection even when the transmitted image is downscaled.

**`sent_size`** — `[width, height]`, integers, **required**.
Dimensions of the image actually contained in the payload.

**`payload_kind`** — string, optional, defaults to `"jpeg_preview"`.
Describes what the binary payload contains:

- `jpeg_preview` — JPEG-encoded image for display. Lossy; **not** a
  scientific data product.
- `raw_u16` — raw unsigned 16-bit sensor data (reserved; see §8).

Example header:
```json
{"type": "frame", "ts": 1781856285.5, "frame_id": 47,
 "orig_size": [1280, 1024], "sent_size": [640, 512],
 "payload_kind": "jpeg_preview"}
```

---

### 5.3 `detection`

The detections found in one frame. Sent for every frame searched, also when nothing was found: the server then knows where the camera looked and saw nothing. Carries no binary payload. Send as a **text** WebSocket frame.

A camera must declare `frame`, `sigma` and its field of view in its `hello`
(§5.1). Detections from a camera that has not are stored and forwarded but
not placed in the world.

**`frame_id`** — integer, **required**.
The frame these detections belong to; matches a `frame` message's `frame_id`.

**`frame_size`** — `[width, height]`, integers, **required**.
The coordinate space the bounding boxes are expressed in (normally equal to
the frame's `orig_size`).

**`pan_deg`**, **`tilt_deg`** — numbers, optional. Where the camera pointed
at `ts`, in the declared `frame`: pan clockwise seen from above, from the
frame's forward axis; tilt above the frame's horizontal plane. A camera that
cannot move sends 0 for both. Omit them when the angles at `ts` are not
known, e.g. during a fast slew: the detections are then stored and forwarded
but not placed in the world. The server does not use them yet.

**`hfov_deg`**, **`vfov_deg`** — numbers, optional. Field of view at `ts`,
for a camera that zooms. Override the `hello` values.

**`sigma`** — object, optional. 1σ uncertainty of `pan_deg` and `tilt_deg`,
keyed by those names. Overrides the `hello` values key by key, e.g. larger
while the camera slews. A camera that cannot move declares how steadily it
holds its direction. The uncertainty of a box in the picture is not sent:
the server will derive it from the box.

**`detections`** — array of detection objects, **required**.
May be empty. Each object contains:

- **`track_id`** — string, optional. Edge-supplied identity hint, stable
  across frames if sent; the server does not depend on it.
  *(Legacy senders may use `id`; see §7.)*
- **`bbox`** — `[x, y, width, height]`, four numbers, **required**.
  Pixel coordinates in the `frame_size` space; origin top-left.
- **`score`** — number in `[0.0, 1.0]`, optional. Detection confidence.
- **`cls`** — string, optional. Classification label, e.g. `"uav"`. The
  vocabulary is defined by the sender, not by this protocol.
  *(Legacy senders may use `class`; see §7.)*

Example:
```json
{"type": "detection", "ts": 1781856285.5, "frame_id": 47,
 "frame_size": [1280, 1024], "pan_deg": 31.5, "tilt_deg": 4.0,
 "detections": [{"track_id": "track-112", "bbox": [640, 512, 24, 18],
                 "score": 0.91, "cls": "uav"}]}
```

---

### 5.4 `status`

Periodic health report. Carries no binary payload. Send as a **text** WebSocket frame. Both sub-objects and all their fields are optional; send whatever is available.

**`processor`** — object, optional. Edge pipeline health:

- `fps_in` — number, input frame rate
- `fps_out` — number, output/transmitted frame rate
- `dropped` — integer, frames dropped
- `name` — string

**`camera`** — object, optional. Sensor state:

- `online` — boolean

Example:
```json
{"type": "status", "ts": 1781856285.5,
 "processor": {"fps_in": 14.0, "fps_out": 13.8, "dropped": 2},
 "camera": {"online": true}}
```

---

### 5.5 `alert`

> **Legacy.** The server logs and ignores this message. Alerting is planned as
> a server stage on fused tracks; this section records the previous system's format.

A track has met the alert criteria. Sent as a **binary** WebSocket frame using the §3 framing, with imagery in the payload.

**`track_id`** — string, **required**. The track that triggered the alert.

**`frame_id`** — integer, **required**. Frame at which it triggered.

**`track_length`** — integer ≥ 1, **required**.
Number of frames the track has persisted at trigger time.

**`bbox`** — `[x, y, width, height]`, four numbers, **required**.
Target bounding box, in original-frame pixel coordinates.

**`score`** — number in `[0.0, 1.0]`, optional. Confidence at trigger.

**`cls`** — string, optional. Classification. *(Legacy: `class`; see §7.)*

**`crop_size`** — `[width, height]`, integers, optional, defaults to
`[320, 256]`. Dimensions of the target crop image in the payload.

**`dog_size`** — `[width, height]`, integers, optional, defaults to
`[640, 512]`. Dimensions of the DoG (Difference of Gaussians) response map
in the payload.

Optional target metadata, all omitted if unavailable:

- `detection_area` — number
- `detection_probability` — number
- `geolocation` — `[latitude, longitude]`, two numbers
- `altitude` — number, metres
- `target_size` — number, metres

**Payload.** The binary payload contains two concatenated JPEG images: the
target crop first, then the DoG response map. Receivers separate them by
scanning for the JPEG end-of-image marker (`FF D9`) followed by the next
start-of-image marker (`FF D8`).

> **Known weakness.** Concatenating two JPEGs with no explicit length or
> offset is fragile. It relies on marker-scanning heuristics and fails if
> either image contains embedded markers. A future protocol version should
> carry explicit payload part lengths in the header. Documented here because
> it is current behaviour, not because it is good practice.

Example header:
```json
{"type": "alert", "ts": 1781856294.9, "track_id": "track-597",
 "frame_id": 600, "track_length": 121, "bbox": [700, 300, 28, 22],
 "score": 0.95, "cls": "uav",
 "crop_size": [320, 256], "dog_size": [640, 512]}
```

---

### 5.6 `radar_plots`

> The server validates, stores and forwards plots; it does not fuse them yet.

The plots of one radar: its detections, before any tracking. Carries no
binary payload. Send as a **text** WebSocket frame. The envelope `ts` is the
time of the latest plot in the message.

Sent at least once per scan, also when there is no plot; the envelope `ts`
is then the time the scan ended.

A radar must declare `frame` and `sigma` in its `hello` (§5.1). Plots from a
radar that has not are stored but not used for fusion.

**`plots`** — array of plot objects, **required**.
May be empty: the radar looked and saw nothing. Each object contains:

- **`range_m`** — number > 0, **required**. Distance from the radar, metres.
- **`azimuth_deg`** — number, **required**. Direction, clockwise seen from
  above, from the forward axis of the declared `frame`.
- **`elevation_deg`** — number, optional. Angle above the frame's horizontal
  plane. Omit for a 2D radar.
- **`radial_speed_mps`** — number, optional. Rate of change of `range_m`:
  positive when moving away. As measured, relative to the radar; not
  corrected for the platform's own motion.
- **`ts`** — number, optional. Measurement time of this plot; defaults to the
  envelope `ts`. Required when plots in one message were measured more than
  10 ms apart.
- **`sigma`** — object, optional. 1σ uncertainty of this plot, keyed by
  `range_m`, `azimuth_deg`, `elevation_deg`, `radial_speed_mps`. Overrides
  the `hello` values key by key.
- **`snr_db`** — number, optional. Signal-to-noise ratio.

There are no quality flags. A degraded measurement (edge of scan, saturation)
is sent with a larger `sigma`. A value that may be ambiguous is not sent:
omit the radial speed, or drop the plot if the range is in doubt.

Example, with the `hello` that goes before it:
```json
{"type": "hello", "ts": 1796967000.0, "source_id": "radar_1",
 "sensor": {"kind": "radar", "frame": "sensor", "pose_source": "ins_1",
            "mount": {"offset_m": [2.0, 0.0, -4.5],
                      "yaw_deg": 0.0, "pitch_deg": 0.0, "roll_deg": 0.0},
            "sigma": {"range_m": 5.0, "azimuth_deg": 0.5,
                      "elevation_deg": 1.5, "radial_speed_mps": 0.3}}}
```
```json
{"type": "radar_plots", "ts": 1796967001.25, "source_id": "radar_1",
 "plots": [{"ts": 1796967001.12, "range_m": 3250.0, "azimuth_deg": 41.2,
            "elevation_deg": 1.8, "radial_speed_mps": -62.0, "snr_db": 17.5,
            "sigma": {"azimuth_deg": 0.9}}]}
```

---

### 5.7 `pose`

> The server validates and stores poses, and works out the pose of each sensor
> from them (`SENSOR_POSE.md`). Poses are never forwarded to viewers.

Position, heading and attitude of a platform, from its INS. Carries no binary
payload. Send as a **text** WebSocket frame, 50 to 100 times a second. The
INS is a source of its own; sensors name it with `pose_source` in their
`hello` (§5.1).

The envelope `ts` is the time the pose was valid. The server interpolates
between two poses, so an accurate `ts` matters more than a high rate. `ts`
must increase from one pose to the next: a repeat is dropped, and an earlier
one makes the server forget that INS's poses so far. Two poses more than
0.2 s apart give no pose between them.

All fields below are optional. A value the INS cannot vouch for is not sent,
e.g. the heading during alignment.

- `lat_deg`, `lon_deg` — numbers. Position of the INS reference point, WGS84.
- `alt_m` — number. Height above the WGS84 ellipsoid, metres.
- `heading_deg` — number. From true North, clockwise.
- `pitch_deg`, `roll_deg` — numbers. Pitch positive bow up; roll positive
  right side down.
- `velocity_ned_mps` — `[north, east, down]`, metres per second.
- `sigma` — object. 1σ uncertainty of this pose, keyed by `position_m`
  (horizontal), `alt_m`, `heading_deg`, `pitch_deg`, `roll_deg`,
  `velocity_mps`. Overrides the `hello` values key by key.
- `source` — string. How the position was obtained: `gnss`, `rtk`
  or `dead_reckoning`. For the operator; fusion does not use it.

Example, with the `hello` that goes before it:
```json
{"type": "hello", "ts": 1796967000.0, "source_id": "ins_1",
 "sensor": {"kind": "ins",
            "sigma": {"position_m": 1.5, "alt_m": 2.5, "heading_deg": 0.1,
                      "pitch_deg": 0.02, "roll_deg": 0.02, "velocity_mps": 0.05}}}
```
```json
{"type": "pose", "ts": 1796967001.12, "source_id": "ins_1",
 "lat_deg": 12.345678, "lon_deg": -45.678901, "alt_m": 12.4,
 "heading_deg": 87.35, "pitch_deg": -1.20, "roll_deg": 4.85,
 "velocity_ned_mps": [0.4, 6.1, 0.1], "source": "gnss"}
```

## 6. Multi-source (`source_id`)

The protocol supports multiple sensors delivering to one server. Each message carries a `source_id` identifying which sensor produced it.

### Semantics

`source_id` is an opaque string chosen by the operator, stable for the lifetime of a sensor (e.g. `"cam_fwd"`, `"cam_aft"`, `"radar_1"`). It is the key under which the server maintains per-sensor state: latest frame, latest detections, connection status, and track lifecycles.

A message omitting `source_id` is treated as `source_id = "default"`. A single-sensor deployment may therefore ignore the field entirely.

### Track identity is scoped to the source

`track_id` values are only unique **within** a source. Two sensors may independently emit `track-7` referring to different objects. Receivers must key tracks by the pair `(source_id, track_id)`, never by `track_id` alone.

Correlating tracks *across* sources (e.g., recognising that `cam_fwd/track-7` and `radar_1/track-3` are the same physical object) is the job of the server's fusion stage, not of the senders. Senders should not attempt to coordinate `track_id` values between themselves.

### Registration

A sensor must send a `hello` (§5.1) first on every connection, declaring its `source_id` and its `sensor` properties. Without it the server still stores and forwards the sensor's messages, but cannot place its measurements in the world.

### Connection model

The server accepts multiple concurrent ingest connections, each identified by
its `source_id`. Two connections presenting the same `source_id` is a
configuration error; behaviour is undefined and should be avoided.

---

## 7. Legacy and deprecated fields

The protocol tolerates field names used by earlier edge software. New implementations should use the canonical names; the server accepts both.

### Field aliases

**`track_id`** — legacy alias: **`id`**.
Used in detection objects (§5.3). Both spellings accepted on input.

**`cls`** — legacy alias: **`class`**.
Used in detection objects (§5.3) and the alert header (§5.5). Both spellings accepted on input. `class` exists as a wire name because it is a reserved word in Python and cannot be used as a field name in the server's models; `cls` is the canonical form.

### Deprecated fields

**`encoding`** — previously carried on `frame` headers with the constant value `"jpeg"`. Superseded by `payload_kind` (§5.2), which can express formats beyond JPEG. The server ignores `encoding` if present. New senders should omit it.

**`heading_deg`**, **`elevation_deg`** — previously carried in `status.camera`
as the camera's direction from North. Superseded by `pan_deg` and `tilt_deg`
on `detection` (§5.3). The server does not use them. New senders should omit
them.

### Unknown fields generally

Per §4, receivers ignore fields they do not recognise. Deprecated fields are therefore harmless to send, and removing them from an edge unit requires no coordinated server change.

---

## 8. Versioning

This document describes **protocol version 1**.

### Compatibility rules

The following changes are **backward-compatible** and may be made without a version bump. Receivers must tolerate them:

- Adding a new optional field to an existing message type
- Adding a new message `type` (unknown types are ignored — §4)
- Adding a new permitted value to an open-vocabulary field such as `cls`
- Adding a new `payload_kind` value

The following are **breaking** changes and require a version increment:

- Adding a required field, or making an optional field required
- Removing or renaming a field without retaining an alias
- Changing a field's type or units
- Changing the wire framing (§3)

### Reserved for future versions

Declared here so implementers do not use these names for other purposes:

- **`payload_kind: "raw_u16"`**: raw unsigned 16-bit sensor data, for transmitting scientific data products rather than display imagery. Reserved; not yet implemented.
- **`payload_kind: "h264"`**: encoded video stream for bandwidth-constrained links. Reserved; not yet implemented.
- Explicit payload part lengths in the `alert` header, replacing the JPEG marker-scanning described in §5.5.

### Negotiation

There is currently no version negotiation handshake. Senders and receivers are assumed to be deployed against a known protocol version. The `version` field in `hello` (§5.1) reports the *edge software* version, not the protocol version; a future revision may add explicit protocol version reporting.

---

## 9. What viewers get (`/stream`)

A viewer connects to `ws://<server-host>:<port>/stream` and sends nothing.
Authentication is not enforced yet, as in §2.

**Forwarded from the sensors**, exactly as received and from every source:
`frame`, `detection`, `radar_plots` and `status`. Never forwarded: `hello`,
`pose` and `alert`.

**The server's own messages**, both text:

- `last_seen`: `{"type": "last_seen", "source_id": "cam_a", "age_s": 3.2}`.
  How long ago, in seconds on the server's clock, that source last sent a
  message the server accepted. Sent once per source, when the viewer
  connects.
- `sensor_poses`: the pose of every sensor, once a second (`SENSOR_POSE.md`
  §5).

**On connecting**, a viewer first gets what the server holds for each source
it has heard from, the most recently heard first: its latest `status`,
`frame`, and `detection` or `radar_plots`, where there is one, then its
`last_seen`.

**A viewer that reads too slowly loses messages.** The server keeps 8
waiting for each viewer (setting `C2_VIEWER_QUEUE_MAX`) and drops the oldest
to make room. The messages sent on connecting are not among them.
