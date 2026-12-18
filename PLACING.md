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

## 2. The world a line of sight is given in

Each line is given at its own start: `azimuth_deg` is from true North at
the sensor's place, `elevation_deg` above the horizontal at the sensor's
place.

- The place is on the WGS84 ellipsoid, as in a sensor pose; `alt_m` is the
  height above it.
- True North is along the meridian through that place. The horizontal is the
  plane at right angles to the ellipsoid's vertical there.
- A line with its start is complete: nothing more is needed to find it in
  space. There is no centre of the site to choose, so no further real
  position to configure and to keep out of the repository.

Two sensors share neither their North nor their horizontal. Between two
places 10 km apart:

| What differs | By |
|---|---|
| their horizontals | 0.09° |
| their Norths, one east of the other at latitude 45° | 0.09° |
| the sea at one, below the horizontal plane of the other | 8 m; 31 m at 20 km, 70 m at 30 km |

- 0.09° is as much as an INS's heading `sigma` of 0.1°: taking a site as
  flat is not a small error.
- So two lines are never compared by their angles alone. Fusion first brings
  both into one frame of its own; that conversion is exact. Which frame is
  fusion's choice and not part of placing.

Not chosen:

- One flat map for the whole site. It needs a centre, and on it the sea is
  not flat: 10 km from the centre it is 8 m below the map. A height read off
  the map is not a height above the sea, which a sea-skimming target makes
  easy to get wrong.
- Earth-centred x, y, z. Exact, but not readable, and a direction of three
  numbers cannot say "elevation not known" (§1).

Assumed, not checked:

- The line is straight. The air bends it down towards the sea: for a radar
  in standard air the target is about 2 m below the straight line at 10 km
  and 18 m at 30 km. Small against a radar's elevation `sigma` of 1.5°; at
  30 km it is 0.03°, close to a camera's 0.05°.
- `alt_m` is not a height above the sea: the sea is up to about 100 m above
  or below the ellipsoid, depending on the place. Placing does not need the
  sea; fusion will, to say how high a target flies.
- An INS levels itself on gravity, not on the ellipsoid. The two differ by
  less than 0.01° in most places.

## 3. When a measurement is placed

A measurement is placed with the sensor's pose at the measurement's own
time, not at the time its message arrived: a radar plot's `ts`, or its
message's `ts` when it has none; a `detection`'s `ts`.

The server asks for that pose when the message arrives (`SENSOR_POSE.md`
§2 to §4):

| Answer | What the server does |
|---|---|
| a pose | places the measurement at once |
| not yet | keeps the message and waits |
| none | does not place it |

- "Not yet" is the answer for a sensor that rides with an INS, until a
  `pose` message with a later `ts` has arrived: nothing is extrapolated. At
  50 to 100 `pose` messages a second that is 10 to 20 ms at most, and no
  wait when the measurement took longer than that to reach the server.
- A sensor of the site file has a pose at any time: it never waits.
- A message waits as a whole, for the latest time in it. Each plot or box
  is then placed, or not, on its own.
- A message waits 0.5 s at most, counted on the server's clock from its
  arrival. After that nothing of it is placed. Without this an INS that has
  stopped would keep it waiting for ever.
- "None" is final: a later `pose` message does not change it.
- Placed measurements do not come out in the order of their `ts`: one
  sensor waits, another does not. Fusion takes each at its `ts`.
- §7 says how a measurement that was not placed is reported.

0.5 s is a starting value. It is 25 times the longest wait expected, and
leaves room for a link that holds the INS's messages back and then delivers
them together. Longer makes fusion's input late: a target at 300 m/s covers
150 m in 0.5 s.

Not chosen:

- Taking the newest pose without waiting. On the platform of
  `SENSOR_POSE.md` §2, a pose 20 ms old is already 0.25° wrong.
- Extending the last two `pose` messages forward. Over 20 ms it would be
  accurate, but it saves those 20 ms and no more, and it needs a rule of its
  own for how far is too far.

Assumed, not checked: a sensor's `ts` and its INS's are on one clock (§6).
A sensor more than 0.5 s ahead of its INS is never placed; one far behind
is not placed either. In between it is placed with the pose of another
moment, and nothing shows it.
