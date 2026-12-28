"""Training/development input only. No discovery of files or blind-test mode."""

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

from mail.policy import Taxonomy
from mail.processing.parse import parse

LEVELS = Taxonomy.load().levels
DECKS = ("natural", "secret")


def require(ok, issue):
    if not ok:
        raise ValueError(issue)


def data(path):
    with path.open("rb") as f:
        yield from map(json.loads, f)


def put(path, rows):
    with path.open("x") as f:
        for row in rows:
            print(
                json.dumps(row, sort_keys=True, ensure_ascii=False, allow_nan=False),
                file=f,
            )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def index(rows):
    out = {}
    for r in rows:
        uid = str(r["id"])
        require(uid and uid not in out, "empty or duplicate id")
        out[uid] = r
    return out


def transport(raw):
    msg = EmailMessage(policy=SMTP)
    msg["Subject"] = raw["subject"]
    try:
        msg["From"] = Address(
            display_name=raw["from_name"], addr_spec=raw["from_email"]
        )
    except ValueError:
        # A fictional local part ends with a dot. Preserve the literal with the
        # tolerant header parser and still require an exact round trip.
        msg["From"] = raw["from_name"] + " <" + raw["from_email"] + ">"
    msg.set_content(raw["body"], charset="utf-8", cte="base64")
    blob = msg.as_bytes()
    doc = parse(blob)
    require(not doc.partial and not doc.conflict, "partial parse")
    src = [asdict(s) for s in doc.sources]
    slots = {s["kind"]: i for i, s in enumerate(src)}
    require(len(slots) == len(src), "repeated source")
    links = {}
    for k, kind in (
        ("subject", "subject"),
        ("body", "body_excerpt"),
        ("from_name", "sender"),
        ("from_email", "sender"),
    ):
        value = raw[k]
        if k in ("subject", "from_name") and value == "":
            continue
        i = slots[kind]
        text = src[i]["text"]
        require(value and text.count(value) == 1, "ambiguous raw field")
        start = text.index(value)
        links[k] = (i, start)
    return blob.decode("ascii"), src, links


def align(raw, gold, meta):
    uid = str(raw["id"])
    mime, src, links = transport(raw)

    def project(x):
        field = x["field"]
        i, shift = links[field]
        a, b = x["start"], x["end"]
        require(type(a) == type(b) == int and 0 <= a < b <= len(raw[field]), "offset")
        quote = x["quote"]
        require(
            raw[field][a:b] == quote == src[i]["text"][a + shift : b + shift],
            "quote mismatch",
        )
        if "category" in x:
            require(any(ch.isalnum() for ch in quote), "no scorable position")
        if "category" in x:
            tag = x["category"]
            require(tag in LEVELS or tag == "uncertain", "category")
            level = tag if tag in ("never", "uncertain") else LEVELS[tag]
            require(x["tier"] == level, "tier")
        return {
            **x,
            "source": i,
            "start": a + shift,
            "end": b + shift,
            "raw_start": a,
            "raw_end": b,
        }

    labels = [project(x) for x in gold["annotations"]]
    useful = [project(x) for x in gold["public_statements"]]

    def key(v):
        return v["source"], v["start"], v["end"], v["category"]

    require(len(set(map(key, labels))) == len(labels), "duplicate label")
    require(
        len({(x["source"], x["start"], x["end"]) for x in useful}) == len(useful),
        "duplicate useful",
    )
    if "ambiguities" in gold:
        require(
            Counter(key(project(x)) for x in gold["ambiguities"])
            == Counter(key(x) for x in labels if x["category"] == "uncertain"),
            "ambiguity mismatch",
        )
    if "no_body_sensitivity" in gold:
        require(
            gold["no_body_sensitivity"] == all(x["field"] != "body" for x in labels),
            "negative mismatch",
        )
    return {
        "id": uid,
        "author_id": meta["author_id"],
        "family_id": meta["family_id"],
        "deck": meta["deck"],
        "split": meta["split"],
        "mime": mime,
        "sources": src,
        "links": links,
        "annotations": labels,
        "public": useful,
    }


