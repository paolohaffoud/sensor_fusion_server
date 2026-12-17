import json
import struct
from math import isfinite


def _finite(text):
    x = float(text)
    if not isfinite(x):
        raise ValueError(f"{text} is not a number")
    return x


def loads(text, **options):
    """json.loads, with NaN, Infinity and a number too large (1e999) as faults:
    they are not JSON, and a browser refuses a message that has one."""
    return json.loads(text, parse_float=_finite, parse_constant=_finite, **options)


def encode_binary_frame(header, payload):
    bytes_header = json.dumps(header).encode("utf-8")
    bytes_length = struct.pack(">I", len(bytes_header))
    final_binary = bytes_length + bytes_header + payload
    return final_binary

def decode_binary_frame(data):
    # Case 1: too short to even hold the 4-byte length prefix.
    if len(data) < 4:
        raise ValueError("binary frame shorter than 4-byte header-length prefix")

    n = struct.unpack(">I", data[:4])[0]

    # Case 2: the declared header length runs past the end of the message.
    end = 4 + n
    if end > len(data):
        raise ValueError(f"header length {n} exceeds message size {len(data)}")

    # Case 3: header bytes aren't valid UTF-8 or aren't valid JSON.
    try:
        header = loads(data[4:end].decode("utf-8"))
    except ValueError as exc:
        raise ValueError(f"invalid header JSON: {exc}") from exc

    # Case 4: valid JSON, but not an object.
    if not isinstance(header, dict):
        raise ValueError("header is not a JSON object")

    payload = data[end:]
    return header, payload