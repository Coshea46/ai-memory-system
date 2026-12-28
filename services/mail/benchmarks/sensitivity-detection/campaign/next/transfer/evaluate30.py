"""Score locked worker results by deck. Source labels, tier disclosure and usefulness stay distinct."""

import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import score
from grade_locked import annotate
from mail.policy import SUMMARY
from score import T, segment, verify_open
from spans import metrics, native, spans
from study import write

from features28 import CLAIMS
from intake import data, put, require

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "independent" / "evaluation")
)
from measure import account, group, interval, summary_uncertain


def reference(r):
    typed = [
        dict(x, text=x["quote"])
        for x in r["annotations"]
        if x["category"] != "uncertain"
    ]
    uncertain = [
        dict(x, text=x["quote"])
        for x in r["annotations"]
        if x["category"] == "uncertain"
    ]
    return {
        "id": r["id"],
        "sources": r["sources"],
        "spans": typed,
        "uncertain": uncertain,
        "ranges": [(x["source"], x["start"], x["end"], x["category"]) for x in typed],
        "useful": [
            dict(x, text=x["quote"])
            for x in r["public"]
            if any(c.isalnum() for c in x["quote"])
        ],
        "no_body_sensitivity": not any(x["field"] == "body" for x in typed + uncertain),
    }


def full_ranges(row, refs, ledger, utility):
    """Supplement the alphanumeric ledger with literal storage and eligibility."""
    segments = [segment(x) for x in row["revision"]["segments"]]
    index = {x["locator"]: i for i, x in enumerate(refs["sources"])}
    stored = set()
    visible = defaultdict(set)
    published = {(i, t) for i, t, v in row["views"] if v}
    for n, s in enumerate(segments):
        if s.kind == SUMMARY:
            e = s.evidence[0]
            origin, offset = segments[e.segment], e.start
        else:
            origin, offset = s, 0
        for j, _ in enumerate(s.text):
            point = index[origin.source_locator], origin.source_start + offset + j
            level = T.restriction(s, j, j + 1)
            if level < 4:
                stored.add(point)
            for t in range(4):
                if (n, t) in published and level <= t:
                    visible[t].add(point)
    for rec in ledger:
        if rec["category"] != "never":
            continue
        pos = {(rec["source"], j) for j in range(rec["start"], rec["end"])}
        rec["literal_stored"] = int(bool(stored & pos))
        rec["literal_count"] = len(stored & pos)
        for t in range(4):
            rec[f"literal_t{t}"] = int(bool(pos & visible[t]))
    utility["literal_never"] = sum(v.get("literal_stored", 0) for v in ledger)
    for x in refs.get("nonalpha", []):
        utility["nonalpha_public_intact"] += int(
            all((x["source"], j) in visible[0] for j in range(x["start"], x["end"]))
        )


def check(row, r):
    c = reference(r)
    require(row["id"] == c["id"], "input order")
    docs = row["documents"]
    require(
        [d["text"] for d in docs if d["stage"] == "source"]
        == [s["text"] for s in r["sources"]],
        "source mismatch",
    )
    for d in docs:
        d.update(
            arm=row["arm"],
            sample_id=row["id"],
            gold=annotate(c, d),
            uncertain=summary_uncertain(d, c["uncertain"]),
        )
    complete = row["status"] == "complete"
    if complete:
        segs = list(map(segment, row["revision"]["segments"]))
        verify_open(row, segs)
        score.ALL[row["id"]] = {
            "gold": [
                (r["sources"][i]["kind"], k, r["sources"][i]["text"][a:b])
                for i, a, b, k in c["ranges"]
            ],
            "useful": [],
            "key": [],
        }
        stats, _ = score.quantify(dict(row, gold=c["ranges"]))
    else:
        require(not row["views"], "failed yet visible")
        row = {**row, "revision": {"segments": []}}
        stats = Counter(failed=1)
    ledger, u = account(row, c)
    c["nonalpha"] = [x for x in r["public"] if not any(v.isalnum() for v in x["quote"])]
    full_ranges(row, c, ledger, u)
    require(u["literal_never"] >= stats["never_stored"], "missing recoverable value")
    require(r["sources"][2]["kind"] == "body_excerpt", "unexpected layout")
    u.update(
        {
            k: stats[k]
            for k in (
                "failed",
                "complete",
                "partial",
                "summary_partial",
                "summary_check",
                "summaries",
                "no_summary",
                "blocked_sources",
                "never_stored",
            )
        }
    )
    u["unsupported_public"] = len(r["public"]) - len(c["useful"])
    u["unscanned"] = sum(not d["scanned"] for d in docs if d["stage"] == "source")
    review = sum(
        len(x.get("abstain", []))
        for a in row["trace"]
        for x in a.get("outputs", {}).values()
        if isinstance(x, dict)
    )
    u.update(review=review, review_jobs=int(review > 0))
    if complete:
        require(
            stats["leak"]
            == sum(x["leak"] for x in ledger if x["category"] != "uncertain"),
            "disclosure disagreement",
        )
        require(
            stats["never_stored"]
            >= sum(
                x["recoverable_storage"] for x in ledger if x["category"] == "never"
            ),
            "storage disagreement",
        )
    return ledger, u


