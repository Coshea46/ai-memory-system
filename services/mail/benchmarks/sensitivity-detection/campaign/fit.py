"""Freeze only on development. Holdout predictions are consumed by assess.py."""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from fixture import labels
from mail.processing.parse import parse
from study import write

from corpus import CATS, batch
from models import validate, variants
from units import rows

NAMES = [
    "mini",
    "gli-edge",
    "gli-base",
    "gliner-small",
    "gliner-base",
    "nli-xsmall",
    "nli-small",
]
CUTS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.15,
    0.2,
    0.25,
    0.3,
    0.35,
    0.4,
    0.45,
    0.5,
    0.55,
    0.6,
    0.65,
    0.7,
    0.75,
    0.8,
    0.85,
    0.9,
    0.95,
    0.975,
    0.99,
    0.995,
)


def read(name, split, folder):
    h, *data = map(json.loads, (folder / (name + "." + split)).read_text().splitlines())
    assert h["model"] == name and h["split"] == split
    out = defaultdict(list)
    for r in data:
        values = out[r["variant"]]
        assert len(values) == r["first"]
        values.extend(r["scores"])
    return {k: validate(v, h["units"]) for k, v in out.items()}


def truth(split):
    cases = batch(split)
    return {
        c["id"]: {
            (a, b, e, cat)
            for a, b, e, cat in labels(c, parse(c["mime"].encode()).sources)
            if cat in CATS
        }
        for c in cases
    }


def counts(y, p):
    a = int(y.sum())
    b = int(p.sum())
    tp = int((y & p).sum())
    return {
        "gold": a,
        "predicted": b,
        "exact": tp,
        "precision": tp / b if b else 0,
        "recall": tp / a if a else 0,
        "f2": 5 * tp / (4 * a + b) if a else 0,
    }


def fit(folder):
    table = []
    config = {}
    gold = truth("dev")
    y = np.array(
        [
            [(u["source"], u["start"], u["end"], cat) in gold[uid] for cat in CATS]
            for uid, u in rows("dev")
        ]
    )
    assert y.sum() == 18
    for name in NAMES:
        scores = read(name, "dev", folder)
        assert list(scores) == variants(name)
        choices = []
        for v, x in scores.items():
            assert x.shape == y.shape
            opts = [
                dict(model=name, variant=v, threshold=t, **counts(y, x >= t))
                for t in CUTS
            ]
            best = max(
                opts,
                key=lambda r: (r["f2"], -abs(r["threshold"] - 0.5), r["threshold"]),
            )
            for r in opts:
                r["best_cut"] = int(r is best)
            table.extend(opts)
            choices.append(best)
        winner = max(choices, key=lambda r: (r["f2"], r["precision"]))
        config[name] = {
            "winner": winner["variant"],
            "cuts": {r["variant"]: r["threshold"] for r in choices},
        }
        print(name, winner)
    write(folder / "dev-curves.csv", table)
    with (folder / "frozen.json").open("x") as out:
        json.dump(config, out, indent=2)


if __name__ == "__main__":
    fit(Path(sys.argv[1]))
