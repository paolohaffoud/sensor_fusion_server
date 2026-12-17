"""Synthetic INS: a platform heading east at 6 m/s, rolling ±10° every 5 s.

    python tools/fake_ins.py ins_1
"""
import json
import time
from math import cos, pi, radians, sin

from fake_run import run

LAT, LON = 12.345678, -45.678901   # invented start point
SPEED = 6.0                        # m/s, due east
HELLO = {"type": "hello", "processor": "fake_ins",
         "sensor": {"kind": "ins",
                    "sigma": {"position_m": 1.5, "alt_m": 2.5, "heading_deg": 0.1,
                              "pitch_deg": 0.02, "roll_deg": 0.02, "velocity_mps": 0.05}}}


def ticks(source_id, rate=50.0):
    """Yield, per tick, the messages to send: a pose, plus hello on the
    first tick."""
    t0, n = time.time(), 0
    while True:
        t = n / rate   # since the first tick: the motion and the ts both follow it
        head = {"ts": t0 + t, "source_id": source_id}
        batch = [json.dumps({
            **head, "type": "pose", "lat_deg": LAT,
            "lon_deg": LON + SPEED * t / (111_320 * cos(radians(LAT))),   # metres east to degrees
            "alt_m": 12.4, "heading_deg": 90.0, "pitch_deg": 0.0,
            "roll_deg": 10 * sin(2 * pi * t / 5),
            "velocity_ned_mps": [0.0, SPEED, 0.0], "source": "gnss"})]
        if n == 0:
            batch.insert(0, json.dumps({**head, **HELLO}))
        yield batch
        n += 1


if __name__ == "__main__":
    run(ticks, rate=50.0, description="Synthetic INS for the sensor fusion server.")
