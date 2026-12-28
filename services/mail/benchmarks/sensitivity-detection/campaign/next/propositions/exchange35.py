"""Benchmark-only v1 exchange validation. No inference, repair or access decisions."""

import hashlib
import json
import sys
from pathlib import Path

from mail.policy import Taxonomy

VERSION = "mail-propositions/1.0"
FIELDS = {"subject", "from_name", "from_email", "body"}
CLAIMS = {
    "health",
    "finance",
    "legal",
    "disciplinary",
    "application_status",
    "private_meeting",
}
ATTR = ("category", "voice", "actor", "mode")


def require(condition, label):
    if not condition:
        raise ValueError(label)


def inside(small, big):
    return small[0] == big[0] and big[1] <= small[1] < small[2] <= big[2]


def intersect(a, b):
    return a[0] == b[0] and max(a[1], b[1]) < min(a[2], b[2])


def ranges(raw, values, allow_empty=False):
    require(type(values) is list and (allow_empty or values), "missing ranges")
    for i, v in enumerate(values):
        require(type(v) is list and len(v) == 4, "range shape")
        field, a, b, q = v
        require(
            field in FIELDS
            and type(a) is type(b) is int
            and 0 <= a < b <= len(raw[field]),
            "range bounds",
        )
        require(raw[field][a:b] == q and q.strip(), "unverified quote")
        require(
            not any(intersect(v, y) for y in values[:i]),
            "overlapping ranges within one list",
        )
    return values


def validate(raw, row, taxonomy):
    require(
        set(raw) == FIELDS | {"id"}
        and all(type(v) is str for v in raw.values())
        and raw["id"],
        "raw fields",
    )
    require(
        set(row) == {"id", "version", "checked", "items", "public"}
        and row["version"] == VERSION
        and row["id"] == raw["id"],
        "record identity",
    )
    require(
        type(row["checked"]) is list
        and len(row["checked"]) == 4
        and set(row["checked"]) == FIELDS,
        "field coverage",
    )
    require(type(row["items"]) is list, "missing items")
    seen = set()
    for x in row["items"]:
        k = x["category"]
        require(k in taxonomy.levels or k == "uncertain", "unsupported category")
        keys = {"category", "parts", "links"}
        parts = ranges(raw, x["parts"])
        ranges(raw, x["links"], True)
        require(len({p[0] for p in parts}) == 1, "separate source occurrences")
        key = (k, tuple(sorted(tuple(p) for p in parts)))
        require(key not in seen, "duplicate typed occurrence")
        seen.add(key)
        if k in CLAIMS:
            keys.update(["voice", "actor", "mode", "cores"])
            require(
                x["voice"] in {"current", "quoted", "unknown"}
                and x["actor"] in {"writer", "recipient", "third", "joint", "unknown"}
                and x["mode"] in {"affirm", "deny", "possible", "request", "question"},
                "unsupported attribution",
            )
            cores = ranges(raw, x["cores"])
            require(
                all(any(inside(c, p) for p in parts) for c in cores)
                and all(any(inside(c, p) for c in cores) for p in parts),
                "core coverage",
            )
        elif k == "uncertain":
            keys.add("reason")
            require(
                x["reason"]
                in {"scope", "attribution", "role", "taxonomy", "reference"},
                "review reason",
            )
        elif k != "never":
            require(len(parts) == 1, "split entity")
        require(set(x) == keys, "item keys")
    for v in ranges(raw, row["public"], True):
        require(
            not any(intersect(v, p) for x in row["items"] for p in x["parts"]),
            "public collision",
        )


def compatible(a, b):
    # Mutual core containment on original fields, one occurrence per side.
    def covers(x, y):
        return all(any(inside(c, p) for p in y["parts"]) for c in x["cores"])

    return all(a[k] == b[k] for k in ATTR) and covers(a, b) and covers(b, a)


def paired(left, right):
    # Maximum-cardinality bipartite assignment, not a count of intersections.
    a, b = ([x for x in r["items"] if x["category"] in CLAIMS] for r in (left, right))
    matched = {}

    def assign(i, seen):
        for j, item in enumerate(b):
            if j in seen or not compatible(a[i], item):
                continue
            seen.add(j)
            if j not in matched or assign(matched[j], seen):
                matched[j] = i
                return True
        return False

    for i in range(len(a)):
        assign(i, set())
    return len(a), len(b), len(matched)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def load(path):
    raw = path.read_bytes()
    rows = [
        json.loads(line, object_pairs_hook=unique)
        for line in raw.decode("utf-8").split("\n")
        if line.strip()
    ]
    ids = [r["id"] for r in rows]
    require(ids and len(ids) == len(set(ids)), "empty or duplicate ids")
    return hashlib.sha256(raw).hexdigest(), rows


def main(raw_path, *paths):
    require(
        1 <= len(paths) <= 2, "supply one file for validation or two for paired scoring"
    )
    taxonomy = Taxonomy.load()
    digest, raw = load(raw_path)
    result = {
        "version": VERSION,
        "policy": taxonomy.version,
        "raw": digest,
        "records": len(raw),
        "labels": [],
    }
    groups = []
    for path in paths:
        sha, labels = load(path)
        for i, (r, v) in enumerate(zip(raw, labels, strict=True), 1):
            try:
                validate(r, v, taxonomy)
            except (KeyError, TypeError, ValueError) as e:
                raise ValueError(f"invalid row {i}") from e
        groups.append(labels)
        result["labels"].append(sha)
    if len(groups) == 2:
        result["claim_counts_left_right_matched"] = [
            sum(t)
            for t in zip(*(paired(*p) for p in zip(*groups, strict=True)), strict=True)
        ]
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
