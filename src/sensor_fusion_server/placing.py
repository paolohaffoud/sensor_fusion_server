"""Placing measurements in the world (PLACING.md)."""
from math import atan, atan2, cos, degrees, hypot, radians, sin, tan
from typing import Dict, Optional, Sequence, Tuple, Union

from .schemas import Detection, DetectionMessage, Plot, SensorInfo
from .sensor_pose import SensorPose, _rotation

BOX_SIGMA = 12 ** -0.5   # 0.29 of the angle a box covers: the target is anywhere in it, equally


def world_direction(frame: str, azimuth_deg: float, elevation_deg: Optional[float],
                    pose: SensorPose) -> Optional[Tuple[float, Optional[float]]]:
    """A direction of that frame, as azimuth from true North and elevation above
    the horizontal; None if the pose lacks what the frame needs (§4).
    Without an elevation: the azimuth where the sensor's upright fan crosses
    the horizontal, and no elevation."""
    turn = {"north": (0.0, 0.0, 0.0),   # heading, pitch, roll that the frame still has in it
            "level": (pose.heading_deg, 0.0, 0.0),
            "sensor": (pose.heading_deg, pose.pitch_deg, pose.roll_deg)}[frame]
    if None in turn:
        return None
    to_ned = _rotation(*turn)   # from the sensor's axes to north, east, down
    az = radians(azimuth_deg)
    if elevation_deg is None:   # the elevation at which the fan's line at az is horizontal
        el = atan((to_ned[2, 0] * cos(az) + to_ned[2, 1] * sin(az)) / to_ned[2, 2])
    else:
        el = radians(elevation_deg)
    along = [cos(el) * cos(az), cos(el) * sin(az), -sin(el)]   # forward, right, down
    north, east, down = to_ned @ along
    elevation = degrees(atan2(-down, hypot(north, east)))
    # % 360 twice: a hair west of North gives 360.0 the first time
    return degrees(atan2(east, north)) % 360 % 360, None if elevation_deg is None else elevation


def radial_speed(measured_mps: float, azimuth_deg: float, elevation_deg: Optional[float],
                 pose: SensorPose) -> Optional[float]:
    """The target's own speed along a line of the world, from the one its sensor
    measured: the sensor's speed along the line is added; None if the pose has
    no velocity (§4). Without an elevation the line is taken as horizontal."""
    if pose.velocity_ned_mps is None:
        return None
    az, el = radians(azimuth_deg), radians(elevation_deg or 0.0)
    north, east, down = pose.velocity_ned_mps
    return measured_mps + cos(el) * (north * cos(az) + east * sin(az)) - down * sin(el)


def box_direction(bbox: Sequence[float], frame_size: Sequence[int], hfov_deg: float,
                  vfov_deg: float, pan_deg: float, tilt_deg: float) -> Tuple[float, float]:
    """The direction of a box's centre in its camera's frame, as azimuth and
    elevation there (§5)."""
    left, top, w, h = bbox
    width, height = frame_size
    # tangents of the angles from the camera's axis: to the right, and upwards
    right = tan(radians(hfov_deg / 2)) * ((2 * left + w) / width - 1)
    up = tan(radians(vfov_deg / 2)) * (1 - (2 * top + h) / height)
    x, y, z = _rotation(pan_deg, tilt_deg, 0.0) @ [1.0, right, -up]   # tilted, then panned
    return degrees(atan2(y, x)), degrees(atan2(-z, hypot(x, y)))


def box_sigma(bbox: Sequence[float], frame_size: Sequence[int], hfov_deg: float,
              vfov_deg: float) -> Tuple[float, float]:
    """What a box's size adds to the sigma of its direction: across, and upwards (§6)."""
    def covers(fov_deg, low, size, full):   # the angle between two opposite edges of the box
        t = tan(radians(fov_deg / 2))
        return degrees(atan(t * (2 * (low + size) / full - 1)) - atan(t * (2 * low / full - 1)))
    left, top, w, h = bbox
    width, height = frame_size
    return (BOX_SIGMA * covers(hfov_deg, left, w, width),
            BOX_SIGMA * covers(vfov_deg, top, h, height))


