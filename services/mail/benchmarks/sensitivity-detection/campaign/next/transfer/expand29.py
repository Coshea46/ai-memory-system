"""Second screen. Pool only released training batches. Evaluate both tasks on separate decks."""

import functools
import operator
import os
import random
import string
import sys
from pathlib import Path

from features28 import CLAIMS, Frozen, annotated
from heads28 import Head
from intake import data, digest, put, require, validate_groups
from screen28 import learn, predict, results


def augment(rows):
    rng = random.Random(291)
    digits = string.digits
    letters = string.ascii_lowercase

    def seq(seq, n):
        return "".join(rng.choices(seq, k=n))

    for r in rows:
        require(r["split"] == "train", "train augmentation only")
        for x in r["annotations"]:
            if x["category"] != "never":
                continue
            i, a, b = x["source"], x["start"], x["end"]
            s = r["sources"][i]
            if s["kind"] not in ("subject", "body_excerpt"):
                continue
            if any(
                y is not x
                and y["category"] in ("never", "uncertain")
                and y["source"] == i
                and y["start"] < b
                and a < y["end"]
                for y in r["annotations"]
            ):
                continue
            for val in [
                seq(digits, rng.choice([3, 4, 6, 8, 10, 16])),
                "https://" + seq(letters, 6) + ".invalid/" + seq(letters + digits, 12),
                " ".join(seq(digits, n) for n in rng.choice([[4] * 4, [2, 2], [3, 3]])),
                seq(letters, 6) + "-" + seq(letters, 4),
            ]:
                source = {**s, "text": s["text"][:a] + val + s["text"][b:]}
                shift = len(val) - (b - a)
                labels = []
                for y in r["annotations"]:
                    if y["source"] != i or y["category"] not in ("never", "uncertain"):
                        continue
                    start = y["start"] + (shift if y["start"] >= b else 0)
                    end = y["end"] + (shift if y["end"] >= b else 0)
                    labels.append(
                        {
                            **y,
                            "source": 0,
                            "start": start,
                            "end": end,
                            "quote": source["text"][start:end],
                        }
                    )
                yield {
                    "id": r["id"],
                    "sources": [source],
                    "annotations": labels,
                    "public": [],
                    "split": "train",
                }


def datasets(root):
    files = {}
    rows = {}
    for entry in next(data(root / "audit.jsonl"))["splits"]:
        path = root / entry["file"]
        require(digest(path) == entry["sha256"], "split mismatch")
        files[path.name] = entry["sha256"]
        deck, split = path.stem.split("-")
        batch = list(data(path))
        require(
            all(
                x["split"] == split and x["deck"] == deck and not x["quarantine"]
                for x in batch
            ),
            "invalid split",
        )
        rows[deck, split] = batch
    validate_groups(functools.reduce(operator.iadd, rows.values(), []))
    return files, rows


def run(root, dest, backend):
    files, rows = datasets(root)
    dest.mkdir()
    frozen = Frozen(os.environ["MAIL_MODELS_DIR"], backend)
    train = rows["natural", "train"] + rows["secret", "train"]
    tasks = CLAIMS + ("never",)
    enc = lambda batch: [q for r in batch for q in annotated(frozen, r, tasks, False)]
    fit = enc(train)
    val = {k: enc(rows[k, "dev"]) for k in ("secret", "natural")}
    extra = enc(augment(train))
    print(len(fit), len(extra), flush=True)
    from dataclasses import replace

    for deck, classes in [("secret", ("never",)), ("natural", CLAIMS)]:

        def project(batch, cls=classes):
            return [
                replace(q, gold=tuple(x for x in q.gold if x[2] in cls)) for q in batch
            ]

        for name, mode, epochs in [
            ("pool", "gru", 6),
            ("extra", "gru", 6),
            ("linear", "token", 9),
            ("rank", "value" if deck == "secret" else "phrase", 5),
        ]:
            if name == "extra" and deck == "natural":
                continue
            target = dest / (deck + "-" + name)
            recipe = {
                "mode": mode,
                "epochs": epochs,
                "seed": 2911,
                "balance": True,
                "hard": name == "rank",
                "decay": 0.01,
                "context": False,
                "backend": backend,
                "hashes": files,
                "pool": True,
                "augmented": name == "extra",
            }
            learn(
                project(fit + (extra if name == "extra" else [])),
                project(val[deck]),
                classes,
                recipe,
                target,
            )
            h, m = Head.load(target / "weights.npz")
            other = "natural" if deck == "secret" else "secret"
            samples = [(q, predict(h, q)) for q in project(val[other])]
            put(
                target / "transfer.jsonl",
                (
                    dict(deck=other, policy=k, **r)
                    for k, v in m["cuts"].items()
                    for r in results(samples, classes, v)
                ),
            )
            print(target, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
