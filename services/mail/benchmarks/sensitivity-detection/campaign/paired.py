"""Descriptive paired resampling. Treat both renderings of each family as one cluster."""

import csv
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from study import write

from corpus import batch


def matrix(path, split):
    c = {x["id"]: x["family"] for x in batch(split)}
    grouped = {a: Counter() for a in sorted(set(c.values()))}
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(c) and {r["id"] for r in rows} == set(c)
    for r in rows:
        grouped[c[r["id"]]].update(
            {k: int(v) for k, v in r.items() if k not in ["id", "run"]}
        )
    return list(grouped.values())


def bootstrap(out):
    table = []
    for split in ["fresh", "locks", "transfer", "boundary"]:
        for control in (
            ["fixed", "mini+access"] if split != "locks" else ["fixed", "access"]
        ):
            base = matrix(out / f"{control}.{split}.replay.bycase.csv", split)
            n = len(base)
            idx = np.random.default_rng(20261226).integers(n, size=(10000, n))
            for path in sorted(out.glob(f"*.{split}.replay.bycase.csv")):
                model = path.name.split(".")[0]
                if model == control:
                    continue
                model_rows = matrix(path, split)
                for num, den in [
                    ("leak", "gold"),
                    ("context_leak", "context"),
                    ("never_exposed", "never_gold"),
                    ("body_available", "body_public"),
                    ("useful_public_t0", "useful_public"),
                    ("emails_leak", "emails"),
                    ("negative_body_unavailable", "negative"),
                ]:
                    y = np.array([r[den] for r in base])
                    if not y.sum():
                        continue
                    assert y.tolist() == [r[den] for r in model_rows]
                    d = np.array(
                        [a[num] - b[num] for a, b in zip(model_rows, base, strict=True)]
                    )
                    denom = y[idx].sum(1)
                    valid = denom > 0
                    p = d[idx].sum(1)[valid] / denom[valid]
                    lo, hi = np.quantile(p, [0.025, 0.975])
                    table.append(
                        {
                            "split": split,
                            "control": control,
                            "model": model,
                            "metric": num,
                            "denominator": den,
                            "n": int(y.sum()),
                            "change": int(d.sum()),
                            "delta": float(d.sum() / y.sum()),
                            "lo": lo,
                            "hi": hi,
                            "clusters": n,
                            "valid": len(p),
                        }
                    )
    write(out / "paired.csv", table)


if __name__ == "__main__":
    bootstrap(Path(sys.argv[1]))
