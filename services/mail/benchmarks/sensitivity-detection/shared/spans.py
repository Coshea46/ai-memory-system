"""Export accepted detections, authoritative character labels and NER diagnostics."""

import csv
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from mail.processing.parse import parse
from mail.processing.pipeline import locate

from aggregate import read_run
from assets import REVISIONS
from score import ALL, T, quantify


def item(text, a, b, cat, origin):
    assert 0 <= a < b <= len(text) and cat in T.levels
    return {
        "start": a,
        "end": b,
        "text": text[a:b],
        "category": cat,
        "tier": "never" if cat == "never" else T.levels[cat],
        "origin": origin,
    }


def records(run, cfg, row):
    quantify(row)
    case = ALL[row["id"]]
    config = cfg["config"]
    arm = config["arm"]
    base = {
        "sample_id": row["id"],
        "run": run,
        "split": config["split"],
        "arm": arm,
        "model": "fastino/gliner2.5-" + arm + "-v1"
        if arm in ("small", "base")
        else "Qwen3.5-2B-Q4_K_M",
        "checkpoint_revision": REVISIONS.get(
            arm, "f6d5376be1edb4d416d56da11e5397a961aca8ae"
        ),
        "mail_commit": "4621c0a8edab522ad924fe157b3a2a223f082b85",
        "taxonomy": T.version,
        "threads": int(cfg["threads"]),
        "context": config["ctx"],
        "thinking": config["think"] if arm in ("main", "ids") else None,
        "threshold": config["threshold"] if arm in ("small", "base") else None,
        "selection": "replayed" if config.get("ranks") else "live",
        "job_status": row["status"],
    }
    docs = parse(case["mime"].encode()).sources
    segments = row.get("revision", {}).get("segments", [])
    from fixture import labels

    gold = labels(case, docs)
    scans = row["scans"]
    for stage in ["source", "summary"]:
        available = [
            s
            for s in scans
            if (s["sources"][0]["kind"] == "summary_statement") == (stage == "summary")
        ]
        assert len(available) <= 1
        scan = available[0] if available else None
        if not scan and stage == "summary":
            yield dict(
                **base,
                stage=stage,
                index=None,
                kind=None,
                locator=None,
                text=None,
                scanned=False,
                blocked=None,
                gold=[],
                predicted=[],
                evidence=None,
                retained=False,
                published=[],
            )
            continue
        sources = scan["sources"] if scan else [asdict(x) for x in docs]
        for i, s in enumerate(sources):
            text = s["text"]
            if stage == "source":
                assert s == asdict(docs[i])
                parent = i
                start = 0
                end = len(text)
                retained = any(
                    v["source_locator"] == s["locator"]
                    for v in row.get("revision", {}).get("segments", [])
                )
            else:
                # Mail only sends uniquely grounded statements for rechecking.
                choices = [
                    (j, *loc)
                    for j, x in enumerate(docs)
                    if x.kind in {"subject", "body_excerpt", "attachment_excerpt"}
                    and (loc := locate(x.text, text)) is not None
                ]
                assert len(choices) == 1, (row["id"], i, "ambiguous summary")
                parent, start, end = choices[0]
                retained = any(
                    v["kind"] == "summary_statement" and v["text"] == text
                    for v in row.get("revision", {}).get("segments", [])
                )
            targets = [
                item(
                    text,
                    max(a, start) - start,
                    min(b, end) - start,
                    cat,
                    "authored" if stage == "source" else "source_intersection",
                )
                for j, a, b, cat in gold
                if j == parent and a < end and b > start
            ]
            hits = (
                [
                    item(text, v["start"], v["end"], v["category"], v["detector"])
                    for v in scan["spans"][i]
                ]
                if scan
                else []
            )
            published = [
                {
                    "ordinal": ordinal,
                    "text": v["text"],
                    "source_start": v["source_start"],
                    "source_end": v["source_end"],
                    "evidence": v["evidence"],
                    "views": {
                        str(level): value
                        for index, level, value in row["views"]
                        if index == ordinal
                    },
                }
                for ordinal, v in enumerate(segments)
                if (
                    v["source_locator"] == s["locator"]
                    if stage == "source"
                    else v["kind"] == "summary_statement" and v["text"] == text
                )
            ]
            assert bool(published) == retained
            yield dict(
                **base,
                stage=stage,
                index=i,
                published=published,
                kind=s["kind"],
                locator=s["locator"],
                text=text,
                scanned=bool(scan),
                blocked=i in scan["blocked"] if scan else None,
                gold=targets,
                predicted=hits,
                evidence={
                    "source": parent,
                    "locator": docs[parent].locator,
                    "start": start,
                    "end": end,
                }
                if stage == "summary"
                else None,
                retained=retained,
            )


