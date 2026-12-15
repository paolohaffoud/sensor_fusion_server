# Sensor pose — design

Status: design on paper; nothing here is built. Example values are invented.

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
- A message whose `ts` is not after the previous one's is dropped.

Assumed, not checked: every `ts` is on the same time scale. The server does
not know the difference between two edge clocks; 50 ms of it is 0.6° on that
platform.
