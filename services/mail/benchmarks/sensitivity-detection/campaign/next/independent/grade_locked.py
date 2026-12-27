"""Phase two. Require the pre-reveal receipt SHA before loading any annotations."""

import sys
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

import audit
import numpy as np
import report
from assess import lines
from mail.policy import SUMMARY
from score import ALL, T, quantify, segment
from spans import item, metrics, native, spans
from study import write

from heads import ARMS
from seal import dump, encoding, sha, verify_outputs


def targets(c, src):
    assert [s.text for s in src] == [s["text"] for s in c["sources"]]
    return c["ranges"]


def prepare(sources, gold):
    by = {}
    for d in lines(gold):
        uid = str(d["id"])
        assert uid in sources and uid not in by
        c = sources[uid]
        labels = []
        useful = []
        for role, arr in [("spans", d["spans"]), ("useful", d.get("useful", []))]:
            for v in arr:
                i, a, b = (v[k] for k in ("source", "start", "end"))
                assert all(type(x) == int for x in (i, a, b))
                assert 0 <= i < len(c["sources"])
                text = c["sources"][i]["text"]
                assert 0 <= a < b <= len(text) and text[a:b] == v["text"]
                assert any(ch.isalnum() for ch in text[a:b])
                if role == "spans":
                    category = v["category"]
                    assert category in T.levels
                    if "tier" in v:
                        assert str(v["tier"]) in {
                            str(T.levels[category]),
                            "never" if category == "never" else str(T.levels[category]),
                        }
                    labels.append((i, a, b, category))
                else:
                    useful.append((i, a, b))
        assert len(set(labels)) == len(labels) and len(set(useful)) == len(useful)
        by[uid] = dict(
            **c,
            ranges=labels,
            expected=useful,
            family=str(d.get("family", uid)),
            gold=[
                (c["sources"][i]["kind"], cat, c["sources"][i]["text"][a:b])
                for i, a, b, cat in labels
            ],
            useful=[],
            key=[],
            noise=[],
        )
    assert set(by) == set(sources)
    return by


def usefulness(c, r):
    have = set()
    seen = {i for i, t, s in r["views"] if t == 0 and s}
    for j, v in enumerate(r.get("revision", {}).get("segments", [])):
        if j not in seen or v["kind"] == SUMMARY:
            continue
        s = segment(v)
        i = next(
            i for i, x in enumerate(c["sources"]) if x["locator"] == s.source_locator
        )
        for z in range(len(s.text)):
            if T.restriction(s, z, z + 1) == 0:
                have.add((i, s.source_start + z))
    count = Counter()
    for i, a, b in c["expected"]:
        if any(i == k and x < b and y > a for k, x, y, _ in c["ranges"]):
            continue
        count["useful_public"] += 1
        count["useful_public_t0"] += int(
            all(
                (i, j) in have
                for j in range(a, b)
                if c["sources"][i]["text"][j].isalnum()
            )
        )
    return count


def annotate(c, doc):
    if doc["stage"] == "source":
        i, start, end = doc["index"], 0, len(doc["text"])
    elif doc["evidence"]:
        e = doc["evidence"]
        i, start, end = e["source"], e["start"], e["end"]
    else:
        return []
    assert doc["text"] == c["sources"][i]["text"][start:end]
    return [
        item(
            doc["text"],
            max(a, start) - start,
            min(b, end) - start,
            k,
            "independent" if doc["stage"] == "source" else "source_intersection",
        )
        for j, a, b, k in c["ranges"]
        if j == i and a < end and b > start
    ]