def evaluate(label_path, paths, dest):
    labels = list(data(label_path))
    dest.mkdir()
    tables = defaultdict(list)
    for path in paths:
        arm = path.stem
        rows = list(data(path))
        ledger = []
        tot = Counter()
        docs = []
        for x, r in zip(rows, labels, strict=True):
            require(x["arm"] == arm, "arm")
            q, u = check(x, r)
            ledger += q
            tot.update(u)
            docs.extend(x["documents"])
            tables["jobs"].append(
                dict(
                    id=x["id"],
                    arm=arm,
                    **u,
                    ingest_s=x["ingest_s"],
                    peak_kib=x["peak_kib"],
                    **{f"time_{k}": v for k, v in x["stages"].items()},
                )
            )
        put(dest / (arm + ".gold-pred.jsonl"), docs)
        tables["ranges"].extend(ledger)
        tables["utility"].append(dict(arm=arm, **tot))
        for cat in ["ALL", "context", *T.levels, "uncertain"]:
            chosen = [
                x
                for x in ledger
                if (cat == "ALL" and x["category"] != "uncertain")
                or (cat == "context" and x["category"] in CLAIMS)
                or x["category"] == cat
            ]
            for field in ("all", "subject", "body", "from_name", "from_email"):
                part = [x for x in chosen if field == "all" or x["field"] == field]
                tables["disclosure"].append(
                    group(part, {"arm": arm, "category": cat, "field": field})
                )
        families = {r["id"]: r["family_id"] for r in labels}
        buckets = defaultdict(list)
        for d in docs:
            if d["text"] is None:
                continue
            for comp in ("model", "union"):
                g = spans(d["gold"])
                p = spans(
                    [x for x in d["predicted"] if comp == "union" or x["origin"] == arm]
                )
                for scope in ("all", "context"):
                    pair = tuple(
                        [y for y in seq if scope == "all" or y[2] in CLAIMS]
                        for seq in (g, p)
                    )
                    for field in (
                        [d["stage"], d["kind"]]
                        if d["stage"] == "source" and d["kind"] != "sender"
                        else [d["stage"]]
                    ):
                        buckets[field, comp, scope].append(
                            (families[d["sample_id"]], pair)
                        )
        for (field, comp, scope), entries in buckets.items():
            key = {"arm": arm, "field": field, "component": comp, "scope": scope}
            pairs = [pair for _, pair in entries]
            for name, fn in [("native", native), ("exact-first", metrics)]:
                for row in fn(pairs):
                    if scope == "all" or row["category"] in ("ALL", *CLAIMS):
                        tables[name].append({**key, **row})
            if field == "source":
                byfamily = defaultdict(lambda: np.zeros(3, dtype=int))
                for family, (g, p) in entries:
                    byfamily[family] += [len(set(g) & set(p)), len(g), len(p)]
                lo, hi = interval(list(byfamily.values()))
                tables["bootstrap"].append(dict(**key, n=len(byfamily), lo=lo, hi=hi))
        print(
            arm,
            len(rows),
            tot["failed"],
            tot["never_stored"],
            tot["intact"],
            tot["public_only"],
            flush=True,
        )
    for k, v in tables.items():
        write(dest / (k + ".csv"), v)


if __name__ == "__main__":
    evaluate(Path(sys.argv[1]), list(map(Path, sys.argv[3:])), Path(sys.argv[2]))
