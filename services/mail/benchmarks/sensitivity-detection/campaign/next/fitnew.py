import json
import sys
from collections import Counter
from pathlib import Path

from assess import diagnostics
from corpus import CATS
from fixture import labels
from mail.processing.parse import parse
from study import write

from claim import Head, spans
from deck import cases

GRID = [
    0.025,
    0.05,
    0.1,
    0.15,
    0.2,
    0.25,
    0.3,
    0.35,
    0.4,
    0.45,
    0.5,
    0.55,
    0.6,
    0.65,
    0.7,
    0.75,
    0.8,
    0.85,
    0.9,
    0.95,
]
KEYS = [
    "sentence/target/base",
    "regroup/target/base",
    "sentence/target/rich",
    "clause/target/rich",
    "join/target/rich",
    "join/cues/rich",
    "clause/cues/rich",
    "clause/concat/rich",
    "clause/marked/rich",
    "clause/separate/rich",
]


def evaluate(rows, cut, policy, cat=None):
    d = Counter()
    for uid, src, g, parts, x in rows:
        p = spans(src, parts, x, cut, policy)
        if cat:
            p = [z for z in p if z[-1] == cat]
            g = [z for z in g if z[-1] == cat]
        z = diagnostics(g, p, src)
        d.update(z)
        d.update(
            tp=len(set(p) & set(g)),
            pred=len(p),
            n=len(g),
            public_flagged=int(not g and bool(p)),
            abstain=any(t[-1] == "never" for t in p),
        )
    a, b, t = d["n"], d["pred"], d["tp"]
    d.update(
        precision=t / b if b else 0,
        recall=t / a,
        f2=5 * t / (4 * a + b),
        f1=2 * t / (a + b),
    )
    return dict(d)


def calibrate(folder):
    grid = []
    scores = []
    choices = {}
    with (folder / "calibration.jsonl").open("w") as raw:
        for key in KEYS:
            h = Head(key)
            rows = []
            for c in cases("calibrate"):
                src = parse(c["mime"].encode()).sources
                g = [z for z in labels(c, src) if z[-1] in CATS]
                parts, x = h.predict(src)
                rows.append((c["id"], src, g, parts, x))
                print(
                    json.dumps(
                        {
                            "model": key,
                            "id": c["id"],
                            "parts": parts,
                            "scores": x.tolist(),
                        }
                    ),
                    file=raw,
                )
            cuts = []
            for cat in (None, *CATS):
                curve = [
                    dict(
                        model=key,
                        category=cat or "ALL",
                        cut=t,
                        **evaluate(rows, [t] * 6, "local", cat),
                    )
                    for t in GRID
                ]
                optimum = max(
                    curve, key=lambda r: (r["f2"], -r["over"], -abs(r["cut"] - 0.5))
                )
                cuts.append(optimum["cut"])
                grid.extend(curve)
            choices[key] = {"global_cut": cuts[0], "per": cuts[1:]}
            for rule, v in [
                ("old", [0.35] * 6),
                ("global", [cuts[0]] * 6),
                ("per", cuts[1:]),
            ]:
                for policy in (
                    ["local", "follow", "cautious"]
                    if key.startswith("clause")
                    else ["local"]
                ):
                    result = evaluate(rows, v, policy)
                    scores.append(
                        dict(
                            model=key, count=h.count, rule=rule, policy=policy, **result
                        )
                    )
            print(key, cuts, flush=True)
    write(folder / "claim-grid.csv", grid)
    write(folder / "claim-screen.csv", scores)
    (folder / "cuts.json").write_text(json.dumps(choices, indent=2))


if __name__ == "__main__":
    calibrate(Path(sys.argv[1]))