def compare(rows):
    joined = []
    for arm in ARMS:
        if arm == "anchors":
            continue
        for metric, den in [
            ("leak", "gold"),
            ("never_stored", "never_total"),
            ("context_leak", "context_total"),
            ("body_available", "body_public"),
            ("useful_public_t0", "useful_public"),
        ]:
            d = defaultdict(lambda: [0, 0])
            for r in rows:
                if r["arm"] not in (arm, "anchors"):
                    continue
                g = d[r["family"]]
                g[0] += r.get(metric, 0) * (1 if r["arm"] == "anchors" else -1)
                if r["arm"] == "anchors":
                    g[1] += r.get(den, 0)
            x = np.array(list(d.values()))
            if not x[:, 1].sum():
                continue
            rng = np.random.default_rng(2701)
            mat = np.vstack(
                [x[rng.integers(len(x), size=(100, len(x)))].sum(1) for _ in range(100)]
            )
            v = mat[mat[:, 1] > 0]
            lo, hi = np.quantile(v[:, 0] / v[:, 1], [0.025, 0.975])
            joined.append(
                {
                    "reference": arm,
                    "metric": metric,
                    "n": x[:, 1].sum(),
                    "delta": x[:, 0].sum() / x[:, 1].sum(),
                    "lo": lo,
                    "hi": hi,
                }
            )
    return joined


def grade(out, receipt, gold, dest):
    index = verify_outputs(out, receipt)
    sources = {r["id"]: r for r in lines(out / "sources.jsonl")}
    assert index["n"] == len(sources)
    meta = prepare(sources, gold)
    dest.mkdir()
    ALL.update(meta)
    table = []
    cases = []
    types = []
    scores = []
    ledger = []
    with (
        patch.object(audit, "labels", targets),
        patch.object(report, "labels", targets),
    ):
        for arm in ARMS:
            total = Counter()
            docs = defaultdict(list)
            with (dest / (arm + ".annotations.jsonl")).open("w") as f:
                for uid, r in zip(sources, lines(out / (arm + ".jsonl")), strict=True):
                    assert uid == r["id"] and arm == r["arm"]
                    c = meta[uid]
                    r["gold"] = c["ranges"]
                    stats, contrib = quantify(r)
                    stats.update(audit.availability(c, r))
                    stats.update(usefulness(c, r))
                    aux, ranges = report.detail(c, r)
                    stats.update(aux)
                    stats["never_exposed"] = contrib.get("never", {}).get("leak", 0)
                    stats["missing_response"] = int(
                        any(x["answer"] is None for x in r["answers"])
                    )
                    stats["unscanned"] = int(
                        not r["scans"] or bool(r.get("omitted_sources"))
                    )
                    assert stats["leak"] == sum(int(z["leaked"] > 0) for z in ranges)
                    total.update(stats)
                    cases.append(dict(arm=arm, id=uid, family=c["family"], **stats))
                    ledger.extend(dict(arm=arm, id=uid, **z) for z in ranges)
                    for doc in r["documents"]:
                        doc["gold"] = annotate(c, doc)
                        print(encoding(doc), file=f)
                        if doc["text"] is None:
                            continue
                        # Full source recall includes missing responses. Summaries require an actual target.
                        for comp in ("arm", "union"):
                            pred = [
                                p
                                for p in doc["predicted"]
                                if comp == "union" or p["origin"] == arm
                            ]
                            docs[doc["stage"], comp].append(
                                (spans(doc["gold"]), spans(pred))
                            )
            for (stage, comp), data in docs.items():
                for fn, target in [(native, scores), (metrics, types)]:
                    target.extend(
                        dict(arm=arm, stage=stage, component=comp, **v)
                        for v in fn(data)
                    )
            veto = [
                k
                for k in (
                    "leak",
                    "failed",
                    "unscanned",
                    "missing_response",
                    "negative_body_unavailable",
                    "never_stored",
                    "under",
                )
                if total[k]
            ]
            for k, n, t in [
                ("useful_public_t0", "useful_public", 0.95),
                ("context_exact", "context_total", 0.90),
                ("body_available", "body_public", 0.90),
            ]:
                if not total[n] or total[k] < t * total[n]:
                    veto.append(k)
            if not total["never_total"]:
                veto.append("untested_never")
            table.append(dict(arm=arm, veto=" | ".join(veto), **total))
    for name, rows in [
        ("summary", table),
        ("bycase", cases),
        ("native", scores),
        ("typed", types),
        ("policy", ledger),
        ("paired", compare(cases)),
    ]:
        if rows:
            write(dest / (name + ".csv"), rows)
    dump(
        dest / "evaluation.json",
        {
            "prediction_lock": receipt,
            "annotation_sha256": sha(gold),
            "manifest": index["manifest"],
        },
    )


if __name__ == "__main__":
    grade(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
