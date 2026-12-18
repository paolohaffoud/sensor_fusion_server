# Placing measurements

Status: design, on paper only. Nothing is built. Example values are invented.

The server places each measurement in the world: it says where the
measurement starts and in which direction it points, with an uncertainty,
using the sensor's pose at the measurement's time (`SENSOR_POSE.md`). Fusion
works on placed measurements only. Matching them to targets and tracking are
not part of this document.

## 1. What a placed measurement contains

A placed measurement is a **line of sight**: a place, a direction from it,
and a distance along it where the sensor measured one. One radar plot gives
one; one box of a camera's `detection` gives one.

| Field | Meaning |
|---|---|
| `source_id` | the sensor that measured it |
| `ts` | the time of the measurement |
| `lat_deg`, `lon_deg`, `alt_m` | where the sensor was at `ts`: the start of the line |
| `azimuth_deg` | direction of the line, from true North, clockwise |
| `elevation_deg` | angle of the line above the horizontal |
| `range_m` | distance from the sensor along the line |
| `radial_speed_mps` | the target's own speed along the line, positive when moving away; the sensor's motion is removed |
| `sigma` | 1σ of each value above (§6) |

- It is not a point. A camera measures no distance: its line has no
  `range_m`, and where the target is along it is for fusion to find.
- Each value is there or not on its own. A 2D radar gives no
  `elevation_deg`. Only the place and `azimuth_deg` are always there:
  without them nothing is placed.
- A value without a `sigma` is left out, as in a sensor pose.
- The form is the same for every sensor: fusion looks at which values are
  there, not at the kind of sensor.
- The place travels with each measurement: on a moving platform, two plots
  of one scan start from different places.
- Nothing is invented: no assumed height for a 2D radar, no assumed distance
  for a camera.
- What the sensor says about the target itself is carried unchanged:
  `snr_db`, `score`, `cls`, `track_id`.

Why not a point with an error around it: a radar's error is simple in its
own terms, 5 m along the line and 0.5° across it, which is 28 m at 3250 m
and 87 m at 10 km. As a point it is a thin curved slab that three numbers do
not describe.
