"""SD-36 paired reader agreement on sealed synthetic annotations. No model invocation."""

import csv
import json
import sys
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path

import numpy as np
from mail.policy import Taxonomy
from spans import match, metrics, native

from exchange35 import CLAIMS, inside, intersect, paired
from lock36 import locked

FIELDS = ("subject", "from_name", "from_email", "body")
LEVELS = Taxonomy.load().levels
SCOPES = {"all": set(LEVELS), "context": CLAIMS, "never": {"never"}}
ATTR = ("actor", "voice", "mode")


def positions(parts):
    return {(f, j) for f, a, b, _ in parts for j in range(a, b)}


def claims(r):
    return [v for v in r["items"] if v["category"] in CLAIMS]


def parts(r, cats, field):
    return sorted(
        {
            (a, b, v["category"])
            for v in r["items"]
            if v["category"] in cats
            for f, a, b, _ in v["parts"]
            if f == field
        }
    )


def flat(a, b, cats, fields=FIELDS):
    return [(parts(a, cats, f), parts(b, cats, f)) for f in fields]


def aligns(left, right, check):
    owner = {}

    def assign(i, seen):
        for j, v in enumerate(right):
            if j in seen or not check(left[i], v):
                continue
            seen.add(j)
            if j not in owner or assign(owner[j], seen):
                owner[j] = i
                return True
        return False

    for i in range(len(left)):
        assign(i, set())
    return len(owner)


def identical(x, y, key):
    return sorted(x[key]) == sorted(y[key])


def core(x, y):
    return all(any(inside(c, p) for p in y["parts"]) for c in x["cores"])


def proxy(x, y, attrs=ATTR):
    return (
        x["category"] == y["category"]
        and all(x[k] == y[k] for k in attrs)
        and core(x, y)
        and core(y, x)
    )


def covered(b, items):
    # Directional annotation adequacy only. No assumption that these masks ran.
    levels = defaultdict(int)
    by_cat = defaultdict(set)
    for v in b["items"]:
        k = v["category"]
        ps = positions(v["parts"])
        by_cat[k] |= ps
        if k in LEVELS:
            for p in ps:
                levels[p] = max(levels[p], LEVELS[k])
    for x in items:
        k = x["category"]
        pos = positions(x["parts"])
        other = [
            y
            for y in b["items"]
            if y["category"] == k
            and any(intersect(p, q) for p in x["parts"] for q in y["parts"])
        ]
        linkpos = positions(x["links"])
        linked = set().union(*(positions(y["links"]) for y in other))
        review = by_cat["uncertain"]
        need = LEVELS.get(k, 4)
        ok = {p for p in pos if levels[p] >= need}
        row = {
            "category": k,
            "field": x["parts"][0][0],
            "n": 1,
            "multipart": int(len(x["parts"]) > 1),
            "same_type_whole": int(pos <= by_cat[k]),
            "single_item_whole": int(any(pos <= positions(y["parts"]) for y in other)),
            "adequate": int(pos == ok),
            "adequate_or_hold": int(pos <= ok | review),
            "literal_positions": len(pos),
            "insufficient_positions": len(pos - ok),
            "outside_same_type": len(pos - by_cat[k]),
            "overlap": int(bool(other)),
            "exact_group": int(any(identical(x, y, "parts") for y in other)),
            "linked": int(bool(linkpos)),
            "link_absent": int(bool(linkpos) and not linked),
            "link_incomplete": int(not linkpos <= linked),
            "links_and_parts_same_type": int(
                bool(linkpos) and linkpos <= linked and pos <= by_cat[k]
            ),
            "reviewed": int(bool(pos & review)),
            "public_intersection": int(bool(pos & positions(b["public"]))),
        }
        yield x, row


