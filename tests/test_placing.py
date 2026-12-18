from math import atan, cos, degrees, hypot, radians, sqrt, tan

import pytest

from sensor_fusion_server.placing import (box_direction, box_sigma, line_sigma, radial_speed,
                                          world_direction)
from sensor_fusion_server.sensor_pose import SensorPose

# the radar of PLACING.md §4
POSE = SensorPose(source_id="radar_1", ts=10.0, origin="ins",
                  heading_deg=87.35, pitch_deg=-1.20, roll_deg=4.85,
                  velocity_ned_mps=(0.4, 6.1, 0.1),
                  sigma={"position_m": 1.5, "alt_m": 2.5, "heading_deg": 0.1,
                         "pitch_deg": 0.02, "roll_deg": 0.02, "velocity_mps": 0.05})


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


def test_radial_speed_has_the_sensors_own_motion_removed():
    assert radial_speed(-62.0, 128.59, -2.30, POSE) == pytest.approx(-57.5, abs=0.05)
    north = POSE.model_copy(update={"velocity_ned_mps": (15.0, 0.0, 0.0)})   # at 15 m/s
    assert radial_speed(-15.0, 0.0, 0.0, north) == pytest.approx(0.0)        # a buoy ahead
    assert radial_speed(15.0, 180.0, 0.0, north) == pytest.approx(0.0)       # a buoy astern
    assert radial_speed(0.0, 90.0, 0.0, north) == pytest.approx(0.0)         # a buoy abeam
    still = POSE.model_copy(update={"velocity_ned_mps": (0.0, 0.0, 0.0)})    # a site file sensor
    assert radial_speed(-62.0, 128.59, -2.30, still) == -62.0


def test_radial_speed_needs_a_velocity_and_takes_a_2d_line_as_horizontal():
    no_velocity = POSE.model_copy(update={"velocity_ned_mps": None})
    assert radial_speed(-62.0, 128.59, -2.30, no_velocity) is None
    sinking = POSE.model_copy(update={"velocity_ned_mps": (0.0, 0.0, 5.0)})
    assert radial_speed(-5.0, 0.0, -90.0, sinking) == pytest.approx(0.0)     # the sea bed below
    assert radial_speed(-62.0, 128.59, None, sinking) == -62.0


# the camera of PLACING.md §5: its picture, its field of view
SIZE, FOV = (1280, 1024), (44.0, 35.2)


def test_a_box_gives_a_direction_from_the_cameras_axis():
    def ahead(bbox):   # the camera looks along the forward axis of its frame
        return box_direction(bbox, SIZE, *FOV, 0.0, 0.0)
    assert ahead([628, 503, 24, 18]) == pytest.approx((0.0, 0.0))                # in the middle
    assert ahead([1100, 503, 24, 18]) == pytest.approx((16.59, 0.0), abs=0.005)  # 472 pixels right
    assert ahead([628, 200, 24, 18]) == pytest.approx((0.0, 10.63), abs=0.005)   # 303 pixels above
    assert ahead([1268, 503, 24, 18]) == pytest.approx((22.0, 0.0))              # on the right edge
    assert ahead([628, 1015, 24, 18]) == pytest.approx((0.0, -17.6))             # on the lower edge


def test_tilt_then_pan_turn_a_box_into_the_cameras_frame():
    assert box_direction([628, 503, 24, 18], SIZE, *FOV, 31.5, 4.0) == pytest.approx((31.5, 4.0))
    turned = box_direction([1100, 200, 24, 18], SIZE, *FOV, 31.5, 4.0)
    assert turned == pytest.approx((48.34, 14.03), abs=0.005)   # adding gives 48.09 and 14.63


# a radar's own sigma, as in PROTOCOL.md
RADAR = {"range_m": 5.0, "azimuth_deg": 0.5, "elevation_deg": 1.5, "radial_speed_mps": 0.3}


def test_sigma_is_the_measurements_and_the_poses_together():
    assert line_sigma("sensor", RADAR, POSE) == pytest.approx(
        {"position_m": 1.5, "alt_m": 2.5, "range_m": 5.0, "azimuth_deg": 0.51,
         "elevation_deg": 1.50, "radial_speed_mps": 0.30}, abs=0.005)
    level = line_sigma("level", RADAR, POSE)   # the radar has removed pitch and roll itself
    assert (level["azimuth_deg"], level["elevation_deg"]) == (pytest.approx(0.51, abs=0.005), 1.5)
    north = line_sigma("north", RADAR, POSE)   # and its heading
    assert (north["azimuth_deg"], north["elevation_deg"]) == (0.5, 1.5)


def test_a_value_has_a_sigma_only_if_each_part_has_one():
    assert "elevation_deg" not in line_sigma("sensor", {"azimuth_deg": 0.5}, POSE)   # a 2D radar
    place = {"position_m": 1.5, "alt_m": 2.5}
    aligning = POSE.model_copy(update={"sigma": place})   # an INS with its position only
    assert line_sigma("sensor", RADAR, aligning) == {**place, "range_m": 5.0}
    assert line_sigma("north", RADAR, aligning) == {
        **place, "range_m": 5.0, "azimuth_deg": 0.5, "elevation_deg": 1.5}


def test_a_box_adds_its_size_to_a_cameras_sigma():
    across, up = box_sigma([628, 503, 24, 18], SIZE, *FOV)   # in the middle: it covers 0.87 by 0.64
    assert (across, up) == pytest.approx((0.25, 0.18), abs=0.005)
    own = {"azimuth_deg": hypot(0.05, across)}   # with the 0.05 of its pan
    assert line_sigma("sensor", own, POSE)["azimuth_deg"] == pytest.approx(0.27, abs=0.005)
    site = POSE.model_copy(update={"sigma": {**POSE.sigma, "heading_deg": 0.5}})   # a site file's
    assert line_sigma("sensor", own, site)["azimuth_deg"] == pytest.approx(0.56, abs=0.005)
