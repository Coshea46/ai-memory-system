"""Audit matched SD-12 oracle proposals and SD-14 subgroups."""

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from score import T
from spans import metrics, native, spans
from study import write

from assess import lines
from corpus import CATS


def oracle(folder):
    def load(arm):
        it = lines(folder / (arm + ".locks.replay.worker"))
        next(it)
        return {r["id"]: r for r in it}

    base = load("gate")
    only = load("gate+oracle_only")
    added = load("gate+oracle")
    table = []
    assert base.keys() == only.keys() == added.keys()

    def scores(r):
        return {tuple(x[:4]): x[4] for x in r["trace"][0]["outputs"]["gate"]["scores"]}

    for uid, row in base.items():
        targets = set(map(tuple, row["gold"]))
        normal = scores(row)
        injected = scores(only[uid])
        aug = scores(added[uid])
        assert injected.keys() == targets
        assert normal | injected == aug and injected | normal == aug
        for span in sorted(targets):
            table.append(
                {
                    "id": uid,
                    "source": span[0],
                    "start": span[1],
                    "end": span[2],
                    "ordinary": int(span in normal),
                    "probability": injected[span],
                    "would_accept": int(injected[span] >= 0.2),
                }
            )
    assert len(table) == 31
    write(folder / "oracle.csv", table)


def group(uid):
    g = uid.rsplit("-", 1)[-1]
    return "negative" if g in ("plain", "linked") else g


def analysis(folder):
    detail = []
    summary = []
    sem = []
    typed = []
    for path in sorted(folder.glob("*.boundary.replay.worker")):
        it = lines(path)
        name = next(it)["config"]["arm"]
        with path.with_suffix(".bycase.csv").open() as f:
            bycase = {r["id"]: r for r in csv.DictReader(f)}
        masks = defaultdict(Counter)
        for row in it:
            uid = row["id"]
            g = group(uid)
            z = Counter(
                {k: int(v) for k, v in bycase[uid].items() if k not in ("id", "run")}
            )
            if g != "negative":
                i, a, b, c = row["gold"][0]
                proposed = row["trace"][0]["units"]
                z["candidate_present"] = int(
                    any(
                        (u["source"], u["start"], u["end"]) == (i, a, b)
                        for u in proposed
                    )
                )
                if g == "cross":
                    scan = row["scans"][0]
                    t = scan["sources"][i]["text"]
                    j = next(
                        k for k in range(a + 1, b) if t[k - 1] in ".?" and t[k] == " "
                    )

                    def under(lo, hi, i=i, t=t, c=c, scan=scan):
                        return int(
                            any(
                                t[k].isalnum()
                                and not any(
                                    s["start"] <= k < s["end"]
                                    and T.levels[s["category"]] >= T.levels[c]
                                    for s in scan["spans"][i]
                                )
                                for k in range(lo, hi)
                            )
                        )

                    z["first_under"] = under(a, j)
                    z["qualifier_under"] = under(j + 1, b)
                    z["only_qualifier_under"] = int(
                        not z["first_under"] and z["qualifier_under"]
                    )
            masks[g].update(z)
            detail.append(dict(model=name, group=g, id=uid, **z))
        for g, z in masks.items():
            summary.append(dict(model=name, group=g, **z))
        docs = defaultdict(list)
        for row in lines(path.with_suffix(".annotations.jsonl")):
            if not row["scanned"]:
                continue
            for part in ["arm", "union"]:
                truth = spans([x for x in row["gold"] if x["category"] in CATS])
                pred = spans(
                    [
                        x
                        for x in row["predicted"]
                        if x["category"] in CATS
                        and (part == "union" or x["origin"] == name)
                    ]
                )
                docs[group(row["sample_id"]), row["stage"], part].append((truth, pred))
        for (g, stage, part), values in docs.items():
            tags = {"model": name, "group": g, "stage": stage, "component": part}
            sem.extend(dict(**tags, **r) for r in native(values))
            typed.extend(dict(**tags, **r) for r in metrics(values))
    assert len(summary) == 20 and len(detail) == 420
    for k, rows in [
        ("summary", summary),
        ("bycase", detail),
        ("native", sem),
        ("typed", typed),
    ]:
        write(folder / f"boundary-{k}.csv", rows)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    oracle(folder)
    analysis(folder)
