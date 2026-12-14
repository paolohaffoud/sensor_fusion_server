"""Synthetic radar: each scan, one approaching target and two clutter plots.

    python tools/fake_radar.py radar_1

Its hello names the INS `ins_1`: run `python tools/fake_ins.py ins_1` beside it.
"""
import json
import random
import time

from fake_run import run

CLOSING = 62.0   # target's closing speed, m/s
HELLO = {"type": "hello", "processor": "fake_radar",
         "sensor": {"kind": "radar", "frame": "sensor", "pose_source": "ins_1",
                    "mount": {"offset_m": [2.0, 0.0, -4.5]},
                    "sigma": {"range_m": 5.0, "azimuth_deg": 0.5,
                              "elevation_deg": 1.5, "radial_speed_mps": 0.3}}}


def ticks(source_id, rate=1.0):
    """Yield, per scan, the messages to send: the plots, plus hello on the
    first scan."""
    rng = random.Random(0)
    n = 0
    while True:
        head = {"ts": time.time(), "source_id": source_id}
        t = n / rate
        plots = [{"ts": head["ts"] - rng.random() / rate,   # clutter: the least a plot may carry
                  "range_m": rng.uniform(200, 8000), "azimuth_deg": rng.uniform(-60, 60)}
                 for _ in range(2)]
        plots.append({"ts": head["ts"], "range_m": 5000 - CLOSING * t % 4500,
                      "azimuth_deg": 41.2, "elevation_deg": 1.8,
                      "radial_speed_mps": -CLOSING, "snr_db": 17.5})
        batch = [json.dumps({**head, "type": "radar_plots", "plots": plots})]
        if n == 0:
            batch.insert(0, json.dumps({**head, **HELLO}))
        yield batch
        n += 1


if __name__ == "__main__":
    run(ticks, rate=1.0, description="Synthetic radar for the sensor fusion server.")
