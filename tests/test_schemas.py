from sensor_fusion_server.schemas import Detection


def test_track_id_is_optional():
    assert Detection.model_validate({"bbox": [1, 2, 3, 4]}).track_id is None
