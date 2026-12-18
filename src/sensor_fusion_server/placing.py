"""Placing measurements in the world (PLACING.md)."""
from math import atan2, cos, degrees, hypot, radians, sin
from typing import Optional, Tuple

from .sensor_pose import SensorPose, _rotation


def world_direction(frame: str, azimuth_deg: float, elevation_deg: float,
                    pose: SensorPose) -> Optional[Tuple[float, float]]:
    """A direction of that frame, as azimuth from true North and elevation above
    the horizontal; None if the pose lacks what the frame needs (§4)."""
    turn = {"north": (0.0, 0.0, 0.0),   # heading, pitch, roll that the frame still has in it
            "level": (pose.heading_deg, 0.0, 0.0),
            "sensor": (pose.heading_deg, pose.pitch_deg, pose.roll_deg)}[frame]
    if None in turn:
        return None
    az, el = radians(azimuth_deg), radians(elevation_deg)
    along = [cos(el) * cos(az), cos(el) * sin(az), -sin(el)]   # forward, right, down
    north, east, down = _rotation(*turn) @ along
    # % 360 twice: a hair west of North gives 360.0 the first time
    return degrees(atan2(east, north)) % 360 % 360, degrees(atan2(-down, hypot(north, east)))