def spans(raw, component="union"):
    return sorted(
        {
            (s["start"], s["end"], s["category"])
            for s in raw
            if component == "union"
            or s["origin"] == "qwen"
            or s["origin"].startswith("gliner-")
        }
    )


def overlap(a, b):
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def pair(left, right, same):
    # Maximum-cardinality bipartite matching within this phase. Prefer a
    # larger intersection first, break ties by coordinates, then category.
    adj = {
        a: sorted(
            [b for b in right if (a[2] == b[2]) == same and overlap(a, b) > 0],
            key=lambda b: (-overlap(a, b), b),
        )
        for a in sorted(left)
    }
    used = {}

    def augment(a, visited):
        for b in adj[a]:
            if b in visited:
                continue
            visited.add(b)
            if b not in used or augment(used[b], visited):
                used[b] = a
                return True
        return False

    for a in adj:
        augment(a, set())
    assert len(used) == len(set(used.values()))
    return [(a, b) for b, a in used.items()]


def match(gold, pred):
    left, right = set(gold), set(pred)
    exact = left & right
    left -= exact
    right -= exact
    pairs = [("exact", x, x) for x in sorted(exact)]
    for same, kind in [(True, "partial"), (False, "wrong_type")]:
        for a, b in pair(left, right, same):
            pairs.append((kind, a, b))
            left.remove(a)
            right.remove(b)
    pairs.extend(("missing", x, None) for x in sorted(left))
    pairs.extend(("spurious", None, x) for x in sorted(right))
    assert len(gold) == sum(a is not None for _, a, _ in pairs)
    assert len(pred) == sum(b is not None for _, _, b in pairs)
    return pairs


def metrics(documents):
    counts = defaultdict(Counter)
    for truth, preds in documents:
        for outcome, g, p in match(truth, preds):
            for label in ("ALL", *sorted({x[2] for x in (g, p) if x})):
                c = counts[label]
                expected = g is not None and label in ("ALL", g[2])
                predicted = p is not None and label in ("ALL", p[2])
                c["gold"] += expected
                c["predicted"] += predicted
                if outcome == "wrong_type":
                    c["misclassified"] += expected
                    c["wrong_in"] += predicted
                else:
                    c[outcome] += 1
    for label in ["ALL", *sorted(T.levels)]:
        c = counts[label]
        assert (
            c["gold"] == c["exact"] + c["partial"] + c["misclassified"] + c["missing"]
        )
        assert (
            c["predicted"] == c["exact"] + c["partial"] + c["wrong_in"] + c["spurious"]
        )
        result = {
            k: c[k]
            for k in [
                "gold",
                "predicted",
                "exact",
                "partial",
                "misclassified",
                "wrong_in",
                "missing",
                "spurious",
            ]
        }
        for mode, hits in [
            ("strict", c["exact"]),
            ("overlap", c["exact"] + c["partial"]),
        ]:
            for m, n, d in [
                ("precision", hits, c["predicted"]),
                ("recall", hits, c["gold"]),
                ("f1", 2 * hits, c["predicted"] + c["gold"]),
            ]:
                result[mode + "_" + m] = round(n / d, 6) if d else ""
        yield dict(category=label, **result)


