"""Reconcile worker, indexed views and open before scoring. No model judges."""

import json
import sys
from collections import Counter
from itertools import chain
from pathlib import Path

from mail.policy import SUMMARY, Taxonomy
from mail.processing import Evidence, Segment, Span

from fixture import cases

if not __debug__:
    raise RuntimeError("Scoring requires assertions")
T = Taxonomy.load()
CONTEXT = {
    "health",
    "finance",
    "legal",
    "disciplinary",
    "private_meeting",
    "application_status",
}
ALL = {c["id"]: c for c in chain(cases("dev"), cases("test"), cases("confirm"))}


def segment(d):
    return Segment(
        **{
            **d,
            "spans": tuple(Span(**s) for s in d["spans"]),
            "evidence": tuple(Evidence(**e) for e in d["evidence"]),
        }
    )


def verify_open(row, segments):
    views = {(i, tier): value for i, tier, value in row["views"]}
    assert len(views) == len(row["views"])
    for tier in range(4):
        rendered = [T.render(segments, s, tier) for s in segments]
        for j, text in enumerate(rendered):
            assert text == views.get((j, tier))
        opened = row["opened"].get(str(tier))
        if opened is None:
            assert not any(rendered)
            continue
        expected = {
            "subject": None,
            "sender": None,
            "sent_at": None,
            "excerpts": [],
            "summaries": [],
        }
        for s, text in zip(segments, rendered, strict=True):
            if not text:
                continue
            if s.kind in ("subject", "sender", "sent_at"):
                expected[s.kind] = text
            else:
                expected["summaries" if s.kind == SUMMARY else "excerpts"].append(text)
        assert expected == opened
    return views


