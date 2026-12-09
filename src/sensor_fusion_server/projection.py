"""Pixel-to-world projection — STUB (placeholder values).

Position estimation is deprioritised for the current POC. This module
preserves the interface AND returns a correctly-shaped projection dict so
the full pipeline (detection -> projection -> map -> viewer) can be
demonstrated end to end. THE VALUES ARE DELIBERATELY FAKE: every detection
projects to null island (0, 0) with zeroed range/bearing. This is intended
to be visibly wrong so it is never mistaken for a working geolocation.

Replace with real geometry when position estimation is revisited. A working
pinhole + angular-size + ENU implementation exists in the original
python_c2_server/src/c2_server/projection.py to port from.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class CameraParams:
    """Camera pose + optics. Kept as a parameter (not read from global
    config) so a future moving-platform build can supply live pose without
    changing the projection interface."""
    lat: float
    lon: float
    alt_m: float
    heading_deg: float
    elevation_deg: float
    hfov_deg: float
    vfov_deg: float
    frame_width_px: int
    frame_height_px: int
    roll_deg: float = 0.0


@dataclass(frozen=True)
class TargetParams:
    expected_size_m: float
    size_basis: str = "max"


def project_detection(
    bbox: Tuple[float, float, float, float],
    cam: CameraParams,
    target: TargetParams,
) -> Optional[Dict[str, float]]:
    """STUB: returns fixed placeholder values (null island), NOT a real
    projection. Shape matches the real contract so downstream code and the
    map view work; values are deliberately meaningless. See module docstring.
    """
    return {
        "lat": 0.0,
        "lon": 0.0,
        "alt_m": 0.0,
        "range_m": 0.0,
        "bearing_deg": 0.0,
        "elevation_deg": 0.0,
        "ang_size_deg": 0.0,
    }