def line_sigma(frame: str, own: Dict[str, float], pose: SensorPose) -> Dict[str, float]:
    """The sigma of a line of sight (§6). own is the measurement's part, under the
    line's value names; the pose's part is added as a root sum of squares. A
    value has a sigma only if each part of it has one."""
    from_pose = {"azimuth_deg": ["heading_deg"] if frame != "north" else [],
                 "elevation_deg": ["pitch_deg", "roll_deg"] if frame == "sensor" else [],
                 "range_m": [],
                 "radial_speed_mps": ["velocity_mps"]}
    sigma = {key: pose.sigma[key] for key in ("position_m", "alt_m") if key in pose.sigma}
    for name, keys in from_pose.items():
        if name in own and all(key in pose.sigma for key in keys):
            # of the pose's sigmas named, the largest
            sigma[name] = hypot(own[name], max((pose.sigma[key] for key in keys), default=0.0))
    return sigma


def _line(frame: str, sent: dict, own: Dict[str, float], pose: Optional[SensorPose],
          **carried) -> Union[dict, str]:
    """A line of sight (§1), or why there is none: "sensor" or "pose" (§7).
    sent is what was measured, in that frame, under the line's value names; own
    is its sigma; carried goes into the line as it is."""
    # a value sent without a sigma is taken as not sent
    sent = {name: sent.get(name) if name in own else None
            for name in ("azimuth_deg", "elevation_deg", "range_m", "radial_speed_mps")}
    if sent["azimuth_deg"] is None:
        return "sensor"
    if pose is None or None in (pose.lat_deg, pose.alt_m):   # no place to start from
        return "pose"
    direction = world_direction(frame, sent["azimuth_deg"], sent["elevation_deg"], pose)
    if direction is None:
        return "pose"
    azimuth, elevation = direction
    speed = sent["radial_speed_mps"]
    if speed is not None:
        speed = radial_speed(speed, azimuth, elevation, pose)
    values = {"azimuth_deg": azimuth, "elevation_deg": elevation, "range_m": sent["range_m"],
              "radial_speed_mps": speed}
    sigma = line_sigma(frame, {n: own[n] for n, v in values.items() if v is not None}, pose)
    line = {"ts": pose.ts, "lat_deg": pose.lat_deg, "lon_deg": pose.lon_deg, "alt_m": pose.alt_m,
            **{n: v for n, v in values.items() if n in sigma}, **carried, "sigma": sigma}
    return {name: v for name, v in line.items() if v is not None}


def place_plot(plot: Plot, info: Optional[SensorInfo],
               pose: Optional[SensorPose]) -> Union[dict, str]:
    """The line of sight of a radar's plot, or why it has none (§4). info is the
    radar's declaration, pose its pose at the plot's time."""
    if info is None or info.frame is None:
        return "sensor"
    sent = plot.model_dump(include={"azimuth_deg", "elevation_deg", "range_m", "radial_speed_mps"})
    own = {**(info.sigma or {}), **(plot.sigma or {})}   # the plot's sigma overrides the hello's
    return _line(info.frame, sent, own, pose, snr_db=plot.snr_db)


def place_box(box: Detection, msg: DetectionMessage, info: Optional[SensorInfo],
              pose: Optional[SensorPose]) -> Union[dict, str]:
    """The line of sight of one box of a camera's message, or why it has none (§5)."""
    if info is None or info.frame is None or None in (msg.pan_deg, msg.tilt_deg):
        return "sensor"
    fov = [declared if sent is None else sent   # the message's field of view, else the hello's
           for sent, declared in ((msg.hfov_deg, info.hfov_deg), (msg.vfov_deg, info.vfov_deg))]
    own = {**(info.sigma or {}), **(msg.sigma or {})}
    if not (all(v and v > 0 for v in (*fov, *msg.frame_size))
            and {"pan_deg", "tilt_deg"} <= own.keys()):
        return "sensor"
    azimuth, elevation = box_direction(box.bbox, msg.frame_size, *fov, msg.pan_deg, msg.tilt_deg)
    across, up = box_sigma(box.bbox, msg.frame_size, *fov)
    own = {"azimuth_deg": hypot(own["pan_deg"], across),   # pan or tilt, and the box's size
           "elevation_deg": hypot(own["tilt_deg"], up)}
    return _line(info.frame, {"azimuth_deg": azimuth, "elevation_deg": elevation}, own, pose,
                 score=box.score, cls=box.cls, track_id=box.track_id)
