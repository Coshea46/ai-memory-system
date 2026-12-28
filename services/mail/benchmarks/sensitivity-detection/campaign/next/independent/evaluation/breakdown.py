"""Summarise the sealed source evidence. Diagnostics only, no changes to labels."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from corpus import CATS
from score import T
from spans import metrics, native, spans
from study import write

from heads import ARMS


def lines(path):
    with path.open("rb") as stream:
        yield from map(json.loads, stream)


def units(base, labels, out):
    rows = []
    for d in lines(base / "predictions/joined.jsonl"):
        t = d["trace"][0]
        scores = {
            (part["source"], part["start"], part["end"]): prob
            for part, prob in zip(
                t["units"], t["outputs"]["claim"]["scores"], strict=True
            )
        }
        hits = {tuple(v) for v in t["outputs"]["claim"]["hits"]}
        assert hits == {
            (*key, k)
            for key, vector in scores.items()
            for k, x in zip(CATS, vector, strict=True)
            if x >= 0.60
        }
        for v in labels[d["id"]]["spans"]:
            if v["category"] not in CATS:
                continue
            key = v["source"], v["start"], v["end"]
            cat = v["category"]
            rows.append(
                {
                    "id": d["id"],
                    "category": cat,
                    "source": key[0],
                    "start": key[1],
                    "end": key[2],
                    "candidate": int(key in scores),
                    "selected": int((*key, cat) in hits),
                    "correct_label_probability": scores[key][CATS.index(cat)]
                    if key in scores
                    else "",
                    "any_same_type_overlap": int(
                        any(
                            i == key[0] and a < key[2] and b > key[1] and k == cat
                            for i, a, b, k in hits
                        )
                    ),
                }
            )
    assert len(rows) == 124
    write(out / "joined-boundaries.csv", rows)


def diagnose(base, mapped, out):
    labels = {x["id"]: x for x in lines(mapped)}
    units(base, labels, out)
    cases = Counter()
    cats = defaultdict(set)
    for uid, m in labels.items():
        for v in m["spans"]:
            for k in ["ALL", v["category"]] + (
                ["context"] if v["category"] in CATS else []
            ):
                cases[k, v["field"]] += 1
                cats[k].add(uid)
    supp = []
    for k in ["ALL", "context", *T.levels]:
        f = {
            key: cases[k, key] for key in ("from_name", "from_email", "subject", "body")
        }
        supp.append(
            dict(category=k, messages=len(cats[k]), support=sum(f.values()), **f)
        )
    write(out / "support.csv", supp)
    breakdown = []
    delta = []
    with (out / "native.csv").open() as f:
        raw = list(csv.DictReader(f))
    with (out / "exact-first.csv").open() as f:
        exact = list(csv.DictReader(f))
    combined = []
    for arm in ARMS:
        docs = [
            d
            for d in lines(out / "gold-vs-predictions.jsonl")
            if d["stage"] == "source" and d["arm"] == arm
        ]
        for comp in ["arm", "union"]:
            subsets = defaultdict(list)
            for d in docs:
                g = spans(d["gold"])
                p = spans(
                    [v for v in d["predicted"] if comp == "union" or v["origin"] == arm]
                )
                subsets[d["kind"]].append((g, p))
                if not labels[d["sample_id"]]["uncertain"]:
                    subsets["unambiguous_emails"].append((g, p))
                    subsets["unambiguous_context"].append(
                        ([v for v in g if v[2] in CATS], [v for v in p if v[2] in CATS])
                    )
            for k, data in subsets.items():
                typ = next(metrics(data))
                strict = next(
                    z
                    for z in native(data)
                    if z["category"] == "ALL" and z["scheme"] == "strict"
                )
                breakdown.append(
                    dict(
                        arm=arm,
                        component=comp,
                        subset=k,
                        documents=len(data),
                        native_correct=strict["correct"],
                        native_strict_f1=strict["f1"],
                        **typ,
                    )
                )
            for scope in ["all", "context"]:
                for cat in ["ALL", *(T.levels if scope == "all" else CATS)]:
                    key = {
                        "arm": arm,
                        "component": comp,
                        "stage": "source",
                        "scope": scope,
                        "category": cat,
                    }
                    a = [
                        v for v in raw if all(v[k] == value for k, value in key.items())
                    ]
                    t = next(
                        v
                        for v in exact
                        if all(v[k] == value for k, value in key.items())
                    )
                    row = dict(
                        **key,
                        support=t["gold"],
                        predicted=t["predicted"],
                        status="exercised" if int(t["gold"]) else "unexercised",
                    )
                    for name in ("strict", "exact", "partial", "ent_type"):
                        scheme = next((v for v in a if v["scheme"] == name), None)
                        for metric in ("precision", "recall", "f1"):
                            row[name + "_" + metric] = (
                                scheme[metric] if scheme and int(t["gold"]) else ""
                            )
                    row.update(
                        {
                            "first_" + k: t[k]
                            for k in (
                                "exact",
                                "partial",
                                "misclassified",
                                "missing",
                                "spurious",
                                "strict_precision",
                                "strict_recall",
                                "strict_f1",
                                "overlap_precision",
                                "overlap_recall",
                                "overlap_f1",
                            )
                        }
                    )
                    combined.append(row)
        for c in ["ALL", "context"]:
            rr = [v for v in lines(base / "predictions" / (arm + ".jsonl"))]
            counts = Counter()
            for r in rr:
                for d in r["documents"]:
                    if d["stage"] != "source":
                        continue
                    for p in d["predicted"]:
                        if c == "context" and p["category"] not in CATS:
                            continue
                        if p["category"] == "never":
                            counts["never_hits"] += 1
                        if p["origin"] == "metadata":
                            counts["metadata"] += 1
            delta.append(dict(arm=arm, scope=c, **counts))
    write(out / "source-scores.csv", combined, default="")
    write(out / "subsets.csv", breakdown)
    write(out / "source-detections.csv", delta)


if __name__ == "__main__":
    diagnose(*map(Path, sys.argv[1:]))
