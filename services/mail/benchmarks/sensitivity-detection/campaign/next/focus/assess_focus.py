"""Re-use SD-19 policy scoring for every worker. Record actual selector separately."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

import audit
import report
from assess import lines
from fixture import labels
from mail.policy import SUMMARY
from mail.processing.parse import parse
from score import T
from study import write
from verify import fixed

from data import cases, sample


def table(p):
    return list(csv.DictReader(p.open()))


def measure(out):
    report.cases = cases
    report.sample = sample
    audit.batch = cases
    results = []
    native = []
    typed = []
    data = {}
    seen = {}
    flows = []
    for p in sorted(out.glob("*.worker")):
        if len(sys.argv) > 2 and p.name.split(".")[1] not in sys.argv[2:]:
            continue
        res, by = report.evaluate(p, out)
        data[p.stem] = by
        cfg, *rows = lines(p)
        meta = cfg["config"]
        split = meta["split"]
        arm = meta["detector"]
        selector = meta["selector"]
        inputs = {c["id"]: c for c in cases(split)}
        details = list(lines(p.with_suffix(".annotations.jsonl")))
        for d in details:
            d["generation"] = (
                "bounded extractive" if selector == "bounded" else "SD-02 joint"
            )
            d["selection"] = (
                "deterministic"
                if selector == "bounded"
                else "replayed"
                if meta["cached_selection"]
                else "live"
            )
            if selector == "bounded":
                d["selection_model"] = None
        with p.with_suffix(".annotations.jsonl").open("w") as f:
            for d in details:
                print(json.dumps(d, ensure_ascii=False), file=f)
        for ext, arr in (("native", native), ("typed", typed)):
            arr.extend(
                r
                for r in table(p.with_suffix("." + ext + ".csv"))
                if r["category"] == "ALL"
            )
        flow = Counter()
        extra = Counter()
        for r in rows:
            k = r["id"]
            if r["scans"]:
                seen.setdefault(k, fixed(r))
                assert fixed(r) == seen[k]
            c = inputs[k]
            s = parse(c["mime"].encode()).sources
            g = labels(c, s)
            pos = {(i, j) for i, a, b, _ in g for j in range(a, b)}
            target = set()
            for kind, t in c["useful"]:
                for i, v in enumerate(s):
                    if v.kind == kind and t in v.text:
                        start = v.text.index(t)
                        target.update(
                            (i, j)
                            for j in range(start, start + len(t))
                            if (i, j) not in pos and v.text[j].isalnum()
                        )
            kept = set()
            available = set()
            published = {(z, level) for z, level, text in r["views"] if text}
            for j, z in enumerate(r.get("revision", {}).get("segments", [])):
                if z["kind"] != SUMMARY:
                    seg = report.segment(z)
                    i = next(
                        i
                        for i, doc in enumerate(s)
                        if doc.locator == seg.source_locator
                    )
                    for a in range(len(seg.text)):
                        pt = (i, seg.source_start + a)
                        kept.add(pt)
                        if (j, 0) in published and T.restriction(seg, a, a + 1) == 0:
                            available.add(pt)
            extra.update(
                useful_chars=len(target),
                useful_kept=len(kept & target),
                useful_visible=len(available & target),
                useful_hidden=len((kept & target) - available),
                other_kept=sum(
                    s[i].kind == "body_excerpt"
                    and s[i].text[j].isalnum()
                    and (i, j) not in pos
                    and (i, j) not in target
                    for i, j in kept
                ),
                vectors=r["view_shape"][0],
                embedding_bytes=r["view_shape"][1],
                view_bytes=r["view_shape"][2],
            )
            if not r["trace"]:
                continue
            v = r["trace"][0]["outputs"]
            truth = {tuple(t) for t in g if t[-1] == "never"}
            if "role" in v:
                vals = v["role"]
                raw = [t for u in vals["units"] for t in u["candidates"]]
                offered = {
                    tuple(t["span"])
                    for t in raw
                    if arm == "wide" or t["roles"] != ["window"]
                }
            elif "value" in v:
                vals = v["value"]
                offered = {tuple(t["span"]) for t in vals["scores"]} | {
                    tuple(t)
                    for u in r["trace"][0].get("purpose", [])
                    for t in u["extra"]
                }
            else:
                continue
            hits = {tuple(t) for t in vals["hits"]}
            blocks = {tuple(t) for t in vals["abstain"]}
            assert hits <= offered
            flow.update(
                gold=len(truth),
                proposed=len(offered),
                proposed_exact=len(truth & offered),
                accepted=len(hits),
                accepted_exact=len(truth & hits),
                fallback=len(blocks),
                false_message=int(not truth and bool(hits | blocks)),
            )
            for name, masks in [("resolved", hits), ("protected", hits | blocks)]:
                for i, a, b, _ in truth:
                    ok = all(
                        any(z == i and l <= j < h for z, l, h, _ in masks)
                        for j in range(a, b)
                        if s[i].text[j].isalnum()
                    )
                    flow[name] += int(ok)
        results.append(dict(**res, **extra))
        if flow:
            flows.append(dict(run=p.stem, **flow))
        print(p.stem, flush=True)
    for name, arr in (
        ("results", results),
        ("native", native),
        ("typed", typed),
        ("flow", flows),
    ):
        if arr:
            write(out / (name + ".csv"), arr)


if __name__ == "__main__":
    measure(Path(sys.argv[1]))
