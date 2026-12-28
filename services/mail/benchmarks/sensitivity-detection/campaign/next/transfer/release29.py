"""Bind A/B/C/F/H only. Preserve originals and audit the common representation."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from intake import (
    align,
    data,
    digest,
    index,
    norm,
    put,
    require,
    similarities,
    validate_groups,
)

LETTERS = "ABCFH"


def subject(text):
    return norm(re.sub(r"^\s*(?:(?:re|fw|fwd)\s*:\s*)+", "", text.casefold()))


def link(raw, flags):
    parent = {k: k for k in raw}

    def root(x):
        while parent[x] != x:
            x = parent[x]
        return x

    edges = []

    def union(a, b, reason):
        x, y = sorted((root(a), root(b)))
        parent[y] = x
        edges.append({"a": a, "b": b, "reason": reason})

    seen = {}
    groups = defaultdict(list)
    for uid, r in raw.items():
        sub = subject(r["subject"])
        sender = r["from_email"].casefold()
        groups[sub].append(uid)
        for kind, val in [("sender", sender), ("thread", sub)]:
            if kind == "thread" and len(val.split()) < 2:
                continue
            # Keep digits when linking within-split threads. Ignore generic cross-split subject collisions here.
            if kind == "thread":
                val = " ".join(
                    re.findall(
                        r"\w+",
                        re.sub(
                            r"^\s*(?:(?:re|fw|fwd)\s*:\s*)+",
                            "",
                            r["subject"].casefold(),
                        ),
                    )
                )
            key = (kind, val, uid[0] in "ch")
            if key in seen:
                union(seen[key], uid, kind)
            seen[key] = uid
    for f in flags:
        union(f["a"], f["b"], "body")
    return {k: "observed-" + root(k) for k in raw}, edges, groups


def normalize(g, author):
    # A/B/F mirror reviews. C carries prose notes. H lists separate review ranges.
    ann = []
    pending = []
    for v in g["annotations"] + (g["ambiguities"] if author == "H" else []):
        t = v["tier"]
        k = t if t in ("uncertain", "never") else v["category"]
        x = {**v, "raw_category": v["category"], "category": k}
        ann.append(x)
        if t == "uncertain":
            pending.append(x)
    if author in "ABF":

        def fields(items):
            return Counter(
                (x["field"], x["start"], x["end"], x["quote"]) for x in items
            )

        require(fields(pending) == fields(g["ambiguities"]), "review mismatch")
    return {**g, "annotations": ann, "ambiguities": pending}


def prepare_release(src, out, screen):
    paths = json.loads(Path(__file__).with_name("released.json").read_bytes())
    require(len(paths) == 20, "wrong files")
    for item in paths:
        require(digest(src / item["path"]) == item["sha256"], "release digest")
    raw = {}
    aligned = []
    for i, author in enumerate(LETTERS):
        split = "dev" if author in "CH" else "train"
        batch = paths[i * 4 : i * 4 + 4]
        msg, labels = (index(data(src / d["path"])) for d in batch[:2])
        require(
            msg.keys() == labels.keys() and not (raw.keys() & msg.keys()), "bad ids"
        )
        for j in (0, 1):
            require(
                batch[j]["sha256"] in (src / batch[j + 2]["path"]).read_text(),
                "manifest mismatch",
            )
        raw.update(msg)
        for k, r in msg.items():
            meta = {
                "split": split,
                "author_id": "writer-" + author,
                "deck": "natural" if author in "ABC" else "secret",
                "family_id": k,
            }
            x = align(r, normalize(labels[k], author), meta)
            aligned.append(x)
    flags = list(similarities(aligned))
    families, edges, groups = link(raw, flags)
    splits = {r["id"]: r["split"] for r in aligned}
    shared = [ids for ids in groups.values() if len({splits[k] for k in ids}) > 1]
    repeated = {k for ids in shared for k in ids}
    candidates = list(data(screen))
    require(
        all(
            splits[x["train"]] == "train" and splits[x["dev"]] == "dev"
            for x in candidates
        ),
        "pair direction",
    )
    quarantine = {families[x["train"]] for x in candidates}
    require(
        all(families[k] in quarantine for k in repeated if splits[k] == "train"),
        "unreviewed subject",
    )
    for r in aligned:
        r["quarantine"] = r.get("split") == "train" and families[r["id"]] in quarantine
        r["family_id"] = families[r["id"]]
        r["omit_training_subject"] = r["split"] == "train" and r["id"] in repeated
    out.mkdir()
    put(
        out / "groups.jsonl",
        (
            {
                k: r[k]
                for k in (
                    "id",
                    "author_id",
                    "family_id",
                    "deck",
                    "split",
                    "omit_training_subject",
                    "quarantine",
                )
            }
            for r in aligned
        ),
    )
    put(out / "edges.jsonl", edges)
    put(out / "duplicates.jsonl", flags)
    put(out / "recurrent-subjects.jsonl", shared)
    require(not any(f["cross_split"] for f in flags), "body overlap")
    validate_groups(aligned)
    put(out / "quarantine.jsonl", (r for r in aligned if r["quarantine"]))
    aligned = [r for r in aligned if not r["quarantine"]]
    stats = []
    for deck in ("natural", "secret"):
        for split in ("train", "dev"):
            part = [r for r in aligned if r["deck"] == deck and r["split"] == split]
            path = out / f"{deck}-{split}.jsonl"
            put(path, part)
            stats.append(
                {
                    "file": path.name,
                    "sha256": digest(path),
                    "n": len(part),
                    "families": len({r["family_id"] for r in part}),
                    "labels": Counter(
                        x["category"] for r in part for x in r["annotations"]
                    ),
                    "public": sum(len(r["public"]) for r in part),
                }
            )
    put(
        out / "audit.jsonl",
        [
            {
                "splits": stats,
                "duplicate_bodies": len(flags),
                "recurrent_subjects": shared,
            }
        ],
    )
    print(len(aligned), len(set(families.values())), len(edges), shared)


if __name__ == "__main__":
    prepare_release(*map(Path, sys.argv[1:]))
