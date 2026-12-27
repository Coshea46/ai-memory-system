"""SD-27 post-lock field adapter. Write raw-aligned labels without editing any category."""

import json
import sys
from collections import Counter
from pathlib import Path

from score import T

from seal import encoding, sha, verify_outputs

LOCK = "921d3008300bf45f5e3d17010ff80aa839223743f5150fb64b11640be18c80de"
GOLD = "87fd82fe79ad22b98a62fc7d635318657e2c8e6de9cfcf91aec80cc779e29e36"


def lines(path):
    with path.open("rb") as f:
        yield from map(json.loads, f)


def align(base, gold, dest):
    receipt = base / "Mail-SD-27-receipt.json"
    assert (
        sha(receipt)
        == "3f0ef9157c873c785024b3caaa250438eef660d7950e239e19a60fc947ab6676"
    )
    data = json.loads(receipt.read_bytes())
    assert data["prediction_receipt_sha256"] == LOCK
    for p, h in data["files"].items():
        assert sha(base / p) == h, p
    assert verify_outputs(base / "predictions", LOCK)["n"] == 240
    manifest = gold / "Independent-Email-Gold.manifest.json"
    labels = gold / "Independent-Email-Gold.jsonl"
    assert (
        sha(manifest)
        == "78dc55638aaa6f97a7eaf407b5be9dfb4fb3a42a1943cf84d2d08fb538b83b72"
    )
    assert sha(labels) == GOLD
    meta = json.loads(manifest.read_bytes())
    assert meta["sha256"] == GOLD and all(
        sha(base / k) == h for k, h in meta["input_sha256"].items()
    )
    tiers = meta["annotation_guide"]["tiers"]
    assert {
        c: 4 if t == "never" else t for c, t in tiers.items() if c != "uncertain"
    } == T.levels
    annotated = []
    counts = Counter()
    for raw, offset, src, d in zip(
        lines(base / "Independent-Email-Corpus.jsonl"),
        lines(base / "offsets.jsonl"),
        lines(base / "predictions/sources.jsonl"),
        lines(labels),
        strict=True,
    ):
        uid = src["id"]
        assert uid == raw["id"] == offset["id"] == d["id"]
        assert set(offset["fields"]) == {"body", "subject", "from_name", "from_email"}
        for k, v in offset["fields"].items():
            assert raw[k] == src["sources"][v["source"]]["text"][v["start"] : v["end"]]

        def convert(x, offset=offset, raw=raw, src=src):
            k = x["field"]
            loc = offset["fields"][k]
            a, b = x["start"], x["end"]
            assert 0 <= a < b <= len(raw[k]) and raw[k][a:b] == x["quote"]
            i = loc["source"]
            a += loc["start"]
            b += loc["start"]
            assert src["sources"][i]["text"][a:b] == x["quote"]
            assert any(ch.isalnum() for ch in x["quote"])
            y = {
                "source": i,
                "start": a,
                "end": b,
                "text": x["quote"],
                "field": k,
                "raw_start": x["start"],
                "raw_end": x["end"],
            }
            if "category" in x:
                assert tiers[x["category"]] == x["tier"]
                y.update(category=x["category"], tier=x["tier"])
            return y

        ann = [convert(x) for x in d["annotations"]]
        useful = [convert(x) for x in d["public_statements"]]
        pending = [x for x in ann if x["category"] == "uncertain"]
        assert sorted(map(encoding, pending)) == sorted(
            encoding(convert(x)) for x in d["ambiguities"]
        )
        assert len(set(map(encoding, ann))) == len(ann)
        assert d["no_body_sensitivity"] == all(x["field"] != "body" for x in ann)
        counts.update(x["category"] for x in ann)
        annotated.append(
            {
                "id": uid,
                "spans": [x for x in ann if x["category"] != "uncertain"],
                "useful": useful,
                "uncertain": pending,
                "no_body_sensitivity": d["no_body_sensitivity"],
            }
        )
    assert len(annotated) == len({x["id"] for x in annotated}) == 240
    assert counts == Counter(meta["stats"]["by_category"])
    assert sum(len(x["useful"]) for x in annotated) == 259
    assert sum(x["no_body_sensitivity"] for x in annotated) == 90
    assert sum(bool(x["uncertain"]) for x in annotated) == 14
    print(len(annotated), counts.total(), counts["uncertain"], "verified")
    with dest.open("x") as f:
        for x in annotated:
            print(encoding(x), file=f)


if __name__ == "__main__":
    align(*map(Path, sys.argv[1:]))
