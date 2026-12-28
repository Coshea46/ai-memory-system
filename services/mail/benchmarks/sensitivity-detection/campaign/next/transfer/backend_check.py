"""Mechanical offset and performance probes only. No benchmark labels."""

import json
import os
import resource
import statistics
import sys
import time

from features28 import Frozen, proposals


def run(backend):
    start = time.monotonic()
    model = Frozen(os.environ["MAIL_MODELS_DIR"], backend)
    load = time.monotonic() - start
    for n in (32, 256, 1024):
        text = "Δelta’s café.\n" + "sample " * n + "Zürich 🟢 tailmarker"
        source = [
            {"kind": "subject", "text": "Unicode 🟢"},
            {"kind": "body_excerpt", "text": text},
        ]
        elapsed = []
        for _ in range(4):
            before = model.calls
            start = time.monotonic()
            a, b = model.sources(source, context=True)
            elapsed.append(time.monotonic() - start)
            assert b.text[slice(*b.bounds[-1])] == "tailmarker"
            assert all(b.vectors[-1] == b.vectors[-1]) and b.vectors[-1].any()
            assert a.index == 0 and b.index == 1
        print(
            json.dumps(
                {
                    "backend": backend,
                    "load_s": load,
                    "atoms": len(b.bounds),
                    "calls": model.calls - before,
                    "median_s": statistics.median(elapsed[1:]),
                    "candidates": len(proposals(b, "phrase")),
                    "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    run(sys.argv[1])
