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

## 4. Placing a radar plot

One plot gives one line of sight. Its start is the radar's position at the
plot's time (§3). `range_m` and `snr_db` are carried as sent. What is done
to the direction depends on the radar's `frame`:

| `frame` | `azimuth_deg` | `elevation_deg` | Needs, besides the position |
|---|---|---|---|
| `north` | as sent | as sent | nothing |
| `level` | plus the radar's heading | as sent | heading |
| `sensor` | turned | turned | heading, pitch and roll |

- A plot whose needs are not met is not placed: an INS that is still
  aligning gives no heading.
- The heading, pitch and roll are the radar's own, not its INS's
  (`SENSOR_POSE.md` §3).
- `azimuth_deg` is given from 0° up to 360°.

Turning a plot of frame `sensor`:

1. Its azimuth and elevation give a direction along the radar's own axes:
   forward, right, down.
2. That direction is turned by the radar's roll, then its pitch, then its
   heading. It is now along north, east, down.
3. `azimuth_deg` and `elevation_deg` are read back from it.

The angles are not added. With a heading of 87.35°, a pitch of −1.20° and a
roll of 4.85°, a plot at azimuth 41.2° and elevation 1.8° is placed at
128.59° and −2.30°. Adding gives 128.55° and 1.80°: 4.1° too high, which is
232 m at 3250 m.

### A plot without elevation

A 2D radar knows that the target is somewhere in an upright fan: at which
azimuth, not how high.

- `north` and `level`: the fan is upright in the world. The azimuth is
  placed as above, and there is no `elevation_deg`.
- `sensor`: the fan leans with the platform, and a leaning fan has no single
  azimuth in the world: it depends on how high the target is. The plot is
  placed at the azimuth where the fan crosses the horizontal. There is still
  no `elevation_deg`.

That is exact for a target level with the radar. For one above, it is wrong
by up to:

| Target | Its elevation | Lean of 5° | Lean of 10° |
|---|---|---|---|
| 100 m up at 10 km | 0.6° | 0.05° | 0.10° |
| 300 m up at 3 km | 5.7° | 0.5° | 1.0° |
| 500 m up at 2 km | 14.5° | 1.3° | 2.6° |

This is the one place where placing assumes something about the target.
The error is not in the plot's `sigma`; §6 takes it up.

### Radial speed

A radar measures how fast the range changes, so its own motion is in the
value: from a platform moving at 15 m/s, a buoy ahead closes at 15 m/s.

- The placed `radial_speed_mps` is the measured one plus the radar's own
  speed along the line, from the pose's `velocity_ned_mps`. In the example
  above, with a velocity of 0.4, 6.1, 0.1 m/s, that is +4.5 m/s: −62.0 m/s
  becomes −57.5 m/s.
- No velocity in the pose: no `radial_speed_mps`; the rest is placed. A
  radar that does not move has a velocity of zero: the value is as sent.
- Without elevation the line is taken as horizontal. At 15 m/s that is
  wrong by 0.06 m/s for a target 5° up and by 0.5 m/s for one 15° up.

Not chosen:

- Not placing a 2D plot of frame `sensor`. Nothing would be assumed, but a
  2D radar on a ship would give fusion nothing, and for a low, far target
  the assumption costs 0.1°.
- Taking such a plot to lie in the radar's own plane. With a lean of 10° it
  is wrong by up to 0.9° for a target on the horizon, the one that matters.

Assumed, not checked:

- A radar of frame `north` or `level` has removed roll and pitch correctly.
  The server cannot check it.
- A radar of frame `level` counts from its own heading. One that counts from
  the platform's bow plus a fixed angle differs when its mount is turned and
  the platform leans: by 1.75° for a mount yaw of 90° with 10° of pitch and
  of roll. With a mount yaw of 0 there is no difference.

## 5. Placing a camera detection

One box gives one line of sight, without `range_m`: a camera measures no
distance. Its start is the camera's position at the message's `ts` (§3).
`score`, `cls` and `track_id` are carried as sent.

1. The box gives a point in the picture: its centre.
2. The point gives a direction from the camera's own axis, with the field
   of view. The tangent of the angle to the right is the tangent of half
   `hfov_deg`, times how far right of the middle the point is, as a part of
   half the width. Upwards the same, with `vfov_deg` and the height.
