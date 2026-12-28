"""SD-09/10 exact-coordinate source diagnosis before Mail publication."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse
from score import T
from spans import item, metrics, native
from study import write

from corpus import CATS, batch
from fit import NAMES, read
from units import exact, rows


def lines(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def flatten(items):
    return sorted({tuple(v[:4]) for v in items})


def diagnostics(g, p, src):
    stats = Counter()

    def points(h):
        covered = Counter()
        for i, a, b, c in h:
            for j in range(a, b):
                covered[i, j] = max(covered[i, j], T.levels[c])
        return covered

    truth = points(g)
    mask = points(p)
    for i, s in enumerate(src):
        for j, char in enumerate(s.text):
            if char.isalnum() and not truth[i, j]:
                stats["public"] += 1
                stats["over"] += mask[i, j] > 0
    for i, a, b, c in g:
        lev = T.levels[c]
        x = [mask[i, j] for j in range(a, b) if src[i].text[j].isalnum()]
        assert x
        scope = "claim" if c in CATS else "secret" if c == "never" else "other"
        stats[scope] += 1
        stats[scope + "_under"] += min(x) < lev
        stats[scope + "_some"] += 0 < max(x) and min(x) < lev
        stats["matched_bounds_wrong_tier"] += any(
            (j, lo, hi) == (i, a, b) and T.levels[t] != lev for j, lo, hi, t in p
        )
        stats["higher"] += min(x) > lev
        stats["lower"] += 0 < min(x) < lev
    return stats


def record(sources, hits, origin):
    return [
        dict(source=i, **item(sources[i].text, a, b, c, extra[0] if extra else origin))
        for i, a, b, c, *extra in hits
    ]


def evaluate(split, src, gold, fixed, arms, folder, failures):
    summary = []
    bytype = []
    sem = []
    example = []
    with (folder / (split + ".pred.jsonl")).open("w") as sink:
        for name, values in arms.items():
            for uid, s in src.items():
                assert uid in values
                print(
                    json.dumps(
                        {
                            "run": name,
                            "split": split,
                            "id": uid,
                            "stage": "source",
                            "failed": uid in failures[name],
                            "predicted": record(s, values[uid], name),
                        },
                        ensure_ascii=False,
                    ),
                    file=sink,
                )
            for union in [False, True] if fixed and name != "fixed" else [False]:
                docs = defaultdict(list)
                tot = Counter()
                tag = {
                    "split": split,
                    "model": name,
                    "component": "union"
                    if union
                    else "model"
                    if name != "fixed"
                    else "fixed",
                }
                for uid, s in src.items():
                    if uid in failures[name]:
                        continue
                    g = gold[uid]
                    p = flatten(values[uid] + (fixed[uid] if union else []))
                    stats = diagnostics(g, p, s)
                    tot.update(stats)
                    example.append(dict(**tag, id=uid, **stats))
                    for i in range(len(s)):
                        for subset, func in [
                            ("all", lambda c: True),
                            ("claims", lambda c: c in CATS),
                            ("values", lambda c: c not in CATS),
                        ]:
                            docs[subset].append(
                                tuple(
                                    sorted(
                                        [
                                            (a, b, c)
                                            for j, a, b, c in z
                                            if i == j and func(c)
                                        ]
                                    )
                                    for z in (g, p)
                                )
                            )
                for sub, data in docs.items():
                    key = dict(**tag, subset=sub)
                    typed = list(metrics(data))
                    bytype.extend(dict(**key, **x) for x in typed)
                    sem.extend(dict(**key, **x) for x in native(data))
                    summary.append(
                        dict(
                            **key,
                            cases=len(src),
                            failed=len(failures[name]),
                            **typed[0],
                            **tot,
                        )
                    )
    for key, table in [
        ("summary", summary),
        ("bytype", bytype),
        ("sem", sem),
        ("diagnostics", example),
    ]:
        write(folder / (split + "." + key + ".csv"), table)


def process(folder, split, qwen):
    cases = batch(split)
    src = {c["id"]: parse(c["mime"].encode()).sources for c in cases}
    gold = {c["id"]: sorted(labels(c, src[c["id"]])) for c in cases}
    with (folder / (split + ".gold.jsonl")).open("w") as f:
        for uid, s in src.items():
            print(
                json.dumps(
                    {
                        "id": uid,
                        "split": split,
                        "sources": [
                            {"kind": v.kind, "locator": v.locator, "text": v.text}
                            for v in s
                        ],
                        "gold": record(s, gold[uid], "authored"),
                    },
                    ensure_ascii=False,
                ),
                file=f,
            )
    frozen = json.loads((folder / "frozen.json").read_text())
    assert frozen == json.loads(Path(__file__).with_name("frozen.json").read_text())
    arms = {}
    failures = defaultdict(set)
    data = rows(split)
    for model in NAMES if split != "pool" else ["mini"]:
        conf = frozen[model]
        scores = read(model, split, folder)
        assert list(scores) == (
            [conf["winner"]] if split == "legacy" else list(conf["cuts"])
        )
        for v, x in scores.items():
            key = model + "/" + v
            hits = arms[key] = {uid: [] for uid in src}
            for (uid, u), vec in zip(data, x, strict=True):
                for cat, t in zip(CATS, vec, strict=True):
                    if t >= conf["cuts"][v]:
                        hits[uid].append((u["source"], u["start"], u["end"], cat))
    fixed = {}
    for mode in ["access", "broad"]:
        arms[mode] = {uid: exact(s, mode) for uid, s in src.items()}
    if split != "pool":
        for model in ["fixed", "small", "base"]:
            name = "fixed" if model == "fixed" else "span-" + model
            arms[name] = {
                x["id"]: x["hits"]
                for x in lines(folder / (model + ".spans"))
                if x["split"] == split
            }
            assert arms[name].keys() == src.keys()
        fixed = arms["fixed"]
        for name in (
            "mini",
            "gli-base",
            "gliner-base",
            "nli-xsmall",
            "mini+gliner-base",
            "mini+gliner-base+entities",
        ):
            hits = arms[name + "+access"] = {}
            for uid in src:
                hits[uid] = [[*r, "access"] for r in arms["access"][uid]]
                for key in name.split("+"):
                    if key == "entities":
                        hits[uid].extend(
                            r for r in arms["span-base"][uid] if r[3] not in CATS
                        )
                    else:
                        full = key + "/" + frozen[key]["winner"]
                        hits[uid].extend([*r, full] for r in arms[full][uid])
    if qwen and split == "fresh":
        for r in (
            *lines(folder / "qfresh.jsonl"),
            *lines(folder / "slots.fresh.jsonl"),
        ):
            name = "qwen-" + r["mode"]
            target = arms.setdefault(name, {})
            assert r["id"] not in target
            target[r["id"]] = r.get("hits", [])
            if "failed" in r:
                failures[name].add(r["id"])
        assert sum(name.startswith("qwen-") for name in arms) == 7
    evaluate(split, src, gold, fixed, arms, folder, failures)


if __name__ == "__main__":
    for split in sys.argv[2:]:
        process(Path(sys.argv[1]), split, True)