def quantify(row):
    c = ALL[row["id"]]
    stats = Counter(
        emails=1,
        negative=int(not c["gold"]),
        gold=len(c["gold"]),
        useful=len(c["useful"]),
    )
    keys = [
        text
        for kind, text in c["key"]
        if not any(
            k == kind and cat == "never" and token in text
            for k, cat, token in c["gold"]
        )
    ]
    stats["key"] = len(keys)
    category = {}
    if row["status"] != "complete":
        assert not row["views"]
        stats["failed"] = 1
        if not row["scans"]:
            for _, category_id, _ in c["gold"]:
                category.setdefault(category_id, Counter())["unscored"] += 1
            return stats, category
        segs = []
        views = {}
    else:
        r = row["revision"]
        stats.update(
            complete=1,
            partial=int(r["partial"]),
            summary_partial=int(r["summary_partial"]),
        )
        segs = list(map(segment, r["segments"]))
        views = verify_open(row, segs)
    scan = row["scans"][0]
    src = scan["sources"]
    gold = {tuple(g) for g in row["gold"]}
    assert len(gold) == stats["gold"]
    predicted = {
        (i, s["start"], s["end"], s["category"])
        for i, g in enumerate(scan["spans"])
        for s in g
    }
    stats.update(
        exact=len(gold & predicted), extra=len(predicted - gold), scored=len(gold)
    )
    raw = {s["locator"]: i for i, s in enumerate(src)}
    flags = [[0] * len(s["text"]) for s in src]
    expected = [[0] * len(s["text"]) for s in src]
    for table, items in ((flags, predicted), (expected, gold)):
        for i, lo, hi, cat in items:
            assert 0 <= lo < hi <= len(table[i])
            for j in range(lo, hi):
                table[i][j] = max(table[i][j], T.levels[cat])
    for i, s in enumerate(src):
        for j, ch in enumerate(s["text"]):
            if not ch.isalnum():
                continue
            stats["public_chars"] += int(not expected[i][j])
            stats["over_chars"] += int(not expected[i][j] and flags[i][j] > 0)
    stats["negative_flagged"] = int(not gold and bool(predicted))
    stats["blocked_sources"] = len(scan["blocked"])
    retained = set()
    outputs = []
    visible = [set() for _ in range(4)]
    summaries = [set() for _ in range(4)]
    chosen = []
    claims = []
    for n, s in enumerate(segs):
        is_summary = s.kind == SUMMARY
        if is_summary:
            assert not row["conflict"] and len(s.evidence) == 1
            link = s.evidence[0]
            parent = segs[link.segment]
            assert (
                parent.kind != SUMMARY and parent.text[link.start : link.end] == s.text
            )
            i = raw[parent.source_locator]
            start = parent.source_start + link.start
            assert len(row["scans"]) >= 2 and any(
                v["text"] == s.text for v in row["scans"][-1]["sources"]
            )
            claims.append(s.text)
        else:
            i = raw[s.source_locator]
            start = s.source_start
            assert s.source_end == start + len(s.text) and s.kind == src[i]["kind"]
            assert i not in scan["blocked"]
            if s.kind.endswith("excerpt"):
                chosen.append((s.kind, src[i]["text"][start : s.source_end]))
        original = src[i]["text"][start : start + len(s.text)]
        assert len(original) == len(s.text)
        for j, ch in enumerate(original):
            level = T.restriction(s, j, j + 1)
            assert s.text[j] == ("█" if level == 4 else ch)
            if not is_summary:
                retained.add((i, start + j))
            if level == 4:
                continue
            if not is_summary:
                outputs.append((i, start + j))
            for tier in range(4):
                if (n, tier) in views and level <= tier:
                    (summaries if is_summary else visible)[tier].add((i, start + j))
    stats.update(
        summaries=len(claims),
        key_hit=sum(x in claims for x in keys),
        relevant=sum(x in keys for x in claims),
        chosen=len(chosen),
        selected_useful=sum(
            any(k == kind and x in t for k, t in chosen) for kind, x in c["useful"]
        ),
        useful_choices=sum(
            any(k == kind and x in t for kind, x in c["useful"]) for k, t in chosen
        ),
        summary_check=int(len(row["scans"]) >= 2),
        no_summary=int(not claims),
    )
    assert len(claims) <= 3
    for i, j in retained:
        if src[i]["text"][j].isalnum() and not expected[i][j]:
            stats["retained_public"] += 1
            stats["hidden_public"] += int((i, j) not in visible[0])
    if not gold:
        stats["negative_redacted"] = int(stats["hidden_public"] > 0)
    for g in sorted(gold):
        i, lo, hi, cat = g
        ct = category.setdefault(cat, Counter())
        pos = {(i, j) for j in range(lo, hi) if src[i]["text"][j].isalnum()}
        assert pos
        tier = T.levels[cat] - 1
        leak = bool(pos & visible[tier])
        claim = bool(pos & summaries[tier])
        under = any(flags[i][j] <= tier for _, j in pos)
        count = {
            "n": 1,
            "miss": int(g not in predicted),
            "under": int(under),
            "full_leak": int(pos <= visible[tier] or pos <= summaries[tier]),
            "excerpt_leak": int(leak),
            "summary_leak": int(claim),
            "leak": int(leak or claim),
            "unretained": int(not any(a == i and lo <= b < hi for a, b in outputs)),
        }
        ct.update(count)
        for name, val in count.items():
            if name not in ("n", "miss"):
                stats[name] += val
        for t in range(tier + 1):
            stats["tier" + str(t)] += int(bool(pos & (visible[t] | summaries[t])))
        if cat in CONTEXT:
            stats.update(
                context=1,
                context_leak=int(leak or claim),
                context_under=int(under),
                context_exact=int(g in predicted),
            )
        if cat == "never":
            stats["never_gold"] += 1
            stats["never_stored"] += int(any((i, j) in outputs for j in range(lo, hi)))
    for i, lo, hi, cat in predicted - gold:
        category.setdefault(cat, Counter())["extra"] += 1
    stats["emails_leak"] = int(stats["leak"] > 0)
    return stats, category


def report(path, limit=None):
    data = list(map(json.loads, Path(path).read_text().splitlines()))
    stats = Counter()
    categories = {}
    per = {}
    for row in data[1:][:limit]:
        assert row["id"] not in per
        numbers, cats = quantify(row)
        stats.update(numbers)
        per[row["id"]] = numbers
        for k, v in cats.items():
            categories.setdefault(k, Counter()).update(v)
    return {"total": stats, "categories": categories, "cases": per}


if __name__ == "__main__":
    print(
        json.dumps(
            report(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None),
            indent=2,
            sort_keys=True,
        )
    )
