import json
import math
import time
from collections import deque
from pathlib import Path

import pytest

from sensor_fusion_server.__main__ import main
from sensor_fusion_server.app import create_app
from sensor_fusion_server.config import Settings
from sensor_fusion_server.schemas import Mount, PoseMessage, SensorInfo
from sensor_fusion_server.sensor_pose import (NotYet, SiteEntry, ins_pose_at, pose_at,
                                              read_site, riding_pose, sensor_poses)
from sensor_fusion_server.state import StateStore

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


def riding(mount, **ins):
    """The pose of a sensor on an INS that is on the equator, level, heading and
    going North, unless told otherwise."""
    ins = {"lat_deg": 0.0, "lon_deg": -45.0, "alt_m": 10.0, "heading_deg": 0.0,
           "pitch_deg": 0.0, "roll_deg": 0.0, "velocity_ned_mps": (6.0, 0.0, 0.0), **ins}
    return riding_pose("radar_1", Mount(**mount), [msg(10.0, **ins), msg(10.125, **ins)],
                       SIGMA, 10.0625)


def test_zero_mount_gives_the_pose_of_the_ins():
    pose = riding({}, heading_deg=87.0, pitch_deg=-1.2, roll_deg=4.9)
    assert (pose.source_id, pose.ts, pose.origin) == ("radar_1", 10.0625, "ins")
    assert (pose.lat_deg, pose.lon_deg, pose.alt_m) == (0.0, -45.0, 10.0)
    assert (pose.heading_deg, pose.pitch_deg, pose.roll_deg) == pytest.approx((87.0, -1.2, 4.9))
    assert pose.velocity_ned_mps == (6.0, 0.0, 0.0)
    assert pose.sigma == SIGMA


def test_offset_is_turned_by_the_ins():
    # on the equator a degree is 111 319.5 m eastwards and 110 574.3 m northwards
    pose = riding({"offset_m": [100.0, 50.0, 0.0]}, heading_deg=90.0)
    assert (pose.lon_deg + 45.0) * 111319.5 == pytest.approx(100.0, abs=0.001)   # forward is east
    assert pose.lat_deg * 110574.3 == pytest.approx(-50.0, abs=0.001)            # right is south
    pose = riding({"offset_m": [0.0, 0.0, -4.5]}, roll_deg=90.0)   # a mast, right side fully down
    assert (pose.lon_deg + 45.0) * 111319.5 == pytest.approx(4.5, abs=0.001)     # its top is to the right
    assert pose.alt_m == pytest.approx(10.0)                                     # and no higher


def test_mount_yaw_turns_roll_into_pitch():
    # a sensor looking to the right of a platform whose right side is down looks down
    pose = riding({"yaw_deg": 90.0}, roll_deg=10.0)
    assert (pose.heading_deg, pose.pitch_deg, pose.roll_deg) == pytest.approx((90.0, -10.0, 0.0), abs=1e-9)


def test_sigma_of_a_sensor_on_an_ins():
    wide = {**SIGMA, "heading_deg": 2.0, "roll_deg": 0.05}
    sigma = riding({"offset_m": [3.0, 0.0, -4.0]}, sigma=wide).sigma   # 5 m from the INS
    added = 5.0 * math.radians(2.0)                                    # 0.17 m
    assert sigma["position_m"] == pytest.approx(math.hypot(1.5, added))
    assert sigma["alt_m"] == pytest.approx(math.hypot(2.5, added))
    assert (sigma["heading_deg"], sigma["pitch_deg"], sigma["roll_deg"]) == (2.0, 0.05, 0.05)


def test_velocity_includes_the_motion_of_the_offset():
    # a mast of 4.5 m on an INS rolling at 12 deg/s: its top goes to the right at 0.94 m/s
    a = msg(10.0, heading_deg=0.0, pitch_deg=0.0, roll_deg=-0.75, velocity_ned_mps=(6.0, 0.0, 0.0))
    b = a.model_copy(update={"ts": 10.125, "roll_deg": 0.75})
    pose = riding_pose("radar_1", Mount(offset_m=(0.0, 0.0, -4.5)), [a, b], SIGMA, 10.0625)
    assert pose.velocity_ned_mps == pytest.approx((6.0, 0.94, 0.0), abs=0.01)
    assert pose.sigma["velocity_mps"] == 0.05


def test_value_whose_needs_are_not_met_is_left_out():
    pose = riding({}, pitch_deg=None)                             # no offset: position and velocity stand
    assert pose.lat_deg == 0.0 and pose.velocity_ned_mps == (6.0, 0.0, 0.0)
    assert pose.heading_deg is None and "heading_deg" not in pose.sigma
    pose = riding({"offset_m": [2.0, 0.0, -4.5]}, pitch_deg=None)   # the offset cannot be turned
    assert pose.lat_deg is None and pose.alt_m is None and pose.velocity_ned_mps is None
    assert pose.sigma == {}
    assert riding({}, velocity_ned_mps=None).velocity_ned_mps is None   # no velocity of the INS


def test_no_mount_or_no_pose_of_the_ins_gives_no_pose():
    assert riding_pose("radar_1", None, [A, B], SIGMA, 10.0625) is None
    assert riding_pose("radar_1", Mount(), [A, B], SIGMA, 9.9) is None
    with pytest.raises(NotYet):
        riding_pose("radar_1", Mount(), [A, B], SIGMA, 10.2)


ENTRY = {"lat_deg": 12.345, "lon_deg": -45.678, "alt_m": 31.0, "heading_deg": 140.0,
         "sigma": {"position_m": 0.5, "alt_m": 0.5, "heading_deg": 0.5}}
NO_LON = {k: v for k, v in ENTRY.items() if k != "lon_deg"}


