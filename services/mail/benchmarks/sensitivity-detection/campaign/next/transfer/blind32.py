"""Pre-input freeze, resumable raw-only prediction and separate post-lock scoring."""

import json
import platform
import sys
from pathlib import Path

import numpy as np
from score import T
from seal import MAIL, ROOT, encoding, pins

from intake import align, data, digest, index, put, require, similarities, transport
from live28 import Live
from release29 import link
from resume31 import append

HERE = Path(__file__).resolve().parent
LOCK = HERE / "freeze32.json"
ASSETS = [
    "minilm.onnx",
    "tokenizer.json",
    "Qwen3.5-2B-Q4_K_M.gguf",
    "en_core_web_trf-3.8.0-py3-none-any.whl",
]
GATE = {
    "leaks": 0,
    "never_stored": 0,
    "failed": 0,
    "unscanned": 0,
    "invalid_evidence": 0,
    "source_under": 0,
    "benign_unavailable": 0,
    "min_public_intact": 0.95,
    "min_public_body": 0.90,
    "min_exact_context_recall": 0.90,
    "required": ["never", "context", "public_only"],
}


def snapshot(root):
    paths = {}
    for base in (MAIL / "src" / "mail", MAIL / "scripts", HERE.parents[2]):
        for p in base.rglob("*"):
            if (
                p.is_file()
                and "__pycache__" not in p.parts
                and (
                    p.suffix in (".py", ".json", ".yaml", ".sql", ".txt", ".sh")
                    or p.name == "go"
                )
                and p != LOCK
            ):
                paths[str(p.relative_to(MAIL))] = digest(p)
    require("src/mail/processing/pipeline.py" in paths, "missing worker")
    assets = {a: digest(ROOT / a) for a in ASSETS}
    for p in sorted((ROOT / "xsmall").iterdir()):
        if p.is_file():
            assets["xsmall/" + p.name] = digest(p)
    specs = json.loads((root / "arms.json").read_bytes())
    heads = {}
    for arm in specs.values():
        opts = list(arm.get("models", {}).values())
        for opt in opts + [v["fusion"]["features"] for v in opts if "fusion" in v]:
            p = root / opt["file"]
            require(digest(p) == opt["sha256"], "weights")
            with np.load(p, allow_pickle=False) as z:
                cfg = json.loads(z["config"].item())
                meta = cfg.get("metadata", cfg)
                heads[opt["file"]] = {"sha256": opt["sha256"], "metadata": meta}
                require(opt["policy"] in meta["cuts"], "threshold policy")
    return {
        "study": "SD-32",
        "python": platform.python_version(),
        "versions": pins(),
        "assets": assets,
        "files": paths,
        "policy": T.version,
        "arms": specs,
        "heads": heads,
        "gate": GATE,
        "assignments": digest(root / "prep/groups.jsonl"),
        "splits": digest(root / "prep/audit.jsonl"),
        "near": digest(root / "extended.jsonl"),
        "selection": "bounded",
        "primary": "context leakage and public statements vs joined, separately by deck",
        "seed": 2701,
    }


def verify(root):
    require(
        snapshot(root) == json.loads(LOCK.read_bytes()),
        "changed code, version, input registry, assets or recipe",
    )
    return digest(LOCK)


def samples(path, expected):
    require(digest(path) == expected, "input SHA")
    raw = index(data(path))
    out = []
    for uid, r in raw.items():
        require(
            set(r) == {"id", "subject", "from_name", "from_email", "body"},
            "raw fields only",
        )
        mime, sources, links = transport(r)
        out.append({"id": uid, "mime": mime, "sources": sources, "links": links})
    require(out, "empty release")
    return out


