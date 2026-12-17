# Sensor pose

Status: built. Nothing places measurements with it yet. Example values are
invented.

The server works out, for every sensor and for any time, where the sensor is
and how it is oriented: its **pose**. Fusion will ask for the pose at each
measurement's time; viewers get the latest one.

## 1. What a sensor pose contains

Names, units and senses are those of the `pose` message (`PROTOCOL.md` §5.7).

| Field | Meaning |
|---|---|
| `source_id` | the sensor the pose is of |
| `ts` | the time the pose is for |
| `lat_deg`, `lon_deg`, `alt_m` | position of the sensor's own reference point |
| `heading_deg`, `pitch_deg`, `roll_deg` | orientation of the sensor's own axes; for a camera, of its base |
| `velocity_ned_mps` | velocity of the sensor; zero for one that does not move |
| `sigma` | 1σ of each value above, keyed as in §5.7 |
| `origin` | `ins` or `site`: where the pose came from |

- Each value is there or not on its own, as in a `pose` message: an INS that
  is still aligning gives a position and no heading. `lat_deg` and `lon_deg`
  only come together.
- A value without a `sigma` is left out: it cannot be weighted.
- What a measurement needs depends on its sensor's `frame`: `north` needs the
  position, `level` also the heading, `sensor` also pitch and roll. Using a
  radial speed needs the velocity.
- A camera's pan and tilt are not part of its pose: they are measurements.

## 2. The pose of an INS at a time

The server keeps each INS's `pose` messages in time order, the latest 10 s
at least. Asked for the pose at a time *t*, it answers from the two messages
around *t*:

- Each value is interpolated linearly between the two; angles along the
  shorter arc. A value is given only if both messages have it.
- Its `sigma` is the larger of the two.

It gives no pose when:

| Case | Answer |
|---|---|
| *t* is after the newest message | not yet: ask again once the next one has arrived |
| the two messages are more than 0.2 s apart | none |
| *t* is before the oldest message kept | none |

- Nothing is extrapolated. On a platform rolling at 12°/s, holding the
  attitude for one 20 ms step is already 0.25° wrong.
- So fusion places a measurement a moment after it arrives, once the INS has
  passed its time. Viewers ask for the time of the newest message.
- 0.2 s is a starting value: on the same platform a straight line across it
  is less than 0.1° off.
- A message with the same `ts` as the previous one is dropped. One with an
  earlier `ts` means the INS's clock was set back: the server forgets that
  INS's earlier messages and starts again from it.

Assumed, not checked: every `ts` is on the same time scale. The server does
not know the difference between two edge clocks; 50 ms of it is 0.6° on that
platform.

## 3. The pose of a sensor that rides with an INS

A sensor that names an INS in `pose_source` gets its pose at a time *t* from
the pose of that INS at *t* (§2) and its own `mount` (`PROTOCOL.md` §5.1):

| Value | How | Needs from the INS |
|---|---|---|
| position | INS position plus `offset_m`, turned by the INS's heading, pitch and roll | position; the three angles unless the offset is zero |
| orientation | INS orientation turned by the mount's `yaw_deg`, `pitch_deg`, `roll_deg`; heading, pitch and roll are read back from the result | the three angles |
| velocity | INS velocity plus the velocity of the turned offset, from how it changes between the two messages around *t* | velocity; the three angles unless the offset is zero |

- A value whose needs are not met is left out; the others are still given.
- Angles are not added: with a mount yaw of 90°, the platform's roll is the
  sensor's pitch.
- The offset's own velocity is not small: 4.5 m above an INS rolling at 12°/s
  moves at about 1 m/s.
- No pose of the INS at *t*, or no `mount`: no pose. "Not yet" stays "not yet".
- `origin` is `ins`.

Its `sigma`:

| Key | Value |
|---|---|
| `position_m`, `alt_m` | the INS's, combined (root sum of squares) with the offset's length times the largest of the INS's three angle `sigma` |
| `heading_deg` | the INS's |
| `pitch_deg`, `roll_deg` | the larger of the INS's two |
| `velocity_mps` | the INS's |

- The added position term is under 1 cm for an offset of 4.9 m and 0.1°; it
  counts on a large platform.
