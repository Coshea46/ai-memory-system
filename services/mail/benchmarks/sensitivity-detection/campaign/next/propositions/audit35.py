"""SD-35. Label-free boundary generation, then a development-only structural oracle."""

import csv
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from mail.processing.pipeline import locate

CLAIMS = {
    "health",
    "finance",
    "legal",
    "disciplinary",
    "application_status",
    "private_meeting",
}
CUT = re.compile(
    r"[,;:\n]|\s+[–—-]\s+|\b(?:and|but|or|yet|while|though|although|because|so|whereas)\b",
    re.IGNORECASE,
)
ATOM = re.compile(r"\w+|[^\w\s]")


def intervals(text, units):
    """Emit original intervals before seeing any labels. Alternatives can overlap."""
    base = set()
    pieces = []
    for a, b in units:
        base.add((a, b - 1 if b - a > 1 and text[b - 1] in ".!?" else b))
        ends = list(CUT.finditer(text, a, b))
        for x, y in zip(
            [a] + [m.end() for m in ends], [m.start() for m in ends] + [b], strict=True
        ):
            while x < y and text[x].isspace():
                x += 1
            while y > x and text[y - 1].isspace():
                y -= 1
            if x < y:
                pieces.append((x, y))

    def windows(parts, width):
        for j, (a, _) in enumerate(parts):
            for _, b in parts[j : j + width]:
                yield a, b
                if b > a + 1 and text[b - 1] in ".!?":
                    yield a, b - 1

    sentence = set(windows(units, 1)) | base
    linked = set(windows(units, 4)) | sentence
    clause = set(windows(pieces, 6)) | linked
    return {"trim": base, "sentence": sentence, "adjacent": linked, "clause": clause}


def values(text):
    parts = [m.span() for m in ATOM.finditer(text)]
    for n in [1, 16, 96]:
        yield (
            f"atom{n}",
            {(a, end) for i, (a, _) in enumerate(parts) for _, end in parts[i : i + n]},
        )


def write(path, items):
    with path.open("x") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)


def run(path, out):
    from spans import metrics, native, spans
    from units import split_text

    from replay35 import rows, verify

    verify(path)
    out.mkdir(parents=True, exist_ok=True)
    stats = defaultdict(Counter)
    ledger = []
    score = []
    with zipfile.ZipFile(path) as z, (out / "candidates.jsonl").open("x") as stream:
        for deck in ["natural", "secret"]:
            root = f"score-{deck}/"
            saved = [
                x
                for x in csv.DictReader(
                    z.read(root + "ranges.csv").decode().splitlines()
                )
                if x["arm"] == "blend"
            ]
            by_key = {
                (
                    x["id"],
                    int(x["source"]),
                    int(x["start"]),
                    int(x["end"]),
                    x["category"],
                ): x
                for x in saved
            }
            assert len(by_key) == len(saved)
            for case, rec in rows(z, deck):
                uid = case["id"]
                for i, src in enumerate(case["sources"]):
                    if src["kind"] not in ("subject", "body_excerpt"):
                        continue
                    field = "subject" if src["kind"] == "subject" else "body"
                    text = src["text"]
                    units = [(a, b) for a, b, _ in split_text(text)] or [(0, len(text))]
                    sets = intervals(text, units)
                    print(
                        json.dumps(
                            {
                                "id": uid,
                                "field": field,
                                "units": units,
                                "candidates": {k: sorted(v) for k, v in sets.items()},
                            },
                            sort_keys=True,
                        ),
                        file=stream,
                    )
                    # Budget and membership for secret alternatives, never send all to a model.
                    for arm, items in [*sets.items(), *values(text)]:
                        scope = "context" if arm in sets else "never"
                        totals = [stats[deck, f, scope, arm] for f in ("all", field)]
                        for t in totals:
                            t.update(fields=1, candidates=len(items))
                        for x in case["annotations"]:
                            cat = x["category"]
                            if x["source"] != i or (
                                cat not in CLAIMS
                                if scope == "context"
                                else cat != "never"
                            ):
                                continue
                            a, b = x["start"], x["end"]
                            assert text[a:b] == x["quote"]
                            exact = (a, b) in items
                            grounded = exact and locate(text, text[a:b]) == (a, b)
                            # Minimum extra alphanumerics in a unique single covering interval.
                            costs = [
                                sum(ch.isalnum() for ch in text[l:a] + text[b:h])
                                for l, h in items
                                if l <= a
                                and b <= h
                                and locate(text, text[l:h]) == (l, h)
                            ]
                            best = min(costs, default=None)
                            r = by_key[uid, i, a, b, cat]
                            hit = any(
                                v["origin"] == "blend"
                                and (v["start"], v["end"], v["category"]) == (a, b, cat)
                                for v in rec["documents"][i]["predicted"]
                            )
                            literal = {
                                j
                                for v in rec["documents"][i]["predicted"]
                                if v["category"] == "never"
                                for j in range(v["start"], v["end"])
                            }
                            flags = {
                                "ends_sentence_mark": int(text[b - 1] in ".!?"),
                                "never_full_literal": int(
                                    cat == "never" and set(range(a, b)) <= literal
                                ),
                                "support": 1,
                                "exact": int(exact),
                                "unique_exact": int(grounded),
                                "enclosed": int(bool(costs)),
                                "no_extra": int(best == 0),
                                "blend_exact": int(hit),
                                "blend_adequate": int(r["adequate"]),
                                "blend_leak": int(r["leak"]),
                                "leaks_without_exact": int(not exact) * int(r["leak"]),
                            }
                            for t in totals:
                                t.update(flags)
                            ledger.append(
                                dict(
                                    deck=deck,
                                    id=uid,
                                    field=field,
                                    source=i,
                                    start=a,
                                    end=b,
                                    category=cat,
                                    arm=arm,
                                    min_extra=best,
                                    **flags,
                                )
                            )
            docs = list(
                map(json.loads, z.read(root + "blend.gold-pred.jsonl").splitlines())
            )
            for comp in ("model", "union"):
                for scope, keep in [("context", CLAIMS), ("never", {"never"})]:
                    pairs = []
                    for d in docs:
                        if d["stage"] != "source":
                            continue
                        g = spans([x for x in d["gold"] if x["category"] in keep])
                        p = spans(
                            [
                                x
                                for x in d["predicted"]
                                if x["category"] in keep
                                and (comp == "union" or x["origin"] == "blend")
                            ]
                        )
                        pairs.append((g, p))
                    for method, fn in [("native", native), ("first", metrics)]:
                        for row in fn(pairs):
                            if row["category"] in keep | {"ALL"}:
                                score.append(
                                    dict(
                                        deck=deck,
                                        component=comp,
                                        scope=scope,
                                        method=method,
                                        **row,
                                    )
                                )
            for name in ("ranges", "disclosure", "utility", "jobs"):
                write(
                    out / f"{deck}-{name}.csv",
                    [
                        x
                        for x in csv.DictReader(
                            z.read(root + name + ".csv").decode().splitlines()
                        )
                        if x["arm"] == "blend"
                    ],
                )
    write(
        out / "coverage.csv",
        [
            dict(deck=k[0], field=k[1], scope=k[2], arm=k[3], **v)
            for k, v in stats.items()
        ],
    )
    write(out / "ledger.csv", ledger)
    for method in ("first", "native"):
        write(out / f"{method}.csv", [x for x in score if x["method"] == method])


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
