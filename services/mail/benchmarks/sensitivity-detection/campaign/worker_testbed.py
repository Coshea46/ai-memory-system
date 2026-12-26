"""SD-11. Isolated real worker. Synthetic inputs only. Inspectable prediction logs."""

import json
import resource
import sys
import tempfile
from pathlib import Path
from time import monotonic

import candidates
from mail.embedding import MiniLM
from mail.processing.records import ProcessingError
from mail.processing.smoke import _offline
from rank import digest
from run import Probe, one

from corpus import CATS, batch
from models import load, predict
from units import ROOT, exact, units

FROZEN = json.loads(Path(__file__).with_name("frozen.json").read_text())
LIVE = [0, 11, 24, 39, 52, 67, 78, 93]
ARMS = [
    "fixed",
    "access",
    "mini",
    "mini+access",
    "gliner-base+access",
    "gli-base+access",
    "nli-xsmall+access",
    "mini+gliner-base+access",
]


def choices(model, m, data):
    cfg = FROZEN[model]
    v = cfg["winner"]
    y = predict(m, data, v)
    cut = cfg["cuts"][v]
    return [
        (u["source"], u["start"], u["end"], cat)
        for u, line in zip(data, y, strict=True)
        for cat, value in zip(CATS, line, strict=True)
        if value >= cut
    ], y


class Scan:
    def __init__(self, name, encoder):
        self.names = name.split("+")
        self.models = {}
        if "mini" in self.names:
            # Share Mail's loaded MiniLM at identical weights. No passage embedding cache across jobs.
            import models

            models.mini = lambda: encoder
        for key in self.names:
            if key in FROZEN:
                self.models[key] = load(key)
        self.trace = []

    def __call__(self, sources):
        import models

        data = units(sources)
        detail = {"digest": digest(sources), "units": data, "outputs": {}}
        self.trace.append(detail)
        hits = set()
        try:
            if not data:
                raise ValueError("no valid units")
            for key, m in self.models.items():
                spans, x = choices(key, m, data)
                detail["outputs"][key] = {"scores": x.tolist(), "hits": spans}
                hits.update(spans)
            if "access" in self.names:
                spans = exact(sources)
                detail["outputs"]["access"] = {"hits": spans}
                hits.update(spans)
        except Exception as e:  # noqa: BLE001 - fail the job on any inference failure
            detail["error"] = type(e).__name__
            raise ProcessingError("invalid_model_output") from None
        finally:
            models.embed.cache_clear()
        return [
            {"source": i, "quote": sources[i].text[a:b], "category": c}
            for i, a, b, c in sorted(hits)
        ]


def replay(path):
    cache = {
        r["digest"]: r["result"] for r in map(json.loads, path.read_text().splitlines())
    }

    def lookup(q, sources):
        x = cache[digest(sources)]
        valid = candidates.units(sources)
        if x[1] != x[0][:3] or not all(row in valid for row in x[0]):
            raise ValueError("invalid selection")
        return x

    candidates.joint = lookup


def main(name, split, ranks, *ids):
    assert name in ARMS and split in ("fresh", "legacy")
    sys.addaudithook(_offline)
    live = ranks == "live"
    if not live:
        replay(Path(ranks))
    t = monotonic()
    encoder = MiniLM(ROOT)
    p = Probe.load(ROOT)
    init = monotonic()
    scan = Scan(name, encoder)
    p.qwen = candidates.Adapter(p.qwen, scan)
    print(
        json.dumps(
            {
                "config": {
                    "arm": name,
                    "split": split,
                    "ctx": 8192,
                    "ranks": not live,
                    "think": 0,
                },
                "threads": 2,
                "load_s": monotonic() - t,
                "mail_load_s": init - t,
                "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        ),
        flush=True,
    )
    cases = batch(split)
    indices = list(map(int, ids)) if ids else LIVE if live else range(len(cases))
    for i in indices:
        scan.trace = []
        with tempfile.TemporaryDirectory() as tmp:
            r = one(cases[i], p, encoder, Path(tmp))
        r["trace"] = scan.trace
        print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