- The mount can turn the platform's roll into the sensor's pitch, so the two
  share the larger `sigma`. Exact for a mount turned by `yaw_deg` only, an
  approximation for a tilted one.

Assumed, not checked:

- `mount` is exact and the platform rigid. A sensor fixed 0.3° off its
  declared `yaw_deg` is wrong by three times a heading `sigma` of 0.1°,
  always the same way, and nothing in the pose says so.
- The INS's angle error does not change between two neighbouring messages, so
  the velocity of the offset adds nothing to `velocity_mps`.

## 4. The pose of a sensor that does not move

The server's operator writes it in the **site file**: JSON, one entry per
`source_id`, with the fields of a `pose` message (`PROTOCOL.md` §5.7) except
the velocity:

    {"cam_a": {"lat_deg": 12.345000, "lon_deg": -45.678000, "alt_m": 31.0,
               "heading_deg": 140.0, "pitch_deg": 0.0, "roll_deg": 0.0,
               "sigma": {"position_m": 0.5, "alt_m": 0.5, "heading_deg": 0.5,
                         "pitch_deg": 0.2, "roll_deg": 0.2}}}

- The values are those of §1: the sensor's own reference point and axes; for
  a camera, of its base. There is no `mount`.
- Senses are those of §5.7. The two usual mistakes: a heading from magnetic
  North, and a height above sea level instead of above the ellipsoid. They
  are wrong by degrees and by tens of metres.
- A value may be left out, e.g. pitch and roll for a `north` radar. A value
  given needs its `sigma`.
- The `sigma` is the error of the survey: constant, not noise.

The pose at any time is the entry as written, with a velocity of zero, known
exactly, and `origin` `site`. An entry is used unless the sensor's `hello`
names an INS; the server then logs that it is not used.
An INS should have no entry: it is shown at the entry while the sensors
riding with it follow its `pose` messages. The server logs a warning at its
first `pose`.

Reading it:

- The setting `C2_SITE_FILE` gives its path. Not set: no site file, and a
  sensor that does not move has no pose.
- It is read once, at start. A change needs a restart.
- A fault stops the server at start, by name: file missing, not JSON, a name
  given twice, unknown field, a value without its `sigma`, a `sigma` without
  its value, `lat_deg` without `lon_deg`. The file is written by hand; a
  half-read one would fail silently.

Keeping it out of the repository:

- The real file holds real positions and is never committed: `site.json` is
  in `.gitignore`.
- The repository carries `site.example.json`, with invented values.

## 5. What viewers get

Once a second the server sends viewers one message with the pose of every
sensor it knows: every source it has heard from and every entry of the site
file.

    {"type": "sensor_poses", "ts": 1796967002.0,
     "sensors": [
       {"source_id": "radar_1", "ts": 1796967001.98, "age_s": 0.03,
        "lat_deg": 12.345660, "lon_deg": -45.678890, "alt_m": 16.9,
        "heading_deg": 87.4, "pitch_deg": -1.2, "roll_deg": 4.9,
        "velocity_ned_mps": [0.5, 6.1, 0.1],
        "sigma": {"position_m": 1.5, "alt_m": 2.5, "heading_deg": 0.1,
                  "pitch_deg": 0.02, "roll_deg": 0.02, "velocity_mps": 0.05},
        "origin": "ins"},
       {"source_id": "cam_b"}]}

- Each entry is a pose of §1. For an INS and a sensor riding with one, it is
  the pose at the time of the INS's newest message; for a sensor of the site
  file, at the message's `ts`.
- `age_s` is how long ago that INS message arrived, on the server's clock; 0
  for a sensor of the site file. An INS that falls silent keeps its last
  pose, growing older: the viewer decides when to show it as stale.
- A sensor without a pose is listed with its `source_id` alone: connected but
  not placed is a fault the operator should see.
- An INS is listed like any sensor: it shows where the platform is. Its
  `pose` messages are still not forwarded.
- A sensor of the site file is listed before it has connected. Whether a
  sensor is alive is told by `last_seen`, not by its pose.
- One message, not one per sensor: a viewer's queue holds 8 messages, and a
  burst of one per sensor would push out pictures, or its own first entries.
- A viewer that connects late needs nothing more: the next message is at most
  a second away.
- The pose is for showing where a sensor is. A viewer does not place
  measurements with it: the server does that, at each measurement's time.
