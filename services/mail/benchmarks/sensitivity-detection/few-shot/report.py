"""Reconcile raw final answers and scored synthetic traces."""

import json
import sys
from collections import Counter
from pathlib import Path

from paired import batch

from aggregate import read_run
from study import evaluate, write


def answer_stats(root, names):
    output = []
    for name in names:
        _, rows = read_run(root / (name + ".jsonl"))
        for stage in ("source", "summary"):
            numbers = Counter()
            sizes = []
            for row in rows:
                for call in row["answers"]:
                    if call["stage"] != stage:
                        continue
                    numbers["calls"] += 1
                    sizes.append(call["prompt_tokens"])
                    if call["final"] is None:
                        numbers["generation_error"] += 1
                        continue
                    try:
                        labels = json.loads(call["final"])
                    except ValueError:
                        numbers["invalid_json"] += 1
                        continue
                    if "grounding" not in call:
                        numbers["schema_error"] += 1
                        continue
                    assert len(labels) == len(call["grounding"])
                    numbers["empty"] += int(not labels)
                    numbers["labels"] += len(labels)
                    numbers.update(call["grounding"])
            if sizes:
                output.append(
                    dict(
                        run=name,
                        stage=stage,
                        min_prompt=min(sizes),
                        max_prompt=max(sizes),
                        **numbers,
                    )
                )
    write(root / "answers.csv", output)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    names = {
        f"{v}-{s}": batch(s)
        for s in ("screen", "challenge")
        for v in ("control", "examples")
    }
    evaluate(root, names)
    answer_stats(root, names)
