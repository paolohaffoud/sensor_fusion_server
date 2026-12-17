"""Unit tests for the binary frame framing helpers."""

from __future__ import annotations

import pytest

from sensor_fusion_server.wire import encode_binary_frame, decode_binary_frame

def test_round_trip():
    header = {"type": "frame", "frame_id": 42, "ts": 1.5,
              "orig_size": [1280, 1024], "sent_size": [640, 512],
              "encoding": "jpeg"}
    payload = b"\xff\xd8\xff\xe0mock-jpeg\x00\x01\x02"
    encoded = encode_binary_frame(header, payload)
    got_header, got_payload = decode_binary_frame(encoded)
    assert got_header == header
    assert got_payload == payload


def test_too_short_prefix():
    with pytest.raises(ValueError):
        decode_binary_frame(b"\x00\x00")


def test_header_len_exceeds_message():
    # header length claims 100 bytes but none follow
    import struct
    data = struct.pack(">I", 100)
    with pytest.raises(ValueError):
        decode_binary_frame(data)


def test_invalid_header_json():
    import struct
    bad_json = b"not-json-at-all"
    data = struct.pack(">I", len(bad_json)) + bad_json + b"payload"
    with pytest.raises(ValueError):
        decode_binary_frame(data)


def test_header_with_nan_is_refused():
    import struct
    bad = b'{"type": "frame", "ts": NaN}'
    with pytest.raises(ValueError, match="NaN is not a number"):
        decode_binary_frame(struct.pack(">I", len(bad)) + bad + b"payload")


def test_header_not_an_object():
    import struct
    data = struct.pack(">I", 3) + b"[1]" + b"payload"
    with pytest.raises(ValueError):
        decode_binary_frame(data)
