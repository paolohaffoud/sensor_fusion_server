# C2 Sea-Skimming Protocol v1

## 1. Overview

This document defines the message format for the communications between the edge processing unit(s) (in charge of sending the sensor data) and the C2 server over a WebSocket.

## 2. Transport

Edge units connect to the server over a WebSocket.

**Endpoint:** `ws://<server-host>:<port>/ingest`
(default port 8080; use `wss://` when the server is behind a TLS-terminating
proxy or tunnel)

**Authentication:** every connection must present a shared token, by either
- a query parameter: `/ingest?token=<TOKEN>`, or
- an HTTP header: `Authorization: Bearer <TOKEN>`

The query parameter is checked first. The token is configured server-side via
the `C2_INGEST_TOKEN` environment variable.

**Connection rejection.** The server accepts the WebSocket, then closes it
with an application close code:


|
 Code 
|
 Reason 
|
|
------
|
--------
|
|
 4401 
|
 invalid ingest token 
|
|
 4409 
|
 another processor is already connected (v1 only — see §6) 
|

**Message framing.** Two kinds of WebSocket message are used:

- **Text frames** carry a single JSON object and nothing else. Used for
  messages with no binary payload: `hello`, `detection`, `status`.
- **Binary frames** carry a JSON header *plus* a binary payload (e.g. a JPEG),
  packed using the framing described in §3. Used for: `frame`, `alert`.

The rule: if a message has image or other binary data attached, it goes as a
binary frame; otherwise it goes as a text frame.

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
The message kind: one of `hello`, `frame`, `detection`, `status`, `alert`.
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

Sent once, immediately after connecting, to identify the source. Carries no binary payload. Send as a **text** WebSocket frame.

**`processor`** — string, optional.
Human-readable name of the edge pipeline, e.g. `"ir-pipeline"`.

**`version`** — string, optional.
Version of the edge software.

**`sensor`** — object, optional.
Declares the sensor's own properties, so the server does not need a
per-sensor configuration file. All sub-fields optional:

- `kind` — string, e.g. `"ir_camera"`, `"radar"`
- `hardware_model` — string, e.g. `"atr_1280hd"`
- `frame_width_px` — integer, native sensor width
- `frame_height_px` — integer, native sensor height
- `hfov_deg` — number, horizontal field of view in degrees
- `vfov_deg` — number, vertical field of view in degrees

Example:
```json
{"type": "hello", "ts": 1781856285.5, "source_id": "cam_fwd",
 "processor": "ir-pipeline", "version": "0.1",
 "sensor": {"kind": "ir_camera", "frame_width_px": 1280,
            "frame_height_px": 1024, "hfov_deg": 44.0, "vfov_deg": 35.2}}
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

The detections found in one frame. Carries no binary payload. Send as a **text** WebSocket frame.

**`frame_id`** — integer, **required**.
The frame these detections belong to; matches a `frame` message's `frame_id`.

**`frame_size`** — `[width, height]`, integers, **required**.
The coordinate space the bounding boxes are expressed in (normally equal to
the frame's `orig_size`).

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
 "frame_size": [1280, 1024],
 "detections": [{"track_id": "track-112", "bbox": [640, 512, 24, 18],
                 "score": 0.91, "cls": "uav"}]}
```

---

### 5.4 `status`

Periodic health and pose report. Carries no binary payload. Send as a **text** WebSocket frame. Both sub-objects and all their fields are optional; send whatever is available.

**`processor`** — object, optional. Edge pipeline health:

- `fps_in` — number, input frame rate
- `fps_out` — number, output/transmitted frame rate
- `dropped` — integer, frames dropped
- `name` — string

**`camera`** — object, optional. Sensor state and pose:

- `online` — boolean
- `heading_deg` — number, azimuth from North, clockwise
- `elevation_deg` — number, pitch above the local horizontal

Note: `heading_deg` / `elevation_deg` here report *live* pose. In the current
fixed-installation deployment the server uses static configured pose for
projection; live pose reporting is the intended path for moving platforms.

Example:
```json
{"type": "status", "ts": 1781856285.5,
 "processor": {"fps_in": 14.0, "fps_out": 13.8, "dropped": 2},
 "camera": {"online": true, "heading_deg": 12.0, "elevation_deg": 18.6}}
```

---

### 5.5 `alert`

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

## 6. Multi-source (`source_id`)

The protocol supports multiple sensors delivering to one server. Each message carries a `source_id` identifying which sensor produced it.

### Semantics

`source_id` is an opaque string chosen by the operator, stable for the lifetime of a sensor (e.g. `"cam_fwd"`, `"cam_aft"`, `"radar_1"`). It is the key under which the server maintains per-sensor state: latest frame, latest detections, connection status, and track lifecycles.

A message omitting `source_id` is treated as `source_id = "default"`. A single-sensor deployment may therefore ignore the field entirely.

### Track identity is scoped to the source

`track_id` values are only unique **within** a source. Two sensors may independently emit `track-7` referring to different objects. Receivers must key tracks by the pair `(source_id, track_id)`, never by `track_id` alone.

Correlating tracks *across* sources (e.g., recognising that `cam_fwd/track-7` and `radar_1/track-3` are the same physical object) is the job of the server's fusion stage, not of the senders. Senders should not attempt to coordinate `track_id` values between themselves.

### Registration

A sensor should send a `hello` (§5.1) on connect, declaring its `source_id` and, where known, its `sensor` properties. This allows the server to associate optical parameters with the source without per-sensor server-side configuration.

### Connection model

**v1 (current):** the server accepts exactly one concurrent ingest connection; a second is rejected with close code 4409.

**v2 (in progress):** the server accepts multiple concurrent ingest connections, each identified by its `source_id`. Two connections presenting the same `source_id` is a configuration error; behaviour is undefined and should be avoided.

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
- **`type: "radar_detections"`**: sensor-agnostic radar detections in  world-relative coordinates (range, bearing, radial velocity, RCS). Reserved; not yet implemented.
- Explicit payload part lengths in the `alert` header, replacing the JPEG marker-scanning described in §5.5.

### Negotiation

There is currently no version negotiation handshake. Senders and receivers are assumed to be deployed against a known protocol version. The `version` field in `hello` (§5.1) reports the *edge software* version, not the protocol version; a future revision may add explicit protocol version reporting.