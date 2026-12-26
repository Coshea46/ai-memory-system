"""Control the cutoff across descriptions, context and demonstrations."""

import sys
from pathlib import Path

import numpy as np
from study import write

from corpus import CATS
from fit import NAMES, counts, read, truth
from units import rows


def contrast(folder):
    out = []
    for split in ["dev", "fresh"]:
        gold = truth(split)
        y = np.asarray(
            [
                [(u["source"], u["start"], u["end"], cat) in gold[uid] for cat in CATS]
                for uid, u in rows(split)
            ]
        )
        assert int(y.sum()) == sum(len(x) for x in gold.values())
        for name in NAMES:
            for variant, x in read(name, split, folder).items():
                z = counts(y, x >= 0.5)
                z["f1"] = 2 * z["exact"] / (z["predicted"] + z["gold"])
                out.append(
                    dict(
                        split=split,
                        model=name,
                        variant=variant,
                        cut=0.5,
                        units=len(y),
                        flagged=int((x >= 0.5).any(axis=1).sum()),
                        **z,
                    )
                )
    write(folder / "common.csv", out)


if __name__ == "__main__":
    contrast(Path(sys.argv[1]))
