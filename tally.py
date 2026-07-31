"""Tally a .c2rec capture by message type. Run:
    python /tmp/tally.py /tmp/new_server.c2rec
"""
import sys, json, struct
from collections import Counter

# minimal record reader (mirrors _record.py format)
PREFIX = struct.Struct(">BdI")


def read_records(path):
    with open(path, "rb") as fh:
        while True:
            p = fh.read(PREFIX.size)
            if not p:
                return
            kind, ts, n = PREFIX.unpack(p)
            data = fh.read(n)
            yield kind, ts, data


def main(path):
    c = Counter()
    total = 0
    for kind, ts, data in read_records(path):
        total += 1
        if kind == 1:  # text
            try:
                c["TEXT:" + json.loads(data).get("type", "?")] += 1
            except Exception:
                c["text-unparsed"] += 1
        else:  # binary
            try:
                hl = struct.unpack(">I", data[:4])[0]
                c["BIN:" + json.loads(data[4:4 + hl]).get("type", "?")] += 1
            except Exception:
                c["bin-unparsed"] += 1
    print(f"total captured: {total}")
    for k, v in c.most_common():
        print(f"  {v:6d}  {k}")


if __name__ == "__main__":
    main(sys.argv[1])