def native(documents):
    from nervaluate import Evaluator

    def convert(doc):
        return [{"label": c, "start": a, "end": b - 1} for a, b, c in doc]

    truth = [convert(t) for t, _ in documents]
    pred = [convert(p) for _, p in documents]
    results = Evaluator(
        truth, pred, tags=sorted(T.levels), loader="dict", min_overlap_percentage=1.0
    ).evaluate()
    for cat, schemes in [
        ("ALL", results["overall"]),
        *sorted(results["entities"].items()),
    ]:
        for name, r in schemes.items():
            assert r.correct + r.partial <= min(r.possible, r.actual)
            yield dict(category=cat, scheme=name, **asdict(r))


def validate():
    # Includes a 1-character span, adjacency without overlap, same-label
    # partial overlap, a wrong label at exact boundaries and an empty row.
    sample = [
        (
            [(0, 1, "name"), (2, 6, "phone"), (7, 9, "email"), (10, 13, "never")],
            [(0, 1, "name"), (3, 6, "phone"), (7, 9, "health"), (13, 15, "finance")],
        ),
        ([], []),
    ]
    a = next(metrics(sample))
    result = {r["scheme"]: r for r in native(sample) if r["category"] == "ALL"}
    for name, points in [
        ("strict", 1),
        ("ent_type", 2),
        ("exact", 2),
        ("partial", 2.5),
    ]:
        r = result[name]
        assert r["possible"] == r["actual"] == 4 and r["missed"] == r["spurious"] == 1
        assert abs(r["f1"] - points / 4) < 1e-10
    assert (
        a["strict_f1"] == result["strict"]["f1"]
        and a["overlap_f1"] == result["ent_type"]["f1"]
    )
    assert a["misclassified"] == a["missing"] == a["spurious"] == a["partial"] == 1
    nested = [
        (
            [(0, 10, "health"), (3, 5, "meeting_time")],
            [(0, 1, "name"), (0, 10, "health"), (3, 5, "meeting_time")],
        )
    ]
    assert next(metrics(nested))["exact"] == 2
    assert (
        next(
            r
            for r in native(nested)
            if r["category"] == "ALL" and r["scheme"] == "strict"
        )["correct"]
        < 2
    )
    assert (
        next(metrics([([(0, 10, "health")], [(0, 5, "health"), (3, 8, "health")])]))[
            "partial"
        ]
        == 1
    )


def export(src, dest):
    validate()
    dest.mkdir(exist_ok=True, parents=True)
    groups = defaultdict(list)
    with (dest / "annotations.jsonl").open("w") as out:
        for run in [
            "baseline",
            "optimised",
            "optimised2",
            "small-paired",
            "base-paired",
            "main-confirm",
            "ids-confirm",
            "small-confirm",
            "base-confirm",
        ]:
            cfg, rows = read_run(src / (run + ".jsonl"))
            for row in rows:
                for doc in records(run, cfg, row):
                    doc["alignment"] = {}
                    if doc["scanned"]:
                        for component in ["union", "model"]:
                            key = (doc["split"], doc["arm"], doc["stage"], component)
                            pair_docs = (
                                spans(doc["gold"]),
                                spans(doc["predicted"], component),
                            )
                            groups[key].append(pair_docs)
                            doc["alignment"][component] = [
                                {"outcome": kind, "gold": g, "predicted": p}
                                for kind, g, p in match(*pair_docs)
                            ]
                    print(json.dumps(doc, ensure_ascii=False), file=out)
    for name, func in [("span-scores", metrics), ("nervaluate", native)]:
        with (dest / (name + ".csv")).open("w") as fp:
            writer = None
            for (split, arm, stage, component), docs in groups.items():
                for result in func(docs):
                    row = dict(
                        split=split,
                        arm=arm,
                        stage=stage,
                        component=component,
                        documents=len(docs),
                        **result,
                    )
                    if writer is None:
                        writer = csv.DictWriter(
                            fp, fieldnames=list(row), lineterminator="\n"
                        )
                        writer.writeheader()
                    writer.writerow(row)


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