3. `tilt_deg`, then `pan_deg`, turn that direction into the camera's
   declared `frame`. It now has an azimuth and an elevation there, as a
   radar plot has.
4. From there it is placed as a radar plot of that `frame` (§4), with the
   pose of the camera's base.

- The field of view is the message's when it sends one, else the `hello`'s.
- A message without `pan_deg` and `tilt_deg` is not placed: nothing of it.
- Here too the angles are not added. In a picture of 1280 by 1024 with a
  field of view of 44.0° by 35.2°, the box `[1100, 200, 24, 18]` has its
  centre 472 pixels right of the middle and 303 above: 16.59° right and
  10.63° up. With a pan of 31.5° and a tilt of 4.0° its direction is 48.34°
  and 14.03°. Adding gives 48.09° and 14.63°: 0.6° too high, twelve times a
  camera's `sigma` of 0.05°.

The camera is taken as the simplest one. Assumed, not checked:

| What is assumed | What it costs when it is not so |
|---|---|
| straight lines stay straight in the picture: no lens distortion | a wide lens bends the edges: 2 % at 22° from the middle is 0.44° |
| the camera's axis goes through the middle of the picture | 10 pixels off is 0.36° in that picture, always the same way |
| `frame_size` covers the whole field of view | a cropped picture places every box wrong |
| the picture is upright in the declared `frame`: its rows lie in the frame's horizontal plane | a picture turned by 2° moves a box 20° from the middle by 0.7°, and one at the middle not at all |

- A pan and tilt head keeps the picture upright on its base: `sensor` is
  the right `frame` for it, also on a platform that rolls.
- A camera that steadies its axis and not its picture cannot say so: the
  protocol has no value for the picture's turn.

### Where a camera looked and saw nothing

A message without boxes gives no line of sight, and placing gives nothing
for it.

- Nothing is lost for later: the camera's axis and field of view can be
  placed the same way, from the same values, when fusion needs them.
- A radar cannot do the same: its coverage is not declared.

Not chosen:

- So many degrees for each pixel. Simpler, but wrong by up to 0.43° across
  a field of view of 44°; 0.04° across 20°.
- A value in the protocol for the picture's turn. No camera needs it yet.
- Giving out what each camera covered at each message. Fusion is not
  designed, and nothing uses it yet.

## 6. Uncertainty

Each value of a placed measurement has its 1σ under the same name in
`sigma`; the place has `position_m` and `alt_m`, as in a sensor pose. Each
is made of the parts below, combined as a root sum of squares:

| `sigma` | From the measurement | From the pose |
|---|---|---|
| `position_m`, `alt_m` | | the pose's |
| `azimuth_deg` | a plot's `azimuth_deg`; a camera's `pan_deg` and the box's width | `heading_deg`, for `level` and `sensor` |
| `elevation_deg` | a plot's `elevation_deg`; a camera's `tilt_deg` and the box's height | the larger of `pitch_deg` and `roll_deg`, for `sensor` |
| `range_m` | the plot's | |
| `radial_speed_mps` | the plot's | `velocity_mps` |

- The measurement's part is the plot's or the message's own `sigma` where
  it sends one, else the `hello`'s.
- A value sent without a `sigma` is taken as not sent. A plot without one
  for its elevation is placed as a plot without elevation (§4); without one
  for its azimuth it is not placed. A camera needs both of its own.
- The box: the target is taken to be anywhere in it, equally. Its 1σ is the
  angle the box's width covers, divided by √12, which is 0.29 of it; the
  same for its height.
- The place keeps its own `sigma` and is not turned into an angle: 1.5 m is
  0.03° at 3 km and 0.86° at 100 m, and only fusion knows the distance.

With the example values of `PROTOCOL.md`:

| Value | Measurement | Pose | Placed |
|---|---|---|---|
| radar azimuth | 0.5° | 0.1° | 0.51° |
| radar elevation | 1.5° | 0.02° | 1.50° |
| radar radial speed | 0.3 m/s | 0.05 m/s | 0.30 m/s |
| camera azimuth, box 24 pixels wide | 0.05° and 0.25° | 0.1° | 0.27° |
| the same, heading from a site file | 0.05° and 0.25° | 0.5° | 0.56° |

The pose adds next to nothing to a radar. A camera's own 0.05° is the
smallest part of its line.