def breakdown(raw, x, y):
    """Post-lock diagnostics only. Original annotations and gate scores are immutable."""
    result = Counter()
    a, b = claims(x), claims(y)

    def overlaps(u, v):
        return any(intersect(p, q) for p in u["parts"] for q in v["parts"])

    def typed(u, v):
        return u["category"] == v["category"] and overlaps(u, v)

    result["left"] = len(a)
    result["right"] = len(b)
    result["any_overlap"] = aligns(a, b, overlaps)
    result["typed_overlap"] = aligns(a, b, typed)
    result["cores"] = aligns(a, b, lambda u, v: proxy(u, v, ()))
    result["proxy"] = aligns(a, b, proxy)
    result["proxy_links"] = aligns(
        a, b, lambda u, v: proxy(u, v) and identical(u, v, "links")
    )
    result["proxy_parts"] = aligns(
        a, b, lambda u, v: proxy(u, v) and identical(u, v, "parts")
    )
    for attr in ATTR:
        result["core_and_" + attr] = aligns(
            a, b, lambda u, v, attr=attr: proxy(u, v, (attr,))
        )
    for side, u, v in [("lr", x, y), ("rl", y, x)]:
        pub = positions(v["public"])
        result[side + "_public"] = len(u["public"])
        result[side + "_no_shared_topic"] = sum(
            not any(typed(g, p) for p in claims(v)) for g in claims(u)
        )
        for k in [
            "intact",
            "missing_terminal_only",
            "other_punctuation_only",
            "missing_alnum",
        ]:
            result[side + "_" + k] = 0
        for f, start, end, t in u["public"]:
            missing = {j for j in range(start, end) if (f, j) not in pub}
            if not missing:
                kind = "intact"
            elif min(missing) >= start + len(t.rstrip(".?!")):
                kind = "missing_terminal_only"
            elif not any(raw[f][j].isalnum() for j in missing):
                kind = "other_punctuation_only"
            else:
                kind = "missing_alnum"
            result[side + "_" + kind] += 1
    return result


def compare(a, b):
    # Values are numerators and denominators for pooled rates, never means of per-email F1.
    rates = {}

    def rate(key, n, d):
        rates[key] = (n, d)

    def pair(key, m, l, r):
        rate(key + "_p", m, r)
        rate(key + "_r", m, l)
        rate(key + "_f1", 2 * m, l + r)

    aa, bb = claims(a), claims(b)

    def items(key, fn):
        pair(key, aligns(aa, bb, fn), len(aa), len(bb))

    g, p, h = paired(a, b)
    assert (g, p, h) == (len(aa), len(bb), aligns(aa, bb, proxy))
    pair("claim", h, g, p)
    items(
        "claim_parts",
        lambda x, y: x["category"] == y["category"] and identical(x, y, "parts"),
    )
    items("claim_links", lambda x, y: proxy(x, y) and identical(x, y, "links"))
    items("core_only", lambda x, y: proxy(x, y, ()))
    for attr in ATTR:
        items(
            "ignore_" + attr,
            lambda x, y, attr=attr: proxy(x, y, [k for k in ATTR if k != attr]),
        )
    for k, cats in SCOPES.items():
        docs = flat(a, b, cats)
        outcomes = Counter(t for q, r in docs for t, _, _ in match(q, r))
        n, m = sum(len(x) for x, _ in docs), sum(len(y) for _, y in docs)
        pair(k + "_exact", outcomes["exact"], n, m)
        pair(k + "_overlap", outcomes["exact"] + outcomes["partial"], n, m)
        if n + m and k != "all":
            native_counts = {
                v["scheme"]: v for v in native(docs) if v["category"] == "ALL"
            }
        else:
            native_counts = {}
        if k != "all":
            for scheme in ("strict", "exact", "partial", "ent_type"):
                v = native_counts.get(scheme, Counter())
                rate(k + "_native_" + scheme, 2 * v["correct"] + v["partial"], n + m)
    for f in ("all", *FIELDS):
        sets = [
            positions([p for p in x["public"] if f == "all" or p[0] == f])
            for x in (a, b)
        ]
        pair("public_" + f, len(sets[0] & sets[1]), len(sets[0]), len(sets[1]))
    for k in ["never", "uncertain"]:
        sets = [
            positions([p for v in x["items"] if v["category"] == k for p in v["parts"]])
            for x in (a, b)
        ]
        pair(k + "_positions", len(sets[0] & sets[1]), len(sets[0]), len(sets[1]))
    for suffix, x, y in (("lr", a, b), ("rl", b, a)):
        pub = positions(y["public"])
        rate(
            "public_intact_" + suffix,
            sum(positions([p]) <= pub for p in x["public"]),
            len(x["public"]),
        )
        for k, cats in [
            ("context", CLAIMS),
            ("never", {"never"}),
            ("uncertain", {"uncertain"}),
        ]:
            rows = [
                v
                for _, v in covered(y, [v for v in x["items"] if v["category"] in cats])
            ]
            for attr in ("adequate", "adequate_or_hold", "same_type_whole"):
                rate(
                    k + "_" + attr + "_" + suffix, sum(t[attr] for t in rows), len(rows)
                )
    return rates


