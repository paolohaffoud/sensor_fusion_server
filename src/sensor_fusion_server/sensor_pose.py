"""The pose of a sensor at a time (SENSOR_POSE.md)."""
from __future__ import annotations

from bisect import bisect_left
from typing import Dict, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel

from .schemas import PoseMessage, Sigma

MAX_GAP_S = 0.2   # no pose across a longer hole in an INS's messages

# each sigma key, and the values it is the uncertainty of
VALUES = {"position_m": ("lat_deg", "lon_deg"), "alt_m": ("alt_m",),
          "heading_deg": ("heading_deg",), "pitch_deg": ("pitch_deg",),
          "roll_deg": ("roll_deg",), "velocity_mps": ("velocity_ned_mps",)}


class SensorPose(BaseModel):
    """Where a sensor is and how it is oriented at one time (§1).
    A value that is not known is None."""
    source_id:        str
    ts:               float
    lat_deg:          Optional[float] = None
    lon_deg:          Optional[float] = None
    alt_m:            Optional[float] = None
    heading_deg:      Optional[float] = None
    pitch_deg:        Optional[float] = None
    roll_deg:         Optional[float] = None
    velocity_ned_mps: Optional[Tuple[float, float, float]] = None
    sigma:            Dict[str, float] = {}
    origin:           Literal["ins", "site"]


class NotYet(Exception):
    """The INS has not passed the time asked for: ask again later."""


def _arc(a: float, b: float, w: float) -> float:
    """From angle a towards angle b along the shorter arc, in [-180, 180)."""
    x = a + w * ((b - a + 180) % 360 - 180)
    return (x + 180) % 360 - 180


def ins_pose_at(poses: Sequence[PoseMessage], hello_sigma: Optional[Sigma],
                t: float) -> Optional[SensorPose]:
    """The pose of an INS at time t, from its messages in time order (§2)."""
    if not poses or t <= poses[0].ts:
        return None
    if t > poses[-1].ts:
        raise NotYet
    i = bisect_left(poses, t, key=lambda p: p.ts)   # first message at or after t
    a, b = poses[i - 1], poses[i]
    if b.ts - a.ts > MAX_GAP_S:
        return None
    w = (t - a.ts) / (b.ts - a.ts)
    # a message's sigma overrides the hello's, key by key
    sa, sb = ({**(hello_sigma or {}), **(p.sigma or {})} for p in (a, b))
    values, sigma = {}, {}
    for key, names in VALUES.items():
        if key not in sa or key not in sb or any(
                getattr(p, n) is None for p in (a, b) for n in names):
            continue   # not in both messages, or cannot be weighted
        sigma[key] = max(sa[key], sb[key])
        for n in names:
            x, y = getattr(a, n), getattr(b, n)
            if n.endswith("_deg"):
                values[n] = _arc(x, y, w)
            elif n == "alt_m":
                values[n] = x + w * (y - x)
            else:   # velocity
                values[n] = tuple(u + w * (v - u) for u, v in zip(x, y))
    if "heading_deg" in values:
        values["heading_deg"] %= 360
    return SensorPose(source_id=a.source_id, ts=t, sigma=sigma, origin="ins", **values)
