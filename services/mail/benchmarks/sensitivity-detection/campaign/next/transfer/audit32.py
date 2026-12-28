"""Check blind adapters on the authorized development batches and compare locked traces."""

import json
import sys
from pathlib import Path

from seal import encoding

from blind32 import gold_mapping, samples
from intake import align, data, digest, index, require


def audit(root):
    refs = json.loads(Path(__file__).with_name("released.json").read_bytes())
    for letter, deck in [("C", "natural"), ("H", "secret")]:
        batch = [r for r in refs if r["path"].startswith(letter + "/")]
        messages = samples(root / "input" / batch[0]["path"], batch[0]["sha256"])
        raw = index(data(root / "input" / batch[0]["path"]))
        labels = index(data(root / "input" / batch[1]["path"]))
        for row, r in zip(messages, data(root / f"prep/{deck}-dev.jsonl"), strict=True):
            require(
                encoding(row) == encoding({k: r[k] for k in row}), "transport mismatch"
            )
            uid = row["id"]
            test = align(
                raw[uid],
                gold_mapping(labels[uid]),
                {k: r[k] for k in ("author_id", "split", "family_id", "deck")},
            )
            require(
                encoding(test) == encoding({k: r[k] for k in test}),
                "projection mismatch",
            )
        print(letter, len(messages), "transport and mapping")
        for arm, cut in [("blend", "category"), ("narrow", "f1")]:
            f = root / f"{arm}-{deck}" / f"{arm}.jsonl"
            if not f.exists() or not (f.parent / "dev-receipt.json").exists():
                continue
            require(
                digest(f)
                == json.loads((f.parent / "dev-receipt.json").read_bytes())["outputs"][
                    arm
                ],
                "prediction digest",
            )
            outputs = list(data(f))
            lookup = {r["id"]: r for r in outputs}
            pairs = list(
                data(root / "blend" / "pool-trim-10-balanced-75" / f"{deck}-pred.jsonl")
            )
            for sample in messages:
                uid = sample["id"]
                expected = sorted(
                    [x["index"], *v]
                    for x in pairs
                    if x["id"] == uid and x["policy"] == cut
                    for v in x["spans"]
                )
                actual = sorted(lookup[uid]["trace"][0]["outputs"]["claim"]["hits"])
                require(actual == expected, "screen to worker drift")
            print(letter, arm, len(outputs), "identical raw claim offsets")


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