def intervals(records):
    # Release has exactly one message in each family. Same resample for both roles and metrics.
    keys = list(records[0])
    matrix = np.array([[v[k] for k in keys] for v in records], dtype=float)
    assert all(set(v) == set(keys) for v in records)
    n = len(records)
    draws = np.random.default_rng(3601).integers(n, size=(10000, n))
    weights = np.stack([np.bincount(x, minlength=n) for x in draws])
    samples = (weights @ matrix.reshape(n, -1)).reshape(10000, len(keys), 2)
    for i, key in enumerate(keys):
        num, den = matrix[:, i].sum(axis=0)
        v = samples[:, i]
        v = v[v[:, 1] > 0]
        yield {
            "metric": key,
            "numerator": int(num),
            "denominator": int(den),
            "estimate": num / den if den else "",
            "lo": np.percentile(v[:, 0] / v[:, 1], 2.5) if len(v) else "",
            "hi": np.percentile(v[:, 0] / v[:, 1], 97.5) if len(v) else "",
            "defined_draws": len(v),
        }


def summaries(results):
    """Compact preregistered endpoints and post-lock diagnostic counts."""
    thresholds = {
        ("natural", "context_exact_f1"): 0.80,
        ("natural", "claim_f1"): 0.90,
        ("natural", "public_all_f1"): 0.90,
        ("R", "never_exact_f1"): 0.95,
        ("R", "never_adequate_lr"): 1.0,
        ("R", "never_adequate_rl"): 1.0,
    }
    for r in results["rates"]:
        goal = thresholds.get((r["stratum"], r["metric"]))
        if r["run"] == "primary" and goal is not None:
            value = r["estimate"]
            results["endpoints"].append(
                {
                    **r,
                    "minimum": goal,
                    "status": (
                        "untested"
                        if value == ""
                        else "pass"
                        if value >= goal
                        else "fail"
                    ),
                }
            )
    for r in results["exact"]:
        if r["field"] == "source" and (
            r["category"] == "ALL"
            or (
                r["scope"] == "context"
                and r["run"] == "primary"
                and r["stratum"] in ["natural", "R"]
            )
        ):
            results["parts"].append(r)
    for r in results["native"]:
        if r["field"] == "source" and r["category"] == "ALL":
            results["schemes"].append(r)
    totals = defaultdict(Counter)
    for r in results["diagnostics"]:
        for d in {r["writer"], "natural" if r["deck"] == "natural" else "R"}:
            totals[r["run"], r["pair"], d].update(
                {k: v for k, v in r.items() if type(v) is int}
            )
    for (run, pair, d), c in sorted(totals.items()):
        results["breakdown"].append(dict(run=run, pair=pair, stratum=d, **c))


