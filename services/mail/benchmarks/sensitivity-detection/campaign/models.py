"""Strict multi-label score interfaces. Always include all configured claim categories."""

import hashlib
import json
import random
import resource
import sys
from functools import lru_cache
from time import monotonic

import numpy as np
from mail.embedding import MiniLM

from corpus import CATS
from training import bank
from units import HYP, LABELS, ROOT, render, rows


class BudgetError(ValueError):
    pass


def budget(lengths):
    if not lengths or min(lengths) <= 0 or max(lengths) > 512:
        raise BudgetError("encoder length outside budget")
    return max(lengths)


def validate(matrix, n):
    x = np.asarray(matrix, dtype=float)
    if (
        x.shape != (n, len(CATS))
        or not np.isfinite(x).all()
        or np.any((x < 0) | (x > 1))
    ):
        raise ValueError("invalid or incomplete predictions")
    return x


def vector(items, labels, score):
    d = {v["label"]: v[score] for v in items}
    if len(items) != len(labels) or set(d) != set(labels):
        raise ValueError("lost or repeated label")
    return [float(d[k]) for k in labels]


@lru_cache(None)
def mini():
    return MiniLM(ROOT)


@lru_cache(10000)
def embed(t):
    return mini().encode(t)


@lru_cache(None)
def examples():
    b = list(bank())
    return b, np.stack([embed(t) for t, c in b])


def demos(mode, text):
    if mode == "zero":
        return []
    pairs, x = examples()
    if mode == "fixed":
        return [pairs[i] for i in (0, 12, 24, 36, 48, 60, 72, 73)]
    retrieved = [pairs[j] for j in np.argsort(-(x @ embed(text)), kind="stable")[:8]]
    if mode == "retrieve":
        return retrieved
    if mode != "random":
        raise ValueError(mode)
    rng = random.Random(hashlib.sha256(text.encode()).hexdigest())
    pool = [p for p in pairs if p not in retrieved]
    chosen = []
    for a, cat in retrieved:
        rng.shuffle(pool)
        pick = min(pool, key=lambda p: abs(len(p[0]) + len(p[1]) - len(a) - len(cat)))
        pool.remove(pick)
        chosen.append(pick)
    return chosen


class Linear:
    def __init__(self):
        from sklearn.linear_model import LogisticRegression

        pairs = list(bank(True))
        self.x = np.stack([embed(t) for t, c in pairs])
        self.y = np.array([[float(c == k) for k in CATS] for t, c in pairs])
        self.clf = [
            LogisticRegression(C=18, class_weight="balanced", random_state=17).fit(
                self.x, t
            )
            for t in self.y.T
        ]

    def run(self, units, variant):
        x = np.stack([embed(render(u, "context" in variant)) for u in units])
        if variant.startswith("knn"):
            sim = x @ self.x.T
            return np.stack(
                [
                    ((sim[:, self.y[:, i] > 0].max(axis=1) + 1) / 2).clip(0, 1)
                    for i in range(len(CATS))
                ],
                axis=1,
            )
        return np.stack([m.predict_proba(x)[:, 1] for m in self.clf], axis=1)


class Guard:
    """Intercept the exact complete rendered input in the pinned upstream pipeline."""

    def __init__(self, tok):
        self.tok = tok
        self.lengths = []

    def __getattr__(self, k):
        return getattr(self.tok, k)

    def __call__(self, inputs, **kw):
        kw.pop("max_length", None)
        kw["truncation"] = False
        result = self.tok(inputs, **kw)
        lens = result["attention_mask"].sum(dim=1).tolist()
        budget(lens)
        self.lengths.extend(lens)
        return result


