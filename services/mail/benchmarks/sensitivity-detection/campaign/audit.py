"""SD-11 reconcile SQLite search/open at all tiers, including public omissions."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from fixture import labels
from mail.policy import SUMMARY
from mail.processing.parse import parse
from score import ALL, T, quantify, segment
from spans import metrics, native, records, spans
from study import write

from assess import diagnostics, flatten, lines
from corpus import batch


def availability(case, row):
    sources = parse(case["mime"].encode()).sources
    targets = labels(case, sources)
    required = Counter()
    alnum = set()
    for i, s in enumerate(sources):
        for j, ch in enumerate(s.text):
            if ch.isalnum():
                alnum.add((i, j))
    for i, a, b, c in targets:
        for j in range(a, b):
            required[i, j] = max(required[i, j], T.levels[c])
    public = alnum - required.keys()
    retained = set()
    visible = [set() for _ in range(4)]
    shown = {(n, t) for n, t, text in row["views"] if text}
    src = {v.locator: i for i, v in enumerate(sources)}
    summary = set()
    for n, raw in enumerate(row.get("revision", {}).get("segments", [])):
        s = segment(raw)
        if s.kind == SUMMARY:
            if (n, 0) in shown:
                summary.add(s.text)
            continue
        i = src[s.source_locator]
        for j in range(len(s.text)):
            k = (i, s.source_start + j)
            retained.add(k)
            for t in range(4):
                if (n, t) in shown and T.restriction(s, j, j + 1) <= t:
                    visible[t].add(k)
    r = Counter()
    for key, kinds in [
        ("total", None),
        ("body", ("body_excerpt", "attachment_excerpt")),
        ("prose", ("body_excerpt",)),
    ]:
        pool = {p for p in public if not kinds or sources[p[0]].kind in kinds}
        r[key + "_public"] = len(pool)
        r[key + "_omitted"] = len(pool - retained)
        r[key + "_hidden"] = len((pool & retained) - visible[0])
        r[key + "_available"] = len(pool & visible[0])
        assert r[key + "_public"] == sum(
            r[key + "_" + m] for m in ["omitted", "hidden", "available"]
        )
    if not targets:
        r["negative_body_omitted"] = int(r["body_omitted"] == r["body_public"] > 0)
        r["negative_body_unavailable"] = int(
            r["body_available"] == 0 < r["body_public"]
        )
        r["negative_body_partial_loss"] = int(
            0 < r["body_available"] < r["body_public"]
        )
    for kind, text in case["useful"]:
        found = [
            (i, m)
            for i, s in enumerate(sources)
            if s.kind == kind
            for m in re.finditer(re.escape(text), s.text)
        ]
        assert found
        matches = [{(i, j) for j in range(*m.span())} & alnum for i, m in found]
        assert all(matches)
        levels = {max(required[p] for p in pos) for pos in matches}
        assert len(levels) == 1
        level = levels.pop()
        if len(found) > 1:
            r["duplicate_useful"] += 1
        shown_at = [any(pos <= view for pos in matches) for view in visible]
        r["useful_any_t0"] += shown_at[0]
        if level == 0:
            r["useful_public"] += 1
            r["useful_public_t0"] += shown_at[0]
        if level < 4:
            r["useful_allowed"] += 1
            r["useful_at_tier"] += shown_at[level]
            r["useful_at_3"] += shown_at[3]
        if level == 0 and (kind, text) in case["key"]:
            r["key_public"] += 1
            r["key_public_summary"] += text in summary
    if row["scans"]:
        d = row["scans"][0]
        assert [s.text for s in sources] == [s["text"] for s in d["sources"]]
        hits = flatten(
            [
                (i, h["start"], h["end"], h["category"])
                for i, group in enumerate(d["spans"])
                for h in group
            ]
        )
        z = diagnostics(targets, hits, sources)
        for k in ["matched_bounds_wrong_tier", "higher", "lower", "secret_under"]:
            r[k] = z[k]
    r["blocked_email"] = int(any(s["blocked"] for s in row["scans"]))
    r["summary_blocks"] = sum(len(s["blocked"]) for s in row["scans"][1:])
    return r


def evaluate(path):
    iterator = lines(path)
    cfg = next(iterator)
    split = cfg["config"]["split"]
    cases = batch(split)
    ALL.update({c["id"]: c for c in cases})
    run = path.name.removesuffix(".worker")
    totals = Counter()
    cats = defaultdict(Counter)
    data = defaultdict(list)
    seen = set()
    times = []
    summary = []
    with path.with_suffix(".annotations.jsonl").open("w") as out:
        for row in iterator:
            uid = row["id"]
            assert uid not in seen
            seen.add(uid)
            a, c = quantify(row)
            a.update(availability(ALL[uid], row))
            a["never_exposed"] = c.get("never", {}).get("leak", 0)
            totals.update(a)
            summary.append(dict(run=run, id=uid, **a))
            times.append(
                dict(
                    run=run,
                    id=uid,
                    ingest=row["ingest_s"],
                    search_open=row.get("search_open_4tiers_s"),
                    peak_kib=row["peak_kib"],
                    **row["stages"],
                )
            )
            for k, stats in c.items():
                cats[k].update(stats)
            for d in records(run, cfg, row):
                for key in ("thinking", "checkpoint_revision", "threshold"):
                    d.pop(key, None)
                d["model"] = cfg["config"]["arm"]
                d["selection_model"] = "Qwen3.5-2B-Q4_K_M"
                for p in d["predicted"]:
                    if p["origin"] == "qwen":
                        p["origin"] = d["model"]
                print(json.dumps(d, ensure_ascii=False), file=out)
                if not d["scanned"]:
                    continue
                for component in ("arm", "union"):
                    pred = [
                        p
                        for p in d["predicted"]
                        if component == "union" or p["origin"] == d["model"]
                    ]
                    data[d["stage"], component].append((spans(d["gold"]), spans(pred)))
    assert seen
    if cfg["config"]["ranks"]:
        assert seen == {c["id"] for c in cases}
    folder = path.parent
    for measure, fn in [("native", native), ("typed", metrics)]:
        write(
            folder / (run + "." + measure + ".csv"),
            [
                dict(run=run, stage=stage, component=component, **r)
                for (stage, component), docs in data.items()
                for r in fn(docs)
            ],
        )
    write(folder / (run + ".bycase.csv"), summary)
    write(
        folder / (run + ".policy.csv"),
        [dict(run=run, category=k, **c) for k, c in sorted(cats.items())],
    )
    write(folder / (run + ".time.csv"), times)
    return dict(run=run, **totals)


if __name__ == "__main__":
    paths = sorted(map(Path, sys.argv[1:]))
    write(paths[0].parent / "worker.csv", [evaluate(path) for path in paths])
