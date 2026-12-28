"""Isolate positive supervision from candidate boundaries using whole-unit classification."""

import json
import os
import sys
from pathlib import Path

import numpy as np
from mail.embedding import MiniLM
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from units import split_text

from expand29 import datasets
from features28 import CLAIMS, Sequence, atoms
from intake import digest, put, require
from screen28 import GRID, choose, results


def sequences(r):
    for i, s in enumerate(r["sources"]):
        if s["kind"] not in (
            "subject",
            "body_excerpt",
            "summary_statement",
            "attachment_excerpt",
        ):
            continue
        bounds = atoms(s["text"])
        yield Sequence(
            r.get("id", ""),
            i,
            s["kind"],
            s["text"],
            bounds,
            None,
            tuple(
                (x["start"], x["end"], x["category"])
                for x in r.get("annotations", [])
                if x["source"] == i and x["category"] in CLAIMS
            ),
            tuple(
                (x["start"], x["end"])
                for x in r.get("annotations", [])
                if x["source"] == i and x["category"] == "uncertain"
            ),
            tuple(
                (x["start"], x["end"]) for x in r.get("public", []) if x["source"] == i
            ),
        )


def embed(q, encoder):
    units = list(split_text(q.text))
    if not units:
        units = [(*q.offsets(0, len(q.bounds)), q.text)]
    vectors = np.stack([encoder.encode(t) for a, b, t in units])
    ranges = [q.target(a, b) for a, b, t in units]
    require(
        all(q.offsets(*v) == u[:2] for v, u in zip(ranges, units, strict=True)),
        "unit offsets",
    )
    return ranges, vectors


def trim(q, ranges):
    return [
        (a, b - 1 if b > a + 1 and q.text[slice(*q.bounds[b - 1])] in ".?!" else b)
        for a, b in ranges
    ]


class Unit:
    def __init__(self, w, b, kind):
        self.classes = CLAIMS
        self.w = w
        self.b = b
        require(
            b.shape == (len(CLAIMS),) and w.shape == (len(CLAIMS), 384),
            "parameter shapes",
        )
        self.kind = kind

    def infer(self, q, x):
        ranges, v = x
        return (trim(q, ranges) if self.kind == "trim" else ranges), expit(
            v @ self.w.T + self.b
        )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as z:
            m = json.loads(z["config"].item())
            return cls(z["w"], z["b"], m["recipe"]["unit"]), m


def train(seq, c, balance):
    features = []
    labels = []
    for q, (ranges, x) in seq:
        for v, r in zip(x, ranges, strict=True):
            a, b = q.offsets(*r)
            if any(l < b and a < h for l, h in q.review):
                continue
            features.append(v)
            labels.append(
                [
                    any(
                        l < b
                        and a < h
                        and k == cat
                        and any(t.isalnum() for t in q.text[max(a, l) : min(h, b)])
                        for l, h, k in q.gold
                    )
                    for cat in CLAIMS
                ]
            )
    y = np.array(labels, dtype=int)
    w = []
    b = []
    for target in y.T:
        if not target.any():
            w.append(np.zeros(384))
            b.append(-100.0)
        else:
            clf = LogisticRegression(
                C=c, class_weight="balanced" if balance else None, max_iter=1000
            ).fit(features, target)
            w.append(clf.coef_[0])
            b.append(clf.intercept_[0])
    return np.array(w), np.array(b), y.sum(0).tolist()


def run(root, dest):
    hashes, rows = datasets(root)
    dest.mkdir()
    encoder = MiniLM(Path(os.environ["MAIL_MODELS_DIR"]))
    batches = {
        k: [(q, embed(q, encoder)) for r in v for q in sequences(r)]
        for k, v in rows.items()
    }
    for pool in (True, False):
        for c, balanced in [(10, True), (100, True), (100, False)]:
            w, intercept, support = train(
                batches["natural", "train"]
                + (batches["secret", "train"] if pool else []),
                c,
                balanced,
            )
            for kind in ("trim", "punct"):
                name = f"{'pool' if pool else 'base'}-{kind}-{c}-{'balanced' if balanced else 'plain'}"
                out = dest / name
                out.mkdir()
                model = Unit(w, intercept, kind)
                samples = {
                    deck: [(q, model.infer(q, x)) for q, x in batches[deck, "dev"]]
                    for deck in ("natural", "secret")
                }
                curves = []
                for cut in GRID:
                    curves.extend(
                        dict(cut=cut, **r)
                        for r in results(
                            samples["natural"], CLAIMS, [cut] * len(CLAIMS)
                        )
                    )
                cuts = choose(curves, CLAIMS, [v > 0 for v in support])
                put(out / "curves.jsonl", curves)
                recipe = {
                    "backend": "mini",
                    "context": False,
                    "unit": kind,
                    "hashes": hashes,
                    "pool": pool,
                    "C": c,
                    "balanced": balanced,
                }
                meta = {"cuts": cuts, "support": support, "recipe": recipe}
                np.savez(
                    out / "weights.npz",
                    w=w,
                    b=intercept,
                    config=json.dumps(meta, sort_keys=True),
                )
                put(
                    out / "run.jsonl",
                    [dict(**meta, classes=CLAIMS, sha256=digest(out / "weights.npz"))],
                )
                for deck, z in samples.items():
                    put(
                        out
                        / ("selected.jsonl" if deck == "natural" else "transfer.jsonl"),
                        (
                            dict(deck=deck, policy=k, **r)
                            for k, v in cuts.items()
                            for r in results(z, CLAIMS, v)
                        ),
                    )
                oracle = []
                for q, (ranges, x) in batches["natural", "dev"]:
                    units = {
                        q.offsets(*r)
                        for r in (trim(q, ranges) if kind == "trim" else ranges)
                    }
                    for a, b, k in [
                        *q.gold,
                        *[
                            (a, b, "public")
                            for a, b in q.public
                            if not any(
                                l < b and a < h
                                for l, h in [*q.review, *[v[:2] for v in q.gold]]
                            )
                        ],
                    ]:
                        p = expit(encoder.encode(q.text[a:b]) @ w.T + model.b)
                        oracle.append(
                            {
                                "id": q.id,
                                "index": q.index,
                                "kind": q.kind,
                                "start": a,
                                "end": b,
                                "category": k,
                                "proposed": (a, b) in units,
                                "oracle_scores": p.tolist(),
                            }
                        )
                put(out / "oracle.jsonl", oracle)
                print(name, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
