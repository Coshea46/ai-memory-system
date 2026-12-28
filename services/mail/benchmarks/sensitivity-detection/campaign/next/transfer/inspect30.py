"""Record atom-level scores for released development sources only, for error attribution."""

import os
import sys
from dataclasses import asdict
from pathlib import Path

from features28 import Frozen, annotated
from heads28 import decode
from intake import data, put, require
from lattice30 import Edges, lattice, signals


def diagnostics(prep, run, path):
    head, meta = Edges.load(run / "weights.npz")
    encoded = Frozen(os.environ["MAIL_MODELS_DIR"], meta["recipe"]["backend"])

    def records():
        for deck in ("secret", "natural"):
            for r in data(prep / f"{deck}-dev.jsonl"):
                require(r["split"] == "dev", "development only")
                for q in annotated(encoded, r, head.classes, False):
                    p = signals(head, q)
                    result = lattice(q, p, meta["recipe"]["lattice"])
                    fields = {k: v for k, v in asdict(q).items() if k != "vectors"}
                    yield dict(
                        **fields,
                        deck=deck,
                        p=p.tolist(),
                        primary=list(
                            decode(q, head.classes, result, meta["cuts"]["category"])
                        ),
                        low=list(
                            decode(q, head.classes, result, [0.02] * len(head.classes))
                        ),
                    )

    put(path, records())


if __name__ == "__main__":
    diagnostics(*map(Path, sys.argv[1:]))
