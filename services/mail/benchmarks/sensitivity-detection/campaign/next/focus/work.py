"""Use the unmodified timed worker and temporary SQLite. Report index size separately."""

import json
import sqlite3
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from approach import Trial
from mail.embedding import MiniLM
from mail.processing.parse import parse
from mail.processing.smoke import _offline
from run import Probe, one
from units import ROOT
from worker_testbed import Scan

from choose import Route
from data import cases, sample


def run(out, split, live, names):
    sys.addaudithook(_offline)
    start = time.monotonic()
    p = Probe.load(ROOT)
    q = p.qwen
    encoder = MiniLM(ROOT)
    if not live:
        p.detector = lru_cache(None)(p.detector)
    inputs = cases(split)
    cache = None
    if not live and (out / ("blind.rank" if split == "blind" else "old.rank")).exists():
        cache = {
            r["digest"]: r["result"]
            for r in map(
                json.loads,
                (out / ("blind.rank" if split == "blind" else "old.rank")).open(),
            )
        }
    for name in names:
        detector, selector = name.split("-")
        if detector == "fixed":
            scan = Scan("fixed", encoder)
        elif detector in ("conservative", "anchors", "envelope"):
            scan = Trial(detector, Path(__file__).resolve().parent.parent, encoder)
        else:
            from improved import Improved

            scan = Improved(detector, encoder)
        p.qwen = route = Route(q, selector, scan, cache)
        mode = "live" if live else "batch"
        cfg = {
            "arm": name,
            "split": split,
            "ctx": 8192,
            "think": 0,
            "ranks": not live,
            "detector": detector,
            "selector": selector,
            "cached_selection": selector != "bounded" and not live,
        }
        indices = sample(split) if live else range(len(inputs))
        with (out / f"{name}.{split}.{mode}.worker").open("w") as f:
            print(
                json.dumps(
                    {
                        "config": cfg,
                        "threads": 2,
                        "initialization": time.monotonic() - start,
                    }
                ),
                file=f,
                flush=True,
            )
            for i in indices:
                c = inputs[i]
                scan.trace = []
                route.chosen = None
                src = parse(c["mime"].encode()).sources
                tokens = len(
                    q.model.tokenize(
                        "\n".join(s.text for s in src).encode(), add_bos=False
                    )
                )
                with tempfile.TemporaryDirectory() as tmp:
                    t = time.process_time()
                    row = one(c, p, encoder, Path(tmp))
                    cpu = time.process_time() - t
                    from contextlib import closing

                    with closing(sqlite3.connect(Path(tmp) / "test.sqlite")) as db:
                        size = db.execute(
                            "select count(*),coalesce(sum(length(embedding)),0),coalesce(sum(length(cast(rendered_text as blob))),0) from search_views"
                        ).fetchone()
                row.update(
                    trace=scan.trace,
                    selection=route.chosen,
                    source_tokens=tokens,
                    view_shape=size,
                    cpu=cpu,
                )
                print(
                    json.dumps(row, ensure_ascii=False, allow_nan=False),
                    file=f,
                    flush=True,
                )
        print(name, split, mode, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], sys.argv[3] == "live", sys.argv[4:])
