"""SD-12 retrospective sensitivity analysis, pre-publication only."""

import csv
import json
import sys
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse
from study import write

from locks import cases
from passgate import Gate


def main(folder):
    with (folder / "gate-curves.csv").open() as f:
        options = list(csv.DictReader(f))
    model = Gate()
    diag = []
    with (folder / "gate-probe.jsonl").open("w") as trace:
        for context in [False, True]:
            best = max(
                [r for r in options if r["context"] == str(context)],
                key=lambda r: (float(r["f2"]), -abs(float(r["cut"]) - 0.5)),
            )
            cut = float(best["cut"])
            for c in cases():
                src = parse(c["mime"].encode()).sources
                truth = set(labels(c, src))
                values = model.score(src, context)
                candidates = {tuple(a[:4]) for a in values}
                hits = {tuple(a[:4]) for a in values if a[4] >= cut}
                print(
                    json.dumps(
                        {
                            "id": c["id"],
                            "scores": values,
                            "context": context,
                            "cut": cut,
                        }
                    ),
                    file=trace,
                )
                diag.append(
                    {
                        "id": c["id"],
                        "context": context,
                        "cut": cut,
                        "gold": len(truth),
                        "proposed": len(truth & candidates),
                        "flagged_public": int(not truth and bool(hits)),
                        "exact": len(truth & hits),
                        "predicted": len(hits),
                        "candidates": len(candidates),
                    }
                )
    write(folder / "gate-probe.csv", diag)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
