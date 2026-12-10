from sensor_fusion_server.state import StateStore
from sensor_fusion_server.schemas import SensorInfo
import logging

def test_register_creates_state():
    store = StateStore()
    state = store.register("cam_fwd")
    assert state.source_id == "cam_fwd"
    assert store.get("cam_fwd") is state   # same object back

def test_register_attaches_info():
    new_info = SensorInfo(kind="ir_camera", hardware_model="atr_1280hd")
    store = StateStore()
    state =  store.register("cam_fwd", new_info)
    assert state.info.kind           == "ir_camera"
    assert state.info.hardware_model == "atr_1280hd"

def test_register_preserves_existing_state():
    store = StateStore()
    store.register("cam")
    store.get("cam").latest_frame = b"frame-bytes"
    store.register("cam")                      # register again
    assert store.get("cam").latest_frame == b"frame-bytes"   # not wiped

def test_get_unknown_returns_none():
    store = StateStore()
    assert store.get("nope") is None

def test_get_or_create_warns_once(caplog):
    store = StateStore()
    with caplog.at_level(logging.WARNING):
        state = store.get_or_create("mystery")
    assert state.source_id == "mystery"
    assert "unregistered source" in caplog.text     # the warning fired

    # Second call for the SAME source must NOT warn again.
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        again = store.get_or_create("mystery")
    assert again is state                # same object, not a new one
    assert "unregistered source" not in caplog.text  # silent this time

def test_each_message_refreshes_last_seen():
    store = StateStore()
    src = store.register("cam")
    for touch in (store.register, store.get_or_create):
        src.last_seen -= 10                  # pretend 10 s of silence
        assert src.silent_s >= 10
        touch("cam")
        assert src.silent_s < 1