def tables(data, receipt, out):
    assert version("nervaluate") == "1.2.1"
    results = defaultdict(list)
    (out / "verified.json").write_text(
        json.dumps(receipt, sort_keys=True, indent=2) + "\n"
    )
    for role, bad in receipt["invalid"].items():
        for m in data["meta"]:
            results["format"].append(dict(role=role, **m, error=bad.get(m["id"], "")))
    for i, m in enumerate(data["meta"]):
        for role in ("L1", "L2", "primary"):
            if m["id"] in receipt["invalid"][role]:
                continue
            x = data[role][i]
            counts = Counter(v["category"] for v in x["items"])
            results["support"].append(
                dict(
                    **m,
                    role=role,
                    public=len(x["public"]),
                    context=len(claims(x)),
                    **{k: counts[k] for k in [*sorted(LEVELS), "uncertain"]},
                )
            )
            for v in x["items"]:
                if v["category"] == "uncertain":
                    results["review"].append(
                        dict(**m, role=role, reason=v["reason"], parts=len(v["parts"]))
                    )
    source = {x["id"]: x for x in data["raw"]}
    for run, left, right in [
        ("primary", "L1", "L2"),
        ("primary", "L1", "primary"),
        ("primary", "L2", "primary"),
        ("secondary", "L1", "secondary"),
        ("secondary", "L2", "secondary"),
    ]:
        roles = left + "-" + ("P" if right != "L2" else "L2")
        valid = [
            (m, x, y)
            for m, x, y in zip(data["meta"], data[left], data[right], strict=True)
            if m["id"]
            not in receipt["invalid"]["corrected" if right == "secondary" else right]
        ]
        assert len(valid) == (
            120 if right == "L2" else 117 if run == "primary" else 118
        )
        scores = {m["id"]: compare(x, y) for m, x, y in valid}
        for m, x, y in valid:
            base = dict(run=run, pair=roles, **m)
            results["diagnostics"].append(
                dict(**base, **breakdown(source[m["id"]], x, y))
            )
            for side, u, v in [("lr", x, y), ("rl", y, x)]:
                for obj, row in covered(v, u["items"]):
                    results["ledger"].append(
                        dict(
                            **base,
                            side=side,
                            offsets=json.dumps([p[:3] for p in obj["parts"]]),
                            **row,
                        )
                    )
            for f in FIELDS:
                for kind, g, p in match(parts(x, CLAIMS, f), parts(y, CLAIMS, f)):
                    results["alignment"].append(
                        dict(**base, field=f, kind=kind, left=g or "", right=p or "")
                    )
        for deck in ("natural", "N1", "N2", "R"):
            keep = [
                (m, x, y)
                for m, x, y in valid
                if m["writer"] == deck or m["deck"] == deck
            ]
            assert len({m["family_id"] for m, _, _ in keep}) == len(keep)
            base = {"run": run, "pair": roles, "stratum": deck, "n": len(keep)}
            rates = list(intervals([scores[m["id"]] for m, _, _ in keep]))
            results["rates"].extend({**base, **r} for r in rates)
            bykey = {r["metric"]: r["estimate"] for r in rates}
            for side, u, v in [("lr", 1, 2), ("rl", 2, 1)]:
                tally = defaultdict(Counter)
                for rec in keep:
                    for _, row in covered(rec[v], rec[u]["items"]):
                        k = row["category"]
                        for cat in [k, "context"] if k in CLAIMS else [k]:
                            tally[cat].update(
                                {
                                    key: val
                                    for key, val in row.items()
                                    if isinstance(val, int)
                                }
                            )
                for k, c in sorted(tally.items()):
                    results["coverage"].append(
                        dict(
                            **base,
                            side=side,
                            category=k,
                            **{
                                ("items" if key == "n" else key): value
                                for key, value in c.items()
                            },
                        )
                    )
            for field in ("source", *FIELDS):
                for scope, cats in SCOPES.items():
                    docs = [
                        d
                        for _, x, y in keep
                        for d in flat(
                            x, y, cats, FIELDS if field == "source" else [field]
                        )
                    ]
                    tag = dict(**base, field=field, scope=scope)
                    for r in metrics(docs):
                        if r["category"] in cats | {"ALL"}:
                            results["exact"].append(dict(**tag, **r))
                            if (
                                r["category"] == "ALL"
                                and field == "source"
                                and r["strict_f1"] != ""
                            ):
                                assert (
                                    abs(r["strict_f1"] - bykey[scope + "_exact_f1"])
                                    < 1e-6
                                )
                    if not any(g or p for g, p in docs):
                        continue
                    for r in native(docs):
                        if r["category"] in cats | {"ALL"}:
                            if (
                                r["category"] == "ALL"
                                and field == "source"
                                and scope != "all"
                            ):
                                assert (
                                    abs(
                                        r["f1"]
                                        - bykey[scope + "_native_" + r["scheme"]]
                                    )
                                    < 1e-8
                                )
                            results["native"].append(dict(**tag, **r))
    summaries(results)
    for k, values in results.items():
        with (out / (k + ".csv")).open("x") as f:
            writer = csv.DictWriter(f, fieldnames=list(values[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(values)


if __name__ == "__main__":
    path, out = map(Path, sys.argv[1:])
    source, checks = locked(path)
    out.mkdir(parents=True)
    tables(source, checks, out)