def norm(s):
    return re.sub(r"\d+", "0", " ".join(re.findall(r"\w+", s.casefold())))


def similarities(rows):
    """All pairs sharing a normalized word trigram. Flag exact short text too."""
    seen = defaultdict(list)
    shingles = []
    exact = defaultdict(list)
    for i, r in enumerate(rows):
        body = next(s["text"] for s in r["sources"] if s["kind"] == "body_excerpt")
        tokens = norm(body).split()
        grams = set(zip(tokens, tokens[1:], tokens[2:]))
        prior = Counter(j for g in grams for j in seen[g])
        literal = " ".join(body.casefold().split())
        for j in sorted(set(prior) | set(exact[literal])):
            shared = prior[j]
            union = len(grams) + len(shingles[j]) - shared
            jac = shared / max(union, 1)
            contain = shared / max(min(len(grams), len(shingles[j])), 1)
            equal = j in exact[literal]
            if equal or jac >= 0.65 or (shared >= 10 and contain >= 0.85):
                yield {
                    "a": rows[j]["id"],
                    "b": r["id"],
                    "exact": equal,
                    "jaccard": jac,
                    "containment": contain,
                    "cross_split": rows[j]["split"] != r["split"],
                }
        for g in grams:
            seen[g].append(i)
        exact[literal].append(i)
        shingles.append(grams)


def validate_groups(records):
    groups = {}
    for r in records:
        s = r["split"]
        require(
            s in ("train", "dev") and r["deck"] in DECKS, "training/development only"
        )
        for k in ("author_id", "family_id"):
            require(isinstance(r[k], str) and r[k].strip(), "missing group")
            g = k, r[k].strip().casefold()
            require(groups.setdefault(g, s) == s, "cross-split " + k)


def prepare(manifest, dest):
    """List only train and dev paths, relative to a signed-off local manifest."""
    spec = json.loads(manifest.read_bytes())
    require(
        {x["split"] for x in spec} == {"train", "dev"}, "expected train and dev only"
    )
    rows = []
    for batch in spec:
        tables = []
        for key in ("groups", "raw", "gold"):
            p = manifest.parent / batch[key]
            checksum = digest(p)
            require(checksum == batch[key + "_sha256"], "batch digest mismatch")
            require(
                checksum
                not in {
                    "f43f9aa829de82266a78d39c6ac61d2946edbb7f15f14c546e016a791e7ee2b4",
                    "87fd82fe79ad22b98a62fc7d635318657e2c8e6de9cfcf91aec80cc779e29e36",
                },
                "SD-27 is historical only",
            )
            tables.append(index(data(p)))
            if key == "groups":
                validate_groups(tables[0].values())
                require(
                    all(x["split"] == batch["split"] for x in tables[0].values()),
                    "wrong batch",
                )
        groups, raw, gold = tables
        require(groups.keys() == raw.keys() == gold.keys() and raw, "id coverage")
        rows.extend(align(r, gold[k], groups[k]) for k, r in raw.items())
    validate_groups(rows)
    index(rows)
    flags = list(similarities(rows))
    dest.mkdir()
    put(dest / "duplicates.jsonl", flags)
    require(
        not any(f["cross_split"] and f["exact"] for f in flags),
        "exact duplicate across splits",
    )
    stats = []
    for deck in DECKS:
        for split in ("train", "dev"):
            part = [r for r in rows if r["split"] == split and r["deck"] == deck]
            if not part:
                continue
            out = dest / f"{deck}-{split}.jsonl"
            put(out, part)
            stats.append(
                {
                    "file": out.name,
                    "sha256": digest(out),
                    "n": len(part),
                    "authors": len({x["author_id"] for x in part}),
                    "families": len({x["family_id"] for x in part}),
                    "labels": Counter(
                        v["field"] + "/" + v["category"]
                        for x in part
                        for v in x["annotations"]
                    ),
                }
            )
    put(
        dest / "audit.jsonl",
        [
            {
                "manifest": digest(manifest),
                "splits": stats,
                "near_cross_split": sum(x["cross_split"] for x in flags),
            }
        ],
    )


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