def site_file(tmp_path, content):
    path = tmp_path / "site.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def test_site_file_is_read(tmp_path):
    entry = read_site(site_file(tmp_path, {"cam_a": ENTRY}))["cam_a"]
    assert (entry.lat_deg, entry.heading_deg, entry.pitch_deg) == (12.345, 140.0, None)
    assert entry.sigma["heading_deg"] == 0.5
    assert "cam_a" in read_site(Path(__file__).parent.parent / "site.example.json")


@pytest.mark.parametrize("content, fault", [
    ("{", "Expecting"),                                                  # not JSON
    ('{"cam_a": {"alt_m": NaN, "sigma": {"alt_m": 0.5}}}', "NaN is not a number"),
    ('{"cam_a": {}, "cam_a": {}}', "given twice"),
    ({"cam_a": {**ENTRY, "headin_deg": 140.0}}, "cam_a: headin_deg"),    # unknown field
    ({"cam_a": {**ENTRY, "roll_deg": 0.0}}, "cam_a: .*sigma must have"),   # a value without its sigma
    ({"cam_a": NO_LON}, "cam_a: .*only come together"),
])
def test_site_file_with_a_fault_is_refused(tmp_path, content, fault):
    with pytest.raises(ValueError, match=fault):
        read_site(site_file(tmp_path, content))


def test_server_reads_the_site_file_at_start(tmp_path):
    assert create_app(Settings()).state.site == {}                       # not set: no site file
    path = site_file(tmp_path, {"cam_a": ENTRY})
    assert create_app(Settings(site_file=path)).state.site["cam_a"].alt_m == 31.0
    with pytest.raises(ValueError, match="site file"):
        create_app(Settings(site_file=tmp_path / "missing.json"))        # a fault stops the start


def test_site_file_fault_ends_the_start_in_one_line(tmp_path, monkeypatch):
    monkeypatch.setenv("C2_SITE_FILE", str(tmp_path / "missing.json"))
    with pytest.raises(SystemExit, match="site file .*missing.json: No such file or directory$"):
        main()


SITE = {"cam_a": SiteEntry(**ENTRY)}
MAST = Mount(offset_m=(0.0, 0.0, -4.5))


def heard():
    """A store that has heard from an INS and from a radar that rides with it."""
    store = StateStore()
    ins = store.register("ins_1", SensorInfo(sigma=SIGMA))
    ins.poses.extend([A, B])
    ins.pose_seen = time.monotonic() - 30   # its newest message arrived 30 s ago
    store.register("radar_1", SensorInfo(pose_source="ins_1", mount=MAST))
    return store


def test_pose_of_any_sensor():
    store = heard()
    assert pose_at(store, SITE, "ins_1", 10.0625) == ins_pose_at([A, B], SIGMA, 10.0625)
    assert pose_at(store, SITE, "radar_1", 10.0625) == riding_pose("radar_1", MAST, [A, B], SIGMA, 10.0625)
    with pytest.raises(NotYet):
        pose_at(store, SITE, "radar_1", 10.2)
    cam = pose_at(store, SITE, "cam_a", 5.0)                 # never heard from: the site file is enough
    assert (cam.ts, cam.origin, cam.lat_deg, cam.heading_deg, cam.pitch_deg) == (5.0, "site", 12.345, 140.0, None)
    assert cam.velocity_ned_mps == (0.0, 0.0, 0.0)           # does not move
    assert cam.sigma == {**ENTRY["sigma"], "velocity_mps": 0.0}


def test_sensor_without_a_pose():
    store = heard()
    store.register("cam_b", SensorInfo(kind="ir_camera"))                    # no INS, no site entry
    store.register("radar_2", SensorInfo(pose_source="ins_9", mount=MAST))   # its INS never heard from
    for source_id in ("cam_b", "radar_2", "nobody"):
        assert pose_at(store, SITE, source_id, 10.0625) is None


def test_site_entry_of_a_sensor_on_an_ins_is_not_used():
    site = {"radar_1": SiteEntry(**ENTRY)}
    assert pose_at(heard(), site, "radar_1", 10.0625).origin == "ins"
    store = StateStore()                                     # the same radar, its INS not heard from
    store.register("radar_1", SensorInfo(pose_source="ins_1", mount=MAST))
    assert pose_at(store, site, "radar_1", 10.0625) is None


def test_viewers_are_told_of_every_sensor_known():
    store = heard()
    store.register("cam_b", SensorInfo(kind="ir_camera"))    # heard from, no pose
    message = sensor_poses(store, SITE, 1000.0)
    assert (message["type"], message["ts"]) == ("sensor_poses", 1000.0)
    ins, radar, cam_b, cam_a = message["sensors"]            # as heard from, then the site file's
    assert cam_b == {"source_id": "cam_b"}
    assert (ins["ts"], radar["ts"], cam_a["ts"]) == (10.125, 10.125, 1000.0)   # the INS's newest; now
    assert ins["roll_deg"] == 4.0 and radar["alt_m"] == pytest.approx(12.0 + 4.5, abs=0.02)
    assert 30 <= ins["age_s"] <= radar["age_s"] < 31         # a silent INS keeps its pose, growing older
    assert (cam_a["origin"], cam_a["age_s"]) == ("site", 0.0) and "pitch_deg" not in cam_a
    assert json.loads(json.dumps(message)) == {**message, "sensors": [
        {**s, "velocity_ned_mps": list(s["velocity_ned_mps"])} if "ts" in s else s
        for s in message["sensors"]]}


def test_pose_without_a_value_is_listed_as_no_pose():
    store = heard()
    store.get("ins_1").info = None                           # no hello: no sigma, so no value
    assert sensor_poses(store, {}, 1000.0)["sensors"] == [{"source_id": "ins_1"}, {"source_id": "radar_1"}]
