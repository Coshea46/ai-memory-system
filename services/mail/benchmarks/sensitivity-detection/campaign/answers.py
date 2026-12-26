"""Subset diagnostic for Qwen. For complete source metrics see assess.py."""

import json
import sys
from collections import defaultdict
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse
from spans import metrics, native
from study import write

from assess import flatten, lines, record
from corpus import CATS, batch

QUOTES = {
    "never",
    "name",
    "email",
    "phone",
    "government_id",
    "student_id",
    "employee_id",
    "home_address",
}


def report(folder, names):
    cases = {c["id"]: (s, c) for s in ("dev", "fresh", "legacy") for c in batch(s)}
    groups = defaultdict(list)
    for name in names:
        for row in lines(folder / name):
            split, c = cases[row["id"]]
            groups[split, row["mode"]].append((c, row))
    tables = []
    sem = []
    typed = []
    with (folder / "answers.jsonl").open("w") as out:
        for (split, mode), items in groups.items():
            assert len({c["id"] for c, r in items}) == len(items)
            target = (
                QUOTES
                if mode.startswith("quote")
                else {"never"}
                if mode.startswith("value")
                else CATS
            )
            docs = []
            calls = failed = negative = falsepos = failed_gold = prompts = largest = (
                identity
            ) = entries = 0
            for c, r in items:
                sources = parse(c["mime"].encode()).sources
                g = [x for x in labels(c, sources) if x[-1] in target]
                p = flatten(r.get("hits", []))
                print(
                    json.dumps(
                        {
                            "run": mode,
                            "id": c["id"],
                            "stage": "source",
                            "split": split,
                            "failed": "failed" in r,
                            "gold": record(sources, g, "authored"),
                            "predicted": record(sources, p, "qwen-" + mode),
                        },
                        ensure_ascii=False,
                    ),
                    file=out,
                )
                if "failed" in r:
                    failed += 1
                    failed_gold += len(g)
                    continue
                negative += not bool(g)
                falsepos += not g and bool(p)
                for v in r["answers"]:
                    calls += 1
                    prompts += v["tokens"]
                    largest = max(largest, v["tokens"])
                    if target == CATS and not mode.startswith("slots"):
                        pairs = json.loads(v["raw"])
                        identity += sum(a == b for a, b in pairs)
                        entries += len(pairs)
                for i in range(len(sources)):
                    docs.append(
                        tuple(
                            sorted([(a, b, c) for j, a, b, c in z if i == j])
                            for z in (g, p)
                        )
                    )
            tag = {"split": split, "mode": mode}
            if not docs:
                raise ValueError(mode)
            scored = list(metrics(docs))
            tables.append(
                dict(
                    **tag,
                    cases=len(items),
                    failed=failed,
                    failed_gold=failed_gold,
                    negatives=negative,
                    flagged=falsepos,
                    calls=calls,
                    tokens=prompts,
                    max_tokens=largest,
                    identical_id=identity,
                    pairs=entries,
                    **scored[0],
                )
            )
            sem.extend(dict(**tag, **x) for x in native(docs))
            typed.extend(dict(**tag, **x) for x in scored)
    write(folder / "qwen.csv", tables)
    write(folder / "qwen-native.csv", sem)
    write(folder / "qwen-typed.csv", typed)


if __name__ == "__main__":
    report(Path(sys.argv[1]), sys.argv[2:])
