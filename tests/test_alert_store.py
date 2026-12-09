from sensor_fusion_server.alert_store import AlertStore, DetectionFrame


def test_artifacts_round_trip(tmp_path):
    store = AlertStore(tmp_path / "alerts")
    aid = store.create_alert(
        track_id="t1", source_id="cam_fwd", alert_timestamp=1000.0,
        trigger_frame_id=10, track_length=5, bbox=(1, 2, 3, 4),
        source_frame_size=(1280, 1024),
        artifacts=[
            ("crop", b"CROPBYTES", "image/jpeg", {"size": [320, 256]}),
            ("dog",  b"DOGBYTES",  "image/jpeg", {"size": [640, 512]}),
        ],
    )

    # Reload from a FRESH store pointed at the same directory. This proves the
    # data actually persisted to disk, not merely that it sat in memory.
    store2 = AlertStore(tmp_path / "alerts")
    rec = store2.get_alert(aid)

    assert rec is not None
    assert rec.source_id == "cam_fwd"
    assert len(rec.artifacts) == 2
    assert rec.crop() is not None
    assert rec.crop().media_type == "image/jpeg"
    assert rec.dog().metadata["size"] == [640, 512]

    # The underlying bytes are retrievable by the artifact's stored path.
    assert store2.get_image_data(rec.crop().path) == b"CROPBYTES"
    assert store2.get_image_data(rec.dog().path) == b"DOGBYTES"


def test_accessor_missing_returns_none(tmp_path):
    store = AlertStore(tmp_path / "alerts")
    aid = store.create_alert(
        track_id="t1", source_id="s", alert_timestamp=1.0,
        trigger_frame_id=1, track_length=1, bbox=(0, 0, 1, 1),
        artifacts=[("crop", b"X", "image/jpeg", {})],
    )
    rec = store.get_alert(aid)

    assert rec.crop() is not None
    assert rec.dog() is None                  # no dog artifact was added
    assert rec.get_artifact("nope") is None   # arbitrary missing kind


def test_heterogeneous_artifact_set(tmp_path):
    """An alert with a completely different artifact set (a single raw data
    product, no images) round-trips just like a two-image alert."""
    store = AlertStore(tmp_path / "alerts")
    aid = store.create_alert(
        track_id="t9", source_id="cam_aft", alert_timestamp=2000.0,
        trigger_frame_id=50, track_length=3, bbox=(5, 5, 5, 5),
        artifacts=[
            ("raw_u16", b"\x00\x01\x02\x03rawbytes", "application/octet-stream",
             {"dtype": "uint16", "shape": [512, 640], "bands": 1}),
        ],
    )

    store2 = AlertStore(tmp_path / "alerts")
    rec = store2.get_alert(aid)

    assert len(rec.artifacts) == 1
    raw = rec.get_artifact("raw_u16")
    assert raw is not None
    assert raw.media_type == "application/octet-stream"
    assert raw.metadata["dtype"] == "uint16"
    assert raw.metadata["bands"] == 1
    # This alert has no image artifacts at all.
    assert rec.crop() is None
    assert rec.dog() is None
    # Raw bytes round-tripped, stored under a .bin extension.
    assert raw.path.endswith(".bin")
    assert store2.get_image_data(raw.path) == b"\x00\x01\x02\x03rawbytes"


def test_detection_frames_persist_on_completion(tmp_path):
    """add_detection_frame accumulates frames in memory; they persist to disk
    once complete_alert() flushes. Verifies the batched-write contract."""
    store = AlertStore(tmp_path / "alerts")
    aid = store.create_alert(
        track_id="t1", source_id="s", alert_timestamp=1000.0,
        trigger_frame_id=10, track_length=3, bbox=(0, 0, 1, 1),
        artifacts=[],
    )

    for i in range(3):
        store.add_detection_frame(
            aid,
            DetectionFrame(frame_id=10 + i, timestamp=1000.0 + i,
                           bbox=(i, i, 2, 2), score=0.8),
        )
    store.complete_alert(aid)

    # Reload from a fresh store: the frames must have been written to disk.
    store2 = AlertStore(tmp_path / "alerts")
    rec = store2.get_alert(aid)

    assert rec is not None
    assert rec.is_completed is True
    assert len(rec.detection_frames) == 3
    assert rec.detection_frames[0].frame_id == 10
    assert rec.detection_frames[2].frame_id == 12


def test_summary_counts(tmp_path):
    """get_alerts_summary reports sensible counts across multiple alerts."""
    store = AlertStore(tmp_path / "alerts")
    a1 = store.create_alert(
        track_id="t1", source_id="s", alert_timestamp=1.0,
        trigger_frame_id=1, track_length=1, bbox=(0, 0, 1, 1), artifacts=[],
    )
    store.create_alert(
        track_id="t2", source_id="s", alert_timestamp=2.0,
        trigger_frame_id=2, track_length=1, bbox=(0, 0, 1, 1), artifacts=[],
    )
    store.complete_alert(a1)  # complete one, leave the other active

    summary = store.get_alerts_summary()
    assert summary["total_alerts"] == 2
    assert summary["completed_alerts"] == 1
    assert summary["active_alerts"] == 1
    assert summary["total_tracks"] == 2
    assert summary["latest_alert"]["track_id"] == "t2"  # newest by timestamp