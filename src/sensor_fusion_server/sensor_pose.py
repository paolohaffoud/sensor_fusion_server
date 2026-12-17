"""The pose of a sensor at a time (SENSOR_POSE.md)."""
from __future__ import annotations

import time
from bisect import bisect_left
from math import asin, atan2, cos, degrees, hypot, radians, sin, sqrt
from pathlib import Path
from typing import Dict, Literal, Optional, Sequence, Tuple

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator

from .schemas import Mount, PoseMessage, Sigma
from .state import StateStore
from .wire import loads

MAX_GAP_S = 0.2   # no pose across a longer hole in an INS's messages
EARTH_A, EARTH_E2 = 6378137.0, 0.00669437999014   # WGS84: equatorial radius in m, eccentricity squared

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


def _around(poses: Sequence[PoseMessage], t: float) -> Optional[Tuple[PoseMessage, PoseMessage]]:
    """The two messages of an INS around time t, if they give a pose at t (§2)."""
    if not poses or t <= poses[0].ts:
        return None
    if t > poses[-1].ts:
        raise NotYet
    i = bisect_left(poses, t, key=lambda p: p.ts)   # first message at or after t
    a, b = poses[i - 1], poses[i]
    return (a, b) if b.ts - a.ts <= MAX_GAP_S else None


def ins_pose_at(poses: Sequence[PoseMessage], hello_sigma: Optional[Sigma],
                t: float) -> Optional[SensorPose]:
    """The pose of an INS at time t, from its messages in time order (§2)."""
    around = _around(poses, t)
    if around is None:
        return None
    a, b = around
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


def _rotation(yaw_deg: float, pitch_deg: float, roll_deg: float) -> np.ndarray:
    """Takes a vector from axes that were yawed, then pitched, then rolled, to
    the axes they started from. Axes are forward, right, down."""
    y, p, r = np.radians((yaw_deg, pitch_deg, roll_deg))
    yaw = [[cos(y), -sin(y), 0], [sin(y), cos(y), 0], [0, 0, 1]]
    pitch = [[cos(p), 0, sin(p)], [0, 1, 0], [-sin(p), 0, cos(p)]]
    roll = [[1, 0, 0], [0, cos(r), -sin(r)], [0, sin(r), cos(r)]]
    return np.array(yaw) @ pitch @ roll


def riding_pose(source_id: str, mount: Optional[Mount], poses: Sequence[PoseMessage],
                hello_sigma: Optional[Sigma], t: float) -> Optional[SensorPose]:
    """The pose at time t of a sensor, from its mount and its INS (§3).
    poses and hello_sigma are the INS's, as for ins_pose_at."""
    if mount is None:
        return None
    ins = ins_pose_at(poses, hello_sigma, t)
    if ins is None:
        return None
    values, sigma = {}, {}
    offset = np.array(mount.offset_m)
    north = east = down = added = 0.0   # the offset, turned; what it adds to sigma
    angles = (ins.heading_deg, ins.pitch_deg, ins.roll_deg)
    if None not in angles:
        to_ned = _rotation(*angles)   # from the INS's axes to north, east, down
        axes = to_ned @ _rotation(mount.yaw_deg, mount.pitch_deg, mount.roll_deg)   # from the sensor's
        values.update(heading_deg=degrees(atan2(axes[1, 0], axes[0, 0])) % 360,
                      pitch_deg=-degrees(asin(max(-1.0, min(1.0, axes[2, 0])))),
                      roll_deg=degrees(atan2(axes[2, 1], axes[2, 2])))
        tilt = max(ins.sigma["pitch_deg"], ins.sigma["roll_deg"])
        sigma.update(heading_deg=ins.sigma["heading_deg"], pitch_deg=tilt, roll_deg=tilt)
        north, east, down = (to_ned @ offset).tolist()
        added = hypot(*mount.offset_m) * radians(max(tilt, ins.sigma["heading_deg"]))
    if None not in angles or not offset.any():   # else the offset cannot be turned
        if ins.lat_deg is not None:
            lat = radians(ins.lat_deg)
            s = 1 - EARTH_E2 * sin(lat) ** 2   # metres to radians on the ellipsoid
            lon = ins.lon_deg + degrees(east * sqrt(s) / (EARTH_A * cos(lat)))
            values.update(lat_deg=ins.lat_deg + degrees(north * s ** 1.5 / (EARTH_A * (1 - EARTH_E2))),
                          lon_deg=(lon + 180) % 360 - 180)
            sigma["position_m"] = hypot(ins.sigma["position_m"], added)
        if ins.alt_m is not None:
            values["alt_m"] = ins.alt_m - down
            sigma["alt_m"] = hypot(ins.sigma["alt_m"], added)
        if ins.velocity_ned_mps is not None:
            velocity = np.array(ins.velocity_ned_mps)
            if offset.any():   # the offset's own motion, between the two messages around t
                a, b = _around(poses, t)
                turn = (_rotation(b.heading_deg, b.pitch_deg, b.roll_deg)
                        - _rotation(a.heading_deg, a.pitch_deg, a.roll_deg))
                velocity += turn @ offset / (b.ts - a.ts)
            values["velocity_ned_mps"] = tuple(velocity.tolist())
            sigma["velocity_mps"] = ins.sigma["velocity_mps"]
    return SensorPose(source_id=source_id, ts=ins.ts, sigma=sigma, origin="ins", **values)