`sigma` is of one measurement taken alone. The pose's part is shared by all
measurements of a sensor at that time: averaging 100 plots brings a radar's
0.5° down to 0.05°, and leaves the heading's 0.1°. Fusion must not count
that part as new each time; it can find it again from the sensor pose at
`ts`.

The 0.29 of a box is a starting value, and on the large side on purpose:
too large loses precision, too small makes fusion reject a true match.

### What `sigma` does not cover

Nothing is added for the errors below: no size is declared for them, and a
guess is not a measurement. Until one is, the remedy is a larger `sigma` in
the sensor's `hello`.

| Error | Size | Where |
|---|---|---|
| `mount` not as declared | 0.3° of yaw is 0.3° in every azimuth, always the same way | `SENSOR_POSE.md` §3 |
| a sensor's clock against its INS's | 50 ms is 0.6° on a platform rolling at 12°/s | §3 |
| the leaning fan of a 2D radar | up to 2.6° for a high, close target | §4 |
| the lens, the axis, a turned picture | some tenths of a degree at the picture's edge | §5 |
| a box cut by the picture's edge | up to half the box | §5 |
| the line bent by the air | 0.03° at 30 km | §2 |

Left out of the rules above, and small:

- On a leaning platform a plot's elevation error moves its azimuth: 1.5°
  moves it by 0.26° with a lean of 10°, so 0.51° should be 0.57°.
- A box's width counts for more in azimuth when the line points up: 4 %
  more at 15°, 15 % at 30°.
- The line's own direction error is not in the radial speed: at 15 m/s and
  0.5° it is 0.13 m/s.

Not chosen:

- Carrying every error through the turning exactly. It covers the leaning
  effects, but gives values whose errors depend on each other, which one 1σ
  for each value cannot say.
- A guessed size for the mount, the clock or the lens.

## 7. What viewers get

For each `radar_plots` message, and for each `detection` message with at
least one box, the server sends viewers one message with its lines of
sight, when the message has been placed or given up (§3):

    {"type": "placed", "ts": 1796967001.25, "source_id": "radar_1",
     "lines": [
       {"ts": 1796967001.12,
        "lat_deg": 12.345660, "lon_deg": -45.678890, "alt_m": 16.9,
        "azimuth_deg": 128.59, "elevation_deg": -2.30, "range_m": 3250.0,
        "radial_speed_mps": -57.5, "snr_db": 17.5,
        "sigma": {"position_m": 1.5, "alt_m": 2.5, "azimuth_deg": 0.91,
                  "elevation_deg": 1.5, "range_m": 5.0,
                  "radial_speed_mps": 0.3}}],
     "not_placed": {"pose": 2}}

- `ts` and `source_id` of the message are those of the sensor's message.
  Each line is a placed measurement of §1.
- `lines` may be empty: the radar looked and saw nothing, or nothing could
  be placed.
- `not_placed` counts the plots or boxes that gave no line, by reason. It
  is left out when there is none.

| Reason | Meaning | Where to look |
|---|---|---|
| `sensor` | the sensor did not declare or send what placing needs: a `hello`, its `frame`, a `sigma`, the field of view, pan and tilt | the sensor |
| `pose` | no pose at that time, or one without a value the `frame` needs | the INS or the site file |
| `late` | the INS did not pass that time within 0.5 s | the INS's link, the two clocks |

- A radar's `radar_plots` is no longer forwarded: `placed` takes its place,
  one message for one. A viewer's queue of 8 carries no more than before.
- A camera's `frame` and `detection` are forwarded as before: the boxes
  belong on the picture. `placed` comes besides them, for a map; a viewer
  pairs the two by `source_id` and `ts`.
- A `detection` without boxes gives no `placed` message: most pictures have
  no box, and the queue is short.
- A viewer that connects gets each radar's latest `placed` message where it
  got its latest `radar_plots`.
- The server logs a sensor's reason when it starts and when it ends, not at
  each message.
- A viewer still does not place anything itself (`SENSOR_POSE.md` §5).

Not chosen:

- Forwarding the raw `radar_plots` as well. Twice the messages, and a
  viewer that places them itself gives a second answer.
- One message for each line. A scan of 100 plots would push everything else
  out of a queue of 8.
- A message of its own for what was not placed, or a count once a second.
  The server would have to keep a tally; the count in `placed` says the
  same, and a fault that lasts is said again by the next message.
