"""Use native Mail Worker.step, synthetic transport, temporary SQLite and actual retrieval."""

import json
import sys
import tempfile
from pathlib import Path

from candidates import Adapter
from mail.embedding import MiniLM
from mail.processing.smoke import _offline
from run import Probe, one
from units import ROOT
from worker_testbed import Scan, replay

from deck import cases

# Six contextual positives, three secret positives, one extra and four public controls.
SAMPLE = [0, 18, 36, 54, 72, 90, 96, 108, 126, 162, 5, 51, 101, 143]


def main(out, arm, split, mode):
    sys.addaudithook(_offline)
    encoder = MiniLM(ROOT)
    p = Probe.load(ROOT)
    data = cases(split)
    if mode == "rank":
        replay(
            out
            / {"calibrate": "cal.rank", "repeat": "repeat.rank"}.get(
                split, "ranks.jsonl"
            )
        )
    if arm == "qwen":
        assert mode == "live"
        scan = None
    else:
        if arm in ("fixed", "mini+access", "mini+regroup+access"):
            scan = Scan(arm, encoder)
        else:
            from approach import Trial

            scan = Trial(arm, out, encoder)
        p.qwen = Adapter(p.qwen, scan)
    print(
        json.dumps(
            {
                "config": {
                    "arm": arm,
                    "split": split,
                    "ctx": 8192,
                    "think": 128 if arm == "qwen" else 0,
                    "ranks": mode == "rank",
                },
                "threads": 2,
            }
        ),
        flush=True,
    )
    for i in SAMPLE if mode == "live" else range(len(data)):
        if scan:
            scan.trace = []
        with tempfile.TemporaryDirectory() as tmp:
            r = one(data[i], p, encoder, Path(tmp))
        r["trace"] = scan.trace if scan else []
        print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
