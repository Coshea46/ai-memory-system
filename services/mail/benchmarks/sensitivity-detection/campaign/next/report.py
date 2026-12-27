"""Reconcile proposals, grounded annotations and actual stored/rendered positions."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import audit
import numpy as np
from assess import lines
from corpus import CATS
from fixture import labels
from mail.policy import SUMMARY
from mail.processing.parse import parse
from score import T, quantify, segment
from spans import metrics, native, spans
from study import write

from deck import cases
from jobs import sample


def detail(c, row):
    src = parse(c["mime"].encode()).sources
    truth = labels(c, src)
    seen = {(i, t) for i, t, text in row["views"] if text}
    parent = {s.locator: i for i, s in enumerate(src)}
    segs = [segment(s) for s in row.get("revision", {}).get("segments", [])]
    vis = defaultdict(set)
    ret = set()
    for n, s in enumerate(segs):
        summary = s.kind == SUMMARY
        if summary:
            e = s.evidence[0]
            owner = segs[e.segment]
            start = owner.source_start + e.start
        else:
            owner = s
            start = owner.source_start
        i = parent[owner.source_locator]
        for j in range(len(s.text)):
            k = (i, start + j)
            if not summary:
                ret.add(k)
            for t in range(4):
                if (n, t) in seen and T.restriction(s, j, j + 1) <= t:
                    vis[t, summary].add(k)
    pred = set()
    if row["scans"]:
        pred = {
            (i, x["start"], x["end"], x["category"])
            for i, group in enumerate(row["scans"][0]["spans"])
            for x in group
        }
    z = Counter()

    def mask(ranges):
        cover = Counter()
        for i, a, b, cat in ranges:
            for j in range(a, b):
                if src[i].text[j].isalnum():
                    cover[i, j] = max(cover[i, j], T.levels[cat])
        return cover

    expected = mask(truth)
    actual = mask(pred)
    z.update(
        char_gold=len(expected),
        char_pred=len(actual),
        char_intersection=len(expected.keys() & actual.keys()),
        char_adequate=sum(actual[k] >= v for k, v in expected.items()),
        char_undertier=sum(0 < actual[k] < v for k, v in expected.items()),
    )
    ledger = []
    for i, a, b, cat in truth:
        tier = T.levels[cat]
        deny = tier - 1
        pos = {(i, k) for k in range(a, b) if src[i].text[k].isalnum()}
        excerpt = pos & vis[deny, False]
        summary = pos & vis[deny, True]
        r = {
            "source": i,
            "start": a,
            "end": b,
            "category": cat,
            "tier": tier,
            "chars": len(pos),
            "retained": len(pos & ret),
            "protected": sum(actual[k] >= tier for k in pos),
            "exact": int((i, a, b, cat) in pred),
            "excerpt": len(excerpt),
            "summary": len(summary),
            "leaked": len(excerpt | summary),
        }
        ledger.append(r)
        z.update(
            covered_labels=int(r["protected"] == len(pos)),
            summary_only=int(bool(summary) and not excerpt),
            source_only=int(bool(excerpt) and not summary),
            both_paths=int(bool(summary and excerpt)),
            whole_claim_protected=int(cat in CATS and r["protected"] == len(pos)),
            never_total=int(cat == "never"),
            context_total=int(cat in CATS),
        )
    for t in range(4):
        z[f"exposed_chars_t{t}"] = len(
            {p for p, v in expected.items() if v > t} & (vis[t, False] | vis[t, True])
        )
    z["benign_email"] = int(not truth)
    z["false_permanent"] = int(not truth and 4 in actual.values())
    z["completely_withheld"] = int(not truth and not vis[0, False] and not vis[0, True])
    for trace in row["trace"]:
        for k, v in trace["outputs"].items():
            if v.get("abstain"):
                z[k + "_scopes"] += len(v["abstain"])
                z["abstained"] = 1
    return z, ledger


def evaluate(p, folder):
    split = p.name.split(".")[1]
    run = p.stem
    cfg, *rows = lines(p)
    meta = {c["id"]: c for c in cases(split)}
    results = audit.evaluate(p)
    ann = p.with_suffix(".annotations.jsonl")
    docs = list(lines(ann))
    with ann.open("w") as f:
        for d in docs:
            d.update(
                model_config=cfg["config"],
                generation="SD-02 joint" if d["arm"] != "qwen" else "main separate",
            )
            for item in d["gold"] + d["predicted"]:
                assert d["text"][item["start"] : item["end"]] == item["text"]
            print(json.dumps(d, ensure_ascii=False), file=f)
    group = defaultdict(list)
    for d in docs:
        if not d["scanned"]:
            continue
        for part in ("arm", "union"):
            g = spans([x for x in d["gold"] if x["category"] in CATS])
            h = spans(
                [
                    x
                    for x in d["predicted"]
                    if x["category"] in CATS
                    and (part == "union" or x["origin"] == d["arm"])
                ]
            )
            group[d["stage"], part].append((g, h))
    for name, fn in [("native", native), ("typed", metrics)]:
        write(
            folder / (run + ".claims-" + name + ".csv"),
            [
                dict(stage=s, component=z, **r)
                for (s, z), data in group.items()
                for r in fn(data)
            ],
        )
    by = []
    ledger = []
    extra = Counter()
    for row in rows:
        c = meta[row["id"]]
        stats, contributions = quantify(row)
        stats["never_exposed"] = contributions.get("never", {}).get("leak", 0)
        stats.update(audit.availability(c, row))
        z, l = detail(c, row)
        extra.update(z)
        assert sum(int(r["leaked"] > 0) for r in l) == stats["leak"]
        for r in l:
            ledger.append(dict(id=row["id"], **r))
        by.append(
            dict(id=row["id"], topic=c["topic"], family=c["family"], **stats, **z)
        )
    if ledger:
        write(folder / (run + ".ranges.csv"), ledger)
    write(folder / (run + ".cases.csv"), by)
    if cfg["config"]["ranks"]:
        assert len(rows) == len(meta)
    else:
        assert [r["id"] for r in rows] == [list(meta)[i] for i in sample(split)]
    return dict(**results, **extra), by


def paired(data, folder):
    result = []
    for name, rows in data.items():
        split = name.split(".")[1]
        if split not in ("final", "repeat", "probe", "transfer2") or not name.endswith(
            ".rank"
        ):
            continue
        keys = sorted({r["family"] for r in rows})
        idx = np.random.default_rng(2712).integers(len(keys), size=(10000, len(keys)))

        def grp(rows, key, keys=keys):
            return np.asarray(
                [sum(r.get(key, 0) for r in rows if r["family"] == k) for k in keys]
            )

        for ref in ("fixed", "mini+access", "conservative"):
            if name.startswith(ref + "."):
                continue
            base = data.get(ref + "." + split + ".rank")
            if not base:
                continue
            for k, n in [
                ("leak", "gold"),
                ("context_leak", "context_total"),
                ("never_stored", "never_total"),
                ("useful_public_t0", "useful_public"),
                ("body_available", "body_public"),
                ("negative_body_unavailable", "benign_email"),
            ]:
                d = grp(rows, k) - grp(base, k)
                den = grp(rows, n)
                assert np.array_equal(den, grp(base, n))
                denom = den[idx].sum(1)
                valid = denom > 0
                lo, hi = np.quantile(
                    d[idx].sum(1)[valid] / denom[valid], [0.025, 0.975]
                )
                result.append(
                    {
                        "run": name,
                        "ref": ref,
                        "metric": k,
                        "change": d.sum(),
                        "n": den.sum(),
                        "delta": d.sum() / den.sum(),
                        "lo": lo,
                        "hi": hi,
                    }
                )
    if result:
        write(folder / "paired.csv", result)


def main(paths):
    audit.batch = cases
    table = []
    data = {}
    folder = paths[0].parent
    for p in paths:
        res, values = evaluate(p, folder)
        table.append(res)
        data[p.stem] = values
    write(folder / "results.csv", table)
    paired(data, folder)


if __name__ == "__main__":
    main(sorted(Path(p) for p in sys.argv[1:]))