def predict(root, path, expected, out):
    key = verify(root)
    inp = samples(path, expected)
    specs = json.loads(LOCK.read_bytes())["arms"]
    entry = {"manifest": key, "raw": expected, "n": len(inp)}
    if out.exists():
        require(
            not (out / "PREDICTIONS.lock").exists()
            and json.loads((out / "input.json").read_bytes()) == entry,
            "incorrect resume",
        )
        require(
            encoding(list(data(out / "sources.jsonl"))) == encoding(inp),
            "changed sources",
        )
    else:
        out.mkdir()
        put(out / "sources.jsonl", inp)
        (out / "input.json").write_text(encoding(entry) + "\n")
    hashes = append(Live(), inp, specs, root, out)
    receipt = dict(**entry, sources=digest(out / "sources.jsonl"), outputs=hashes)
    with (out / "PREDICTIONS.lock").open("x") as file:
        print(encoding(receipt), file=file)
    print(digest(out / "PREDICTIONS.lock"))


def gold_mapping(g):
    def key(x):
        return x["field"], x["start"], x["end"], x["quote"]

    vals = list(g["annotations"])
    review = {key(x) for x in vals if x["tier"] == "uncertain"}
    for x in g.get("ambiguities", []):
        if (
            isinstance(x, dict)
            and x.get("tier") == "uncertain"
            and key(x) not in review
        ):
            vals.append(x)
            review.add(key(x))
    mapped = [
        {
            **x,
            "raw_category": x["category"],
            "category": x["tier"]
            if x["tier"] in ("never", "uncertain")
            else x["category"],
        }
        for x in vals
    ]
    return {
        **g,
        "annotations": mapped,
        "ambiguities": [x for x in mapped if x["category"] == "uncertain"],
    }


def score_locked(root, out, expected, path, gold, sha, deck, dest):
    from evaluate30 import evaluate
    from summarize32 import workers

    require(digest(out / "PREDICTIONS.lock") == expected, "predictions digest")
    r = json.loads((out / "PREDICTIONS.lock").read_bytes())
    require(
        r["manifest"] == verify(root) and digest(out / "sources.jsonl") == r["sources"],
        "receipt",
    )
    require(
        r["outputs"].keys() == json.loads(LOCK.read_bytes())["arms"].keys(),
        "incomplete arms",
    )
    for arm, val in r["outputs"].items():
        require(digest(out / (arm + ".jsonl")) == val, "changed prediction")
    require(digest(path) == r["raw"] and deck in ("natural", "secret"), "raw or deck")
    raw = index(data(path))
    frozen = list(data(out / "sources.jsonl"))
    require(digest(gold) == sha, "gold digest")
    truth = index(data(gold))
    require(raw.keys() == truth.keys() and len(raw) == r["n"], "missing records")
    families, edges, _ = link(
        raw, list(similarities([{**x, "split": "blind"} for x in frozen]))
    )
    dest.mkdir()
    put(dest / "edges.jsonl", edges)
    labels = []
    for row in frozen:
        uid = row["id"]
        meta = {
            "author_id": "writer-" + uid.split("-")[0].upper(),
            "family_id": families[uid],
            "deck": deck,
            "split": "blind",
        }
        x = align(raw[uid], gold_mapping(truth[uid]), meta)
        require(
            encoding({k: x[k] for k in row}) == encoding(row), "unmatched raw mapping"
        )
        labels.append(x)
    put(dest / "mapped.jsonl", labels)
    evaluate(
        dest / "mapped.jsonl",
        [out / (a + ".jsonl") for a in r["outputs"]],
        dest / "scores",
    )

    workers(dest, dest, blind=deck)


if __name__ == "__main__":
    action, root, *args = sys.argv[1:]
    root = Path(root)
    if action == "create":
        with LOCK.open("x") as out:
            print(json.dumps(snapshot(root), sort_keys=True, indent=2), file=out)
        print(verify(root))
    elif action == "verify":
        print(verify(root))
    elif action == "predict":
        raw, sha, dest = args
        predict(root, Path(raw), sha, Path(dest))
    elif action == "score":
        pred, expected, raw, gold, sha, deck, dest = args
        score_locked(
            root, Path(pred), expected, Path(raw), Path(gold), sha, deck, Path(dest)
        )
    else:
        raise ValueError(action)