class SiteEntry(BaseModel):
    """The pose of a sensor that does not move, as surveyed (§4)."""
    model_config = ConfigDict(extra="forbid")
    lat_deg:     Optional[float] = Field(default=None, ge=-90, le=90)
    lon_deg:     Optional[float] = Field(default=None, ge=-180, le=180)
    alt_m:       Optional[float] = None
    heading_deg: Optional[float] = None
    pitch_deg:   Optional[float] = None
    roll_deg:    Optional[float] = None
    sigma:       Sigma = {}

    @model_validator(mode="after")
    def _complete(self):
        if (self.lat_deg is None) != (self.lon_deg is None):
            raise ValueError("lat_deg and lon_deg only come together")
        # an entry has no velocity, so never its key
        given = sorted(key for key, names in VALUES.items()
                       if getattr(self, names[0], None) is not None)
        if sorted(self.sigma) != given:
            raise ValueError(f"sigma must have the keys {given} and no other")
        return self


def _no_repeat(pairs):
    """A JSON object as a dict; a name given twice is a fault, not the last one winning."""
    names = [name for name, _ in pairs]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise ValueError(f"given twice: {twice}")
    return dict(pairs)


class SiteFileError(ValueError):
    """A fault in the site file, written for the operator: no traceback is needed."""


def read_site(path: Path) -> Dict[str, SiteEntry]:
    """The entries of the site file, by source_id (§4). Any fault raises SiteFileError."""
    try:
        data = loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_repeat)
        return TypeAdapter(Dict[str, SiteEntry]).validate_python(data)
    except ValidationError as exc:   # name the entry and the field, not the value
        fault = "; ".join(": ".join(map(str, (*e["loc"], e["msg"]))) for e in exc.errors())
    except OSError as exc:
        fault = exc.strerror   # the reason alone: str(exc) names the path again
    except ValueError as exc:
        fault = str(exc)
    raise SiteFileError(f"site file {path}: {fault}")


def pose_at(store: StateStore, site: Dict[str, SiteEntry], source_id: str,
            t: float) -> Optional[SensorPose]:
    """The pose of any sensor at time t; None if it has none (§2 to §4)."""
    state = store.get(source_id)
    info = state.info if state else None
    if info and info.pose_source:   # rides with an INS: a site entry is not used
        ins = store.get(info.pose_source)
        if ins is None:   # that INS has not been heard from
            return None
        return riding_pose(source_id, info.mount, ins.poses,
                           ins.info.sigma if ins.info else None, t)
    if source_id in site:   # does not move: the entry, and a velocity of zero known exactly
        entry = site[source_id]
        return SensorPose(source_id=source_id, ts=t, origin="site",
                          velocity_ned_mps=(0.0, 0.0, 0.0),
                          sigma={**entry.sigma, "velocity_mps": 0.0},
                          **entry.model_dump(exclude={"sigma"}))
    if state is None:   # never heard from
        return None
    return ins_pose_at(state.poses, info.sigma if info else None, t)   # an INS; else no messages, None


def sensor_poses(store: StateStore, site: Dict[str, SiteEntry], now: float) -> dict:
    """The message for viewers: every sensor known, with its pose if it has one (§5)."""
    sensors = []
    for source_id in dict.fromkeys([*(s.source_id for s in store.all_sources()), *site]):
        state = store.get(source_id)
        info = state.info if state else None
        ins = store.get(info.pose_source) if info and info.pose_source else state
        # with an INS that has sent poses: at its newest message, where nothing is "not yet"
        pose = pose_at(store, site, source_id, ins.poses[-1].ts if ins and ins.poses else now)
        entry = {"source_id": source_id}
        if pose and pose.sigma:   # a value has a sigma: no sigma, no value, not placed
            age = time.monotonic() - ins.pose_seen if pose.origin == "ins" else 0.0
            entry = {**pose.model_dump(exclude_none=True), "age_s": age}
        sensors.append(entry)
    return {"type": "sensor_poses", "ts": now, "sensors": sensors}
