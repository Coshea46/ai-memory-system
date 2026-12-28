"""Validate all run receipts before opening any development score table."""

import json
import sys
from pathlib import Path

from evaluate30 import evaluate
from intake import digest, require


def score(root, deck):
    labels = root / f"prep/{deck}-dev.jsonl"
    files = []
    for key in ("controls", "pilot", "scoped", "blend", "narrow"):
        folder = root / f"{key}-{deck}"
        config = root / f"{key}.json"
        receipt = json.loads((folder / "dev-receipt.json").read_bytes())
        require(
            receipt["data"] == digest(labels) and receipt["configs"] == digest(config),
            "unmatched receipt",
        )
        require(
            receipt["outputs"].keys() == json.loads(config.read_bytes()).keys(),
            "incomplete arms",
        )
        for arm, val in receipt["outputs"].items():
            p = folder / (arm + ".jsonl")
            require(digest(p) == val, "prediction changed")
            files.append(p)
    evaluate(labels, files, root / f"score-{deck}")


if __name__ == "__main__":
    score(Path(sys.argv[1]), sys.argv[2])
