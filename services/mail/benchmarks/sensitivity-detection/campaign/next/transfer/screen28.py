"""Train only on the training split. Estimate tradeoffs only on development."""

import argparse
import os
from collections import Counter, defaultdict
from pathlib import Path

from features28 import CLAIMS, Frozen, annotated, proposals
from heads28 import TOKEN, decode, fit, predict
from intake import data, digest, put, require, validate_groups

GRID = tuple(
    x / 100
    for x in (
        2,
        5,
        10,
        15,
        20,
        25,
        30,
        35,
        40,
        45,
        50,
        55,
        60,
        65,
        70,
        75,
        80,
        85,
        90,
        95,
    )
)


def coverage(q, mode):
    base = set(proposals(q, mode)) if mode not in TOKEN else None
    for a, b, k in q.gold:
        i, j = q.target(a, b)
        possible = q.offsets(i, j) == (a, b)
        yield {
            "id": q.id,
            "index": q.index,
            "kind": q.kind,
            "start": a,
            "end": b,
            "category": k,
            "representable": possible,
            "proposed": possible and (base is None or (i, j) in base),
        }


def counts(q, pred, k):
    gold = {(a, b) for a, b, y in q.gold if y == k}
    hits = {(a, b) for a, b, y in pred if y == k}

    def pos(ranges):
        return {j for l, h in ranges for j in range(l, h) if q.text[j].isalnum()}

    g = pos(gold)
    p = pos(hits)
    all_labels = pos([x[:2] for x in q.gold] + list(q.review))
    return Counter(
        sources=1,
        gold=len(gold),
        exact=len(gold & hits),
        predicted=len(hits),
        covered=sum(pos([x]) <= p for x in gold),
        gold_chars=len(g),
        matched_chars=len(g & p),
        outside_task_chars=len(p - all_labels),
    )


def results(samples, classes, cuts):
    rows = defaultdict(Counter)
    for q, y in samples:
        pred = list(decode(q, classes, y, cuts))
        for k in classes:
            c = counts(q, pred, k)
            for field in (q.kind, "combined"):
                for category in (k, "ALL"):
                    rows[field, category].update(c)
                    if category == "ALL" and k != classes[0]:
                        rows[field, category]["sources"] -= 1
    for (field, k), c in sorted(rows.items()):
        tp, g, p = c["exact"], c["gold"], c["predicted"]
        yield dict(
            field=field,
            category=k,
            **c,
            precision=tp / p if p else None,
            recall=tp / g if g else None,
            f1=2 * tp / (g + p) if g else None,
            f2=5 * tp / (4 * g + p) if g else None,
        )


def choose(rows, classes, enabled):
    def pick(k):
        opts = [r for r in rows if r["field"] == "combined" and r["category"] == k]
        require(opts and opts[0]["gold"], "no development support for calibration")
        win = max(
            opts,
            key=lambda r: (r["f2"], r["covered"], -r["outside_task_chars"], r["cut"]),
        )
        return win["cut"]

    base = pick("ALL")
    per = []
    for k, on in zip(classes, enabled, strict=True):
        support = sum(
            r["gold"]
            for r in rows
            if r["cut"] == GRID[0] and r["category"] == k and r["field"] == "combined"
        )
        per.append((pick(k) if support >= 15 else base) if on else 2.0)
    return {"global_cut": [base if on else 2.0 for on in enabled], "category": per}


