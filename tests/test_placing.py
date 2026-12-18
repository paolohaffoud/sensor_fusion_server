from math import atan, cos, degrees, radians, sqrt, tan

import pytest

from sensor_fusion_server.placing import world_direction
from sensor_fusion_server.sensor_pose import SensorPose

# the radar of PLACING.md §4
POSE = SensorPose(source_id="radar_1", ts=10.0, origin="ins",
                  heading_deg=87.35, pitch_deg=-1.20, roll_deg=4.85)


def test_a_direction_is_turned_as_its_frame_says():
    assert world_direction("north", 41.2, 1.8, POSE) == pytest.approx((41.2, 1.8))
    assert world_direction("level", 41.2, 1.8, POSE) == pytest.approx((128.55, 1.8))   # added
    assert world_direction("sensor", 41.2, 1.8, POSE) == pytest.approx((128.59, -2.30), abs=0.005)


def test_azimuth_is_from_0_up_to_360():
    assert world_direction("north", -60.0, 0.0, POSE) == pytest.approx((300.0, 0.0))
    assert world_direction("level", 300.0, 0.0, POSE) == pytest.approx((27.35, 0.0))
    assert world_direction("north", -1e-15, 0.0, POSE)[0] == 0.0   # not 360.0


def test_a_pose_without_what_the_frame_needs_gives_no_direction():
    aligning = POSE.model_copy(update={"heading_deg": None})   # an INS that is still aligning
    assert world_direction("north", 41.2, 1.8, aligning) == pytest.approx((41.2, 1.8))
    assert world_direction("level", 41.2, 1.8, aligning) is None
    assert world_direction("sensor", 41.2, 1.8, aligning) is None
    assert world_direction("sensor", 41.2, 1.8, POSE.model_copy(update={"roll_deg": None})) is None
    assert world_direction("level", 41.2, 1.8, POSE.model_copy(update={"roll_deg": None}))


def test_a_plot_without_elevation_is_placed_without_one():
    assert world_direction("north", 41.2, None, POSE) == (pytest.approx(41.2), None)
    assert world_direction("level", 41.2, None, POSE) == (pytest.approx(128.55), None)
    upright = POSE.model_copy(update={"pitch_deg": 0.0, "roll_deg": 0.0})
    assert world_direction("sensor", 41.2, None, upright) == (pytest.approx(128.55), None)


def test_a_leaning_fan_is_placed_where_it_crosses_the_horizontal():
    rolled = POSE.model_copy(update={"heading_deg": 0.0, "pitch_deg": 0.0, "roll_deg": 10.0})
    azimuth, elevation = world_direction("sensor", 45.0, None, rolled)
    assert elevation is None
    assert azimuth == pytest.approx(degrees(atan(1 / cos(radians(10)))))   # 45.44, by hand
    # a target on the horizon in that fan, sent with its elevation, is placed the same
    seen = degrees(atan(tan(radians(10)) / sqrt(2)))                       # 7.11
    assert world_direction("sensor", 45.0, seen, rolled) == pytest.approx((azimuth, 0.0))
    upside_down = rolled.model_copy(update={"roll_deg": 180.0})   # its right is to the left
    assert world_direction("sensor", 45.0, None, upside_down) == (pytest.approx(315.0), None)
