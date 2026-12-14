"""Command line shared by the synthetic sensors."""
import argparse
import time

from websockets.sync.client import connect


def run(ticks, rate, description):
    """Connect, send each tick's messages, and keep to the rate."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("source_id")
    parser.add_argument("--url", default="ws://localhost:8080/ingest")
    parser.add_argument("--rate", type=float, default=rate, help="ticks per second")
    args = parser.parse_args()

    with connect(args.url) as ws:
        t0 = time.time()
        for n, batch in enumerate(ticks(args.source_id, args.rate), 1):
            for message in batch:
                ws.send(message)
            time.sleep(max(0, t0 + n / args.rate - time.time()))
