"""Reduce collateral by requiring corroboration from token evidence within an independently classified unit."""

import os
import sys
from pathlib import Path

import numpy as np
from mail.embedding import MiniLM
from scipy.special import expit, logit

from expand29 import datasets
from features28 import CLAIMS, Frozen, annotated
from heads28 import decode
from intake import put, require
from lattice30 import Edges, signals
from screen28 import GRID, choose, results
from unit30 import Unit, embed


def combine(q, signals, unit, weight):
    ranges, probs = unit
    local = []
    for a, b in ranges:
        block = signals[a:b, 3:]
        # Mean of top half. Single-token peaks receive less influence in long clauses.
        local.append(np.sort(block, axis=0)[len(block) // 2 :].mean(0))

    def logits(x):
        return logit(np.clip(x, 0.00001, 0.99999))

    return ranges, expit(
        (1 - weight) * logits(probs) + weight * logits(np.stack(local))
    )


def run(prep, dest):
    root = prep.parent
    _, rows = datasets(prep)
    dest.mkdir()
    encoder = MiniLM(Path(os.environ["MAIL_MODELS_DIR"]))
    backend = Frozen(os.environ["MAIL_MODELS_DIR"], "middle")
    h, _meta = Edges.load(
        root / "runs/edge-middle/natural-shape-9-transition/weights.npz"
    )
    require(h.classes == CLAIMS, "labels")
    tasks = {}
    for deck in ("natural", "secret"):
        tasks[deck] = [
            (q, signals(h, q), embed(q, encoder))
            for r in rows[deck, "dev"]
            for q in annotated(backend, r, CLAIMS, False)
        ]
        print(deck, len(tasks[deck]), flush=True)
    for name in ("pool-trim-10-balanced", "pool-trim-100-plain"):
        model, _ = Unit.load(root / f"runs/validated/{name}/weights.npz")
        for alpha in (0.0, 0.25, 0.5, 0.75, 1.0):
            directory = dest / f"{name}-{int(100 * alpha)}"
            directory.mkdir()
            samples = {
                k: [(q, combine(q, s, model.infer(q, x), alpha)) for q, s, x in seq]
                for k, seq in tasks.items()
            }
            curves = []
            for cut in GRID:
                curves.extend(
                    dict(cut=cut, **v)
                    for v in results(samples["natural"], CLAIMS, [cut] * 6)
                )
            cuts = choose(curves, CLAIMS, [True] * 6)
            opts = [
                x for x in curves if x["field"] == "combined" and x["category"] == "ALL"
            ]
            for metric in ["f1", "f2"]:
                cuts[metric] = [
                    max(opts, key=lambda x: (x[metric], -x["outside_task_chars"]))[
                        "cut"
                    ]
                ] * 6
            put(directory / "curves.jsonl", curves)
            put(
                directory / "config.jsonl",
                [
                    {
                        "unit": name,
                        "weight": alpha,
                        "cuts": cuts,
                        "edges": "natural-shape-9-transition",
                    }
                ],
            )
            for deck, pairs in samples.items():
                put(
                    directory / f"{deck}.jsonl",
                    (
                        dict(policy=k, **v)
                        for k, c in cuts.items()
                        for v in results(pairs, CLAIMS, c)
                    ),
                )
                put(
                    directory / f"{deck}-pred.jsonl",
                    (
                        {
                            "policy": k,
                            "id": q.id,
                            "index": q.index,
                            "spans": list(decode(q, CLAIMS, y, c)),
                        }
                        for k, c in cuts.items()
                        for q, y in pairs
                    ),
                )


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