def learn(parts, dev, classes, recipe, dest):
    dest.mkdir()
    mode = recipe["mode"]
    model, support = fit(
        parts,
        classes,
        **{
            k: v
            for k, v in recipe.items()
            if k in ("mode", "balance", "epochs", "seed", "decay", "hard")
        },
    )
    enabled = [(n[0] if isinstance(n, list) else n) > 0 for n in support]
    if not any(enabled):
        put(
            dest / "run.jsonl",
            [
                {
                    "recipe": recipe,
                    "support": support,
                    "excluded": "no positive training spans available",
                }
            ],
        )
        put(dest / "oracle.jsonl", (r for q in dev for r in coverage(q, mode)))
        return
    samples = [(q, predict(model, q)) for q in dev]
    rows = []
    for cut in GRID:
        cuts = [cut if ok else 2.0 for ok in enabled]
        rows.extend(dict(cut=cut, **r) for r in results(samples, classes, cuts))
    put(dest / "curves.jsonl", rows)
    cuts = choose(rows, classes, enabled)
    model.save(
        dest / "weights.npz", {"recipe": recipe, "support": support, "cuts": cuts}
    )
    put(
        dest / "selected.jsonl",
        (
            dict(policy=k, **r)
            for k, v in cuts.items()
            for r in results(samples, classes, v)
        ),
    )
    # Never introduce oracle ranges to calibration or the worker.
    diag = []
    for q in dev:
        checked = list(coverage(q, mode))
        if mode not in TOKEN:
            ranges, p = predict(model, q, oracle=True)
            lookup = {
                q.offsets(*pair): row.tolist()
                for pair, row in zip(ranges, p, strict=True)
            }
            for r in checked:
                r["oracle_scores"] = lookup.get((r["start"], r["end"]))
            for a, b in q.public:
                if not any(
                    l < b and a < h for l, h in [*q.review, *[v[:2] for v in q.gold]]
                ):
                    checked.append(
                        {
                            "id": q.id,
                            "index": q.index,
                            "kind": q.kind,
                            "start": a,
                            "end": b,
                            "category": "public",
                            "oracle_scores": lookup.get((a, b)),
                        }
                    )
        diag.extend(checked)
    put(dest / "oracle.jsonl", diag)
    put(
        dest / "run.jsonl",
        [
            {
                "recipe": recipe,
                "classes": classes,
                "cuts": cuts,
                "support": support,
                "sha256": digest(dest / "weights.npz"),
            }
        ],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("prepared", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--deck", choices=["natural", "secret"], required=True)
    p.add_argument("--backend", choices=["mini", "xsmall"], default="mini")
    p.add_argument("--context", action="store_true")
    args = p.parse_args()
    meta = next(iter(data(args.prepared / "audit.jsonl")))
    rows = {}
    hashes = {}
    for s in meta["splits"]:
        if s["file"] not in {args.deck + "-train.jsonl", args.deck + "-dev.jsonl"}:
            continue
        path = args.prepared / s["file"]
        require(digest(path) == s["sha256"], "split hash")
        split = path.stem.split("-")[1]
        rows[split] = list(data(path))
        require(
            all(r["split"] == split and r["deck"] == args.deck for r in rows[split]),
            "wrong split",
        )
        hashes[split] = s["sha256"]
    require(set(rows) == {"train", "dev"}, "both splits required")
    validate_groups(rows["train"] + rows["dev"])
    model = Frozen(os.environ["MAIL_MODELS_DIR"], args.backend)
    classes = ("never",) if args.deck == "secret" else CLAIMS
    sets = {
        k: [q for r in v for q in annotated(model, r, classes, args.context)]
        for k, v in rows.items()
    }
    args.dest.mkdir()
    rank = "value" if args.deck == "secret" else "phrase"
    for name, mode, balance, hard, decay in [
        ("sentence", "sentence", True, False, 0.01),
        ("token", "token", True, False, 0.01),
        ("gru", "gru", True, False, 0.01),
        ("plain", "gru", False, False, 0.01),
        ("regularized", "gru", True, False, 0.1),
        ("random", rank, True, False, 0.01),
        ("hard", rank, True, True, 0.01),
    ]:
        recipe = {
            "mode": mode,
            "epochs": 5,
            "seed": 2801,
            "balance": balance,
            "hard": hard,
            "decay": decay,
            "backend": args.backend,
            "context": args.context,
            "hashes": hashes,
        }
        learn(sets["train"], sets["dev"], classes, recipe, args.dest / name)


if __name__ == "__main__":
    main()
