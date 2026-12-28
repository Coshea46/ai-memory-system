"""Assemble a portable detector recipe from trained heads, with immutable digests."""

import json
import sys
from pathlib import Path

from intake import data, digest, require


def spec(root, run, policy="category", review=None):
    path = root / "runs" / run
    meta = next(data(path / "run.jsonl"))
    require(
        digest(path / "weights.npz") == meta["sha256"] and policy in meta["cuts"],
        "unfrozen run",
    )
    recipe = meta["recipe"]
    kind = "unit" if "unit" in recipe else "edge" if "lattice" in recipe else "head"
    opt = {
        "type": kind,
        "file": str((path / "weights.npz").relative_to(root)),
        "sha256": meta["sha256"],
        "policy": policy,
    }
    if review is not None:
        require(
            meta["classes"] == ["never"] and review < meta["cuts"][policy][0], "review"
        )
        opt.update(review=review)
    return opt


def select(root, table):
    return {
        name: {"models": {key: spec(root, *params) for key, params in settings.items()}}
        for name, settings in table.items()
    }


if __name__ == "__main__":
    print(
        json.dumps(
            select(Path(sys.argv[1]), json.loads(sys.argv[2])), sort_keys=True, indent=2
        )
    )
