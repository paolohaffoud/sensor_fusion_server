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
