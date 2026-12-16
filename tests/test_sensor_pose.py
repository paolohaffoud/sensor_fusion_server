from collections import deque

import pytest

from sensor_fusion_server.schemas import PoseMessage
from sensor_fusion_server.sensor_pose import NotYet, ins_pose_at

SIGMA = {"position_m": 1.5, "alt_m": 2.5, "heading_deg": 0.1,
         "pitch_deg": 0.02, "roll_deg": 0.02, "velocity_mps": 0.05}


def msg(ts, **values):
    return PoseMessage(type="pose", source_id="ins_1", ts=ts, **values)


# two messages 0.125 s apart; every test asks for the middle, 10.0625
A = msg(10.0, lat_deg=12.0, lon_deg=-45.0, alt_m=10.0, heading_deg=80.0,
        pitch_deg=0.0, roll_deg=-4.0, velocity_ned_mps=(0.0, 6.0, 0.0))
B = msg(10.125, lat_deg=12.002, lon_deg=-45.002, alt_m=12.0, heading_deg=90.0,
        pitch_deg=0.0, roll_deg=4.0, velocity_ned_mps=(2.0, 6.0, 0.0),
        sigma={"heading_deg": 0.3})


def test_pose_between_two_messages():
    pose = ins_pose_at(deque([A, B]), SIGMA, 10.0625)
    assert (pose.source_id, pose.ts, pose.origin) == ("ins_1", 10.0625, "ins")
    assert pose.lat_deg == pytest.approx(12.001)
    assert pose.lon_deg == pytest.approx(-45.001)
    assert (pose.alt_m, pose.heading_deg, pose.roll_deg) == (11.0, 85.0, 0.0)
    assert pose.velocity_ned_mps == (1.0, 6.0, 0.0)
    assert pose.sigma == {**SIGMA, "heading_deg": 0.3}   # the larger of the two


def test_angles_take_the_shorter_arc():
    a = msg(10.0, heading_deg=359.0, lat_deg=0.0, lon_deg=179.999)
    b = msg(10.125, heading_deg=1.0, lat_deg=0.0, lon_deg=-179.999)
    pose = ins_pose_at([a, b], SIGMA, 10.0625)
    assert pose.heading_deg == 0.0                    # across North, not 180
    assert abs(pose.lon_deg) == pytest.approx(180)    # across the date line, not 0


def test_value_missing_in_one_message_is_left_out():
    b = B.model_copy(update={"heading_deg": None})
    pose = ins_pose_at([A, b], SIGMA, 10.0625)
    assert pose.heading_deg is None and "heading_deg" not in pose.sigma
    assert pose.roll_deg == 0.0                       # the others are still given


def test_value_without_sigma_is_left_out():
    pose = ins_pose_at([A, B], {"roll_deg": 0.02}, 10.0625)
    assert pose.roll_deg == 0.0
    assert pose.lat_deg is None and pose.alt_m is None
    assert pose.heading_deg is None                   # a sigma in B only


def test_no_pose():
    with pytest.raises(NotYet):
        ins_pose_at([A, B], SIGMA, 10.2)                    # after the newest
    assert ins_pose_at([A, B], SIGMA, 9.9) is None          # before the oldest
    late = msg(10.5, roll_deg=0.0)
    assert ins_pose_at([A, late], SIGMA, 10.2) is None      # a hole of 0.5 s
    assert ins_pose_at([], SIGMA, 10.0) is None             # no message at all
