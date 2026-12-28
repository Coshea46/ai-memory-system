"""Independent source-only controls. Use exact checked-in detectors and unmodified SD-03 schema."""

import json
import resource
import sys
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from candidates import Boundary
from mail.processing.local import Presidio
from mail.processing.parse import parse
from mail.processing.pipeline import Processor

from corpus import batch
from units import ROOT


def main(arm, splits):
    if arm == "fixed":
        p = Processor(lambda *args: [], Presidio(ROOT))
    else:
        model = Boundary(
            SimpleNamespace(
                arm=arm,
                threshold=0.30,
                models=ROOT,
                schema=Path(__file__).resolve().parents[1] / "shared" / "labels.json",
            )
        )
        p = Processor(lambda task, s: model(s), lambda s: [])
    for split in splits:
        for c in batch(split):
            sources = parse(c["mime"].encode()).sources
            t = monotonic()
            groups, blocked = p._scan(sources)
            hits = []
            for i, group in enumerate(groups):
                for s in group:
                    if arm == "fixed" or s.detector == "qwen":
                        hits.append(
                            [
                                i,
                                s.start,
                                s.end,
                                s.category,
                                s.detector if arm == "fixed" else "gliner-" + arm,
                            ]
                        )
            print(
                json.dumps(
                    {
                        "id": c["id"],
                        "split": split,
                        "hits": hits,
                        "blocked": sorted(blocked),
                        "seconds": monotonic() - t,
                        "peak": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
