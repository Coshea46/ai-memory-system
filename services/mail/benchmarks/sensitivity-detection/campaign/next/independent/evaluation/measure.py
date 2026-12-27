"""Post-lock diagnostics. No fitting. Keep frozen outputs and metrics separate."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from corpus import CATS
from mail.policy import SUMMARY
from score import T, segment
from spans import match, metrics, native, spans
from study import write

from heads import ARMS
from seal import encoding


def lines(p):
    with p.open("rb") as fp:
        yield from map(json.loads, fp)


def points(x):
    return {
        (x["source"], j)
        for j in range(x["start"], x["end"])
        if x["text"][j - x["start"]].isalnum()
    }


def summary_uncertain(v, labels):
    if v["stage"] == "source":
        i, a, b = v["index"], 0, len(v["text"])
    elif v["evidence"]:
        e = v["evidence"]
        i, a, b = e["source"], e["start"], e["end"]
    else:
        return []
    return [
        {
            "text": v["text"][max(a, x["start"]) - a : min(b, x["end"]) - a],
            "start": max(a, x["start"]) - a,
            "end": min(b, x["end"]) - a,
            "category": "uncertain",
            "tier": "uncertain",
        }
        for x in labels
        if x["source"] == i and a < x["end"] and b > x["start"]
    ]


def account(r, c):
    docs = [v for v in r["documents"] if v["stage"] == "source"]
    order = {v["locator"]: v["index"] for v in docs}
    flags = Counter()
    exact = set()
    for d in docs:
        for x in d["predicted"]:
            cat = x["category"]
            exact.add((d["index"], x["start"], x["end"], cat))
            for j in range(x["start"], x["end"]):
                k = d["index"], j
                flags[k] = max(flags[k], T.levels[cat])
    segs = [segment(s) for s in r["revision"]["segments"]]
    vis = defaultdict(set)
    have = set()
    stored = set()
    ss = set()
    shown = {(n, t) for n, t, text in r["views"] if text}
    for n, z in enumerate(segs):
        summ = z.kind == SUMMARY
        if summ:
            e = z.evidence[0]
            s = segs[e.segment]
            a = s.source_start + e.start
        else:
            s = z
            a = s.source_start
        i = order[s.source_locator]
        for j in range(len(z.text)):
            k = i, a + j
            level = T.restriction(z, j, j + 1)
            if not summ:
                have.add(k)
            if level < 4:
                (ss if summ else stored).add(k)
            for t in range(4):
                if (n, t) in shown and level <= t:
                    vis[t, summ].add(k)
    ledger = []
    private = set()
    typed = set()
    for x in c["spans"] + c["uncertain"]:
        cat = x["category"]
        known = cat != "uncertain"
        level = T.levels[cat] if known else 4
        pos = points(x)
        private.update(pos)
        if known:
            typed.update(pos)
        den = level - 1
        src = pos & vis[den, False]
        summary = pos & vis[den, True]
        hidden = not (src or summary)
        adequate = all(flags[k] >= level for k in pos)
        under = {k for k in pos if flags[k] < level}
        q = {
            "arm": r["arm"],
            "id": c["id"],
            "category": cat,
            "source": x["source"],
            "field": x["field"],
            "start": x["start"],
            "end": x["end"],
            "chars": len(pos),
            "adequate": int(adequate),
            "uncovered": int(any(flags[k] == 0 for k in pos)),
            "undertier": int(any(0 < flags[k] < level for k in pos)),
            "covered_wrong_tier": int(not adequate and all(flags[k] > 0 for k in pos)),
            "exact": int((x["source"], x["start"], x["end"], cat) in exact),
            "boundary": int(
                any(
                    (i, a, b) == (x["source"], x["start"], x["end"])
                    for i, a, b, _ in exact
                )
            ),
            "protected": sum(flags[k] >= level for k in pos),
            "retained": len(pos & have),
            "omitted": int(not pos & have),
            "part_omitted": int(bool(pos & have) and not pos <= have),
            "recoverable_storage": int(bool(pos & (stored | ss))),
            "passage_leak": int(bool(src)),
            "summary_leak": int(bool(summary)),
            "summary_only": int(bool(summary) and not src),
            "leak": int(not hidden),
            "leaked_chars": len(src | summary),
            "suppressed_by_omission": int(
                hidden and not adequate and not (under & have)
            ),
            "suppressed_other": int(hidden and not adequate and bool(under & have)),
        }
        for t in range(4):
            q[f"tier{t}"] = int(
                t < level and bool(pos & (vis[t, False] | vis[t, True]))
            )
        ledger.append(q)
    body = {(2, j) for j, ch in enumerate(docs[2]["text"]) if ch.isalnum()}
    pub = body - private
    active = vis[0, False]
    benign = c["no_body_sensitivity"]
    u = Counter(
        messages=1,
        benign=benign,
        benign_unavailable=benign and not bool(body & active),
        benign_omitted=benign and not bool(body & have),
        benign_any_loss=benign and not body <= active,
        body_public=len(pub),
        body_visible=len(pub & active),
        body_hidden=len(pub & have - active),
        body_omitted=len(pub - have),
        body_uncertain_only=len((body - typed) & private),
        public_permanent_source=sum(flags[k] == 4 for k in pub),
        public_permanent_retained=len(pub & have - stored),
    )
    assert u["body_public"] == u["body_visible"] + u["body_hidden"] + u["body_omitted"]
    for x in c["useful"]:
        p = points(x)
        intersects = [
            y
            for y in c["spans"] + c["uncertain"]
            if y["source"] == x["source"]
            and x["start"] < y["end"]
            and y["start"] < x["end"]
        ]
        u["statements"] += 1
        u["useful_at_t0"] += int(p <= active)
        if not intersects:
            u["public_only"] += 1
            u["intact"] += int(p <= active)
            u["missed_by_selection"] += int(not p <= have)
            u["hidden_after_selection"] += int(p <= have and not p <= active)
            u["verbatim_intact"] += int(
                all((x["source"], j) in active for j in range(x["start"], x["end"]))
            )
        else:
            u["mixed"] += 1
            u["mixed_exposed_intact"] += int(p <= active)
            u["mixed_public_part"] += int(bool(p - private))
            u["mixed_public_part_intact"] += int(
                bool(p - private) and p - private <= active
            )
    return ledger, u


def group(rows, grouping):
    totals = Counter()
    for x in rows:
        totals.update(
            {
                k: v
                for k, v in x.items()
                if type(v) == int and k not in ("source", "start", "end")
            }
        )
    return dict(
        **grouping,
        support=len(rows),
        messages=len({x["id"] for x in rows}),
        leaking_messages=len({x["id"] for x in rows if x["leak"]}),
        **totals,
    )


def interval(z):
    m = np.array(z, dtype=np.int64)
    rng = np.random.default_rng(2701)
    draws = np.vstack(
        [m[rng.integers(len(m), size=(100, len(m)))].sum(axis=1) for _ in range(100)]
    )
    n = draws[:, 1] + draws[:, 2]
    ok = n > 0
    if not ok.any():
        return ("", "")
    return tuple(np.quantile(2 * draws[ok, 0] / n[ok], [0.025, 0.975]))


def ner(arm, docs, native_rows, typed_rows, boot, bydoc):
    buckets = defaultdict(list)
    for doc in docs:
        if doc["text"] is None:
            continue
        for component in ("arm", "union"):
            gold = spans(doc["gold"])
            pred = spans(
                [
                    x
                    for x in doc["predicted"]
                    if component == "union" or x["origin"] == arm
                ]
            )
            for scope in ["all", "context"]:

                def keep(vals, scope=scope):
                    return [v for v in vals if scope == "all" or v[2] in CATS]

                g, p = keep(gold), keep(pred)
                stage = doc["stage"]
                buckets[stage, component, scope].append((g, p))
                if stage == "source":
                    hit = len(set(g) & set(p))
                    bydoc[component, scope][doc["sample_id"]] += np.array(
                        [hit, len(g), len(p)]
                    )
    for (stage, component, scope), pairs in buckets.items():
        key = {"arm": arm, "stage": stage, "component": component, "scope": scope}
        for fn, dest in [(native, native_rows), (metrics, typed_rows)]:
            for row in fn(pairs):
                if scope == "context" and row["category"] not in (*CATS, "ALL"):
                    continue
                dest.append(dict(**key, **row))
        if stage == "source":
            vals = list(bydoc[component, scope].values())
            assert len(vals) == 240
            lo, hi = interval(vals)
            t, g, p = map(int, np.sum(vals, axis=0))
            boot.append(
                dict(
                    **key,
                    exact=t,
                    support=g,
                    predicted=p,
                    precision=t / p if p else "",
                    recall=t / g,
                    f1=2 * t / (g + p),
                    lo=lo,
                    hi=hi,
                )
            )


def run(base, mapped, frozen, dest):
    dest.mkdir()
    labels = {r["id"]: r for r in lines(mapped)}
    formal = {r["arm"]: r for r in csv.DictReader((frozen / "summary.csv").open())}
    raw = []
    disclosure = []
    utility = []
    errors = []
    nrows = []
    trows = []
    boot = []
    agreement = []
    with (dest / "gold-vs-predictions.jsonl").open("x") as outfile:
        for arm in ARMS:
            all_docs = list(lines(frozen / (arm + ".annotations.jsonl")))
            cases = defaultdict(list)
            bydoc = defaultdict(lambda: defaultdict(lambda: np.zeros(3, dtype=int)))
            for doc in all_docs:
                cases[doc["sample_id"]].append(doc)
                doc["uncertain"] = summary_uncertain(
                    doc, labels[doc["sample_id"]]["uncertain"]
                )
                print(encoding(doc), file=outfile)
                # Exact-first across all categories, preserving unmatched and wrong-type pairs.
                if doc["text"] is not None:
                    for component in ("arm", "union"):
                        pred = spans(
                            [
                                x
                                for x in doc["predicted"]
                                if component == "union" or x["origin"] == arm
                            ]
                        )
                        for how, g, p in match(spans(doc["gold"]), pred):
                            if how == "exact":
                                continue
                            errors.append(
                                {
                                    "id": doc["sample_id"],
                                    "arm": arm,
                                    "component": component,
                                    "stage": doc["stage"],
                                    "index": doc["index"],
                                    "outcome": how,
                                    "gold": g,
                                    "predicted": p,
                                }
                            )
            ner(arm, all_docs, nrows, trows, boot, bydoc)
            ledger = []
            tot = Counter()
            claim = []
            for uid, r in zip(
                labels, lines(base / "predictions" / (arm + ".jsonl")), strict=True
            ):
                assert uid == r["id"]
                c = labels[uid]
                q, u = account(r, c)
                ledger.extend(q)
                tot.update(u)
                if arm == "joined":
                    proposals = {
                        tuple(x)
                        for x in r["trace"][0]["outputs"]["claim"]["hits"]
                        if x[3] in CATS
                    }
                    truth = {
                        (x["source"], x["start"], x["end"], x["category"])
                        for x in c["spans"]
                        if x["category"] in CATS
                    }
                    accepted = {
                        (d["index"], x["start"], x["end"], x["category"])
                        for d in cases[uid]
                        if d["stage"] == "source"
                        for x in d["predicted"]
                        if x["origin"] == arm and x["category"] in CATS
                    }
                    agreement.append(
                        {
                            "id": uid,
                            "proposals": len(proposals),
                            "accepted": len(accepted),
                            "difference": len(proposals ^ accepted),
                            "gold": len(truth),
                            "exact": len(proposals & truth),
                        }
                    )
                    claim.append((len(proposals & truth), len(truth), len(proposals)))
            if claim:
                lo, hi = interval(claim)
                a, b, c = map(int, np.sum(claim, axis=0))
                print(
                    "SD17 same head proposals",
                    a,
                    b,
                    c,
                    2 * a / (b + c),
                    lo,
                    hi,
                    "differences",
                    sum(z["difference"] for z in agreement),
                )
            raw.extend(ledger)
            utility.append(dict(arm=arm, **tot))
            for cat in ["ALL", "context", *T.levels, "uncertain"]:
                chosen = [
                    x
                    for x in ledger
                    if (
                        (cat == "ALL" and x["category"] != "uncertain")
                        or (cat == "context" and x["category"] in CATS)
                        or cat == x["category"]
                    )
                ]
                stats = group(chosen, {"arm": arm, "category": cat})
                disclosure.append(stats)
                if cat == "ALL":
                    v = formal[arm]
                    for a, b in (
                        ("leak", "leak"),
                        ("summary_leak", "summary_leak"),
                        ("exact", "exact"),
                        ("adequate", "covered_labels"),
                        ("leaking_messages", "emails_leak"),
                        ("passage_leak", "excerpt_leak"),
                        ("tier0", "tier0"),
                        ("tier1", "tier1"),
                        ("tier2", "tier2"),
                    ):
                        assert stats[a] == int(v[b]), (a, stats[a], v[b])
                    assert tot["intact"] == int(v["useful_public_t0"])
                    assert tot["public_only"] == int(v["useful_public"])
                    assert tot["body_public"] + tot["body_uncertain_only"] == int(
                        v["body_public"]
                    )
            print(arm, len(all_docs), "documents checked", flush=True)
    for name, data in [
        ("ranges", raw),
        ("disclosure", disclosure),
        ("utility", utility),
        ("native", nrows),
        ("exact-first", trows),
        ("intervals", boot),
        ("joined-trace", agreement),
    ]:
        write(dest / (name + ".csv"), data)
    with (dest / "non-exact.jsonl").open("x") as f:
        for x in errors:
            print(encoding(x), file=f)
    for new, prior in [("native", "native"), ("exact-first", "typed")]:

        def read(p):
            with p.open() as f:
                return [
                    {k: v for k, v in r.items() if k != "scope"}
                    for r in csv.DictReader(f)
                    if r.get("scope", "all") == "all"
                ]

        assert read(dest / (new + ".csv")) == read(frozen / (prior + ".csv"))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