class GLClass:
    def __init__(self, name):
        from gliclass import GLiClassModel, ZeroShotClassificationPipeline
        from transformers import AutoTokenizer

        folder = str(ROOT / name)
        model = GLiClassModel.from_pretrained(folder).eval()
        tok = AutoTokenizer.from_pretrained(folder, local_files_only=True)
        self.pipe = ZeroShotClassificationPipeline(
            model,
            tok,
            max_length=512,
            classification_type="multi-label",
            device="cpu",
            progress_bar=False,
        )
        self.guard = self.pipe.pipe.tokenizer = Guard(tok)

    def run(self, units, variant):
        mode = variant.split("-")[-1]
        labs = list(CATS) if variant.startswith("short") else LABELS
        names = dict(zip(CATS, labs))
        names["public"] = "public routine statement"
        labels = list(names.values())
        texts = [render(u, "context" in variant) for u in units]
        samples = (
            [
                [{"text": a, "labels": [names[c]]} for a, c in demos(mode, u["text"])]
                for u in units
            ]
            if mode != "zero"
            else None
        )
        self.guard.lengths = []
        out = self.pipe(
            texts,
            labels,
            batch_size=8,
            threshold=0.0,
            prompt="Select every type of private information actually disclosed by the target. General topics are public. ",
            examples=samples,
        )
        if len(self.guard.lengths) != len(texts):
            raise ValueError("missing rendered input")
        self.length = max(self.guard.lengths)
        return [vector(v, labels, "score")[:-1] for v in out]


class GLiner:
    def __init__(self, name):
        from assets import checkpoint
        from gliner2 import AutoExtractor

        self.m = AutoExtractor.from_pretrained(
            str(checkpoint(ROOT, name)), map_location="cpu"
        ).eval()

    def run(self, units, variant):
        labs = list(CATS) if variant.startswith("short") else LABELS
        task = {
            "sensitive personal information": {
                "labels": labs,
                "multi_label": True,
                "cls_threshold": 0.0,
            }
        }
        texts = [render(u, "context" in variant) for u in units]
        schema = self.m._classification_schema(task)
        self.length = budget(
            [
                len(
                    self.m.processor.transform_record(t, schema, max_len=None).input_ids
                )
                for t in texts
            ]
        )
        out = self.m.batch_classify_text(
            texts,
            task,
            threshold=0.0,
            include_confidence=True,
            max_len=None,
            batch_size=8,
        )
        return [vector(a[next(iter(task))], labs, "confidence") for a in out]


class NLI:
    def __init__(self, name):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.t = AutoTokenizer.from_pretrained(ROOT / name, local_files_only=True)
        self.m = AutoModelForSequenceClassification.from_pretrained(
            ROOT / name, local_files_only=True
        ).eval()
        self.e = next(
            k for k, v in self.m.config.id2label.items() if v.lower() == "entailment"
        )

    def run(self, units, variant):
        import torch

        pairs = [(render(u, "context" in variant), h) for u in units for h in HYP]
        scores = []
        self.length = 0
        with torch.no_grad():
            for i in range(0, len(pairs), 16):
                x = self.t(
                    pairs[i : i + 16],
                    truncation=False,
                    padding=True,
                    return_tensors="pt",
                )
                self.length = max(self.length, budget(x.attention_mask.sum(1).tolist()))
                scores.extend(self.m(**x).logits.softmax(1)[:, self.e].tolist())
        return np.array(scores).reshape(len(units), len(CATS))


def load(model):
    if model == "mini":
        return Linear()
    engine, size = model.split("-")
    return {"gliner": GLiner, "gli": GLClass, "nli": NLI}[engine](size)


def variants(name):
    if name == "mini":
        return ["linear", "linear-context", "knn"]
    if name.startswith("nli"):
        return ["local", "context"]
    result = ["short-zero", "long-zero", "long-context-zero"]
    if name.startswith("gli-"):
        result += ["long-fixed", "long-random", "long-retrieve"]
    return result


def predict(m, units, v):
    return validate(m.run(units, v), len(units))


def main(name, split, vs):
    start = monotonic()
    model = load(name)
    data = rows(split)
    print(
        json.dumps(
            {
                "model": name,
                "split": split,
                "load_s": monotonic() - start,
                "units": len(data),
            }
        ),
        flush=True,
    )
    for variant in vs or variants(name):
        if name != "mini":
            dummy = dict(data[0][1], text="neutral " * 800 + "UNSEEN_TAIL")
            try:
                predict(model, [dummy], variant)
            except BudgetError:
                pass
            else:
                raise AssertionError("missed over-budget tail")
        for i in range(0, len(data), 64):
            chunk = data[i : i + 64]
            start = monotonic()
            vals = predict(model, [u for _, u in chunk], variant)
            print(
                json.dumps(
                    {
                        "variant": variant,
                        "first": i,
                        "scores": vals.tolist(),
                        "seconds": monotonic() - start,
                        "peak": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "tokens": getattr(model, "length", None),
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
