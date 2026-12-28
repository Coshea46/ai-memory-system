"""SD-36 locked pilot. Only the coordinator release is accepted."""

import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from mail.policy import DEFAULT, Taxonomy

from exchange35 import unique, validate

LOCK = "a0ab650df1873cc9b37f777fadc4f3049993579b913c9ba9ecdf627bfd7e2624"
RAW = "bc7064dd78b410e5fe45dc79575b2ec2e2408ee43bca89ce0f99bcce2ec4fa2a"
INVALID = {"m087", "m095", "m050"}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def parse(b):
    return [json.loads(row, object_pairs_hook=unique) for row in b.splitlines()]


def errors(raw, rows):
    policy = Taxonomy.load()
    invalid = {}
    for a, b in zip(raw, rows, strict=True):
        assert a["id"] == b["id"]
        try:
            validate(a, b, policy)
        except ValueError as e:
            invalid[a["id"]] = str(e)
    return invalid


def locked(path):
    if not __debug__ or sha(path.read_bytes()) != LOCK:
        raise ValueError("requires exact SD36 release and enabled assertions")
    assert (
        sha(Path(__file__).with_name("exchange35.py").read_bytes())
        == "22b6244b38bd8b84aacb748005812aaa9f420954c4f0e788181cfdac9ab5af76"
    )
    assert (
        sha(DEFAULT.read_bytes())
        == "42b912870492938c5c93056e681eec276c727a5d9cbedbf7558657fe5ef09cd4"
    )
    with ZipFile(path) as z:
        sums = {
            p: h
            for h, p in (
                line.split("  ") for line in z.read("SHA256SUMS").decode().splitlines()
            )
        }
        assert set(z.namelist()) == set(sums) | {"SHA256SUMS"}
        assert all(sha(z.read(p)) == h for p, h in sums.items())
        assert sums["raw.jsonl"] == RAW
        manifest = json.loads(z.read("manifest.json"))

        def batch(name, i):
            return b"".join(
                z.read(name + ".jsonl").splitlines(keepends=True)[i * 10 : i * 10 + 10]
            )

        for p, h in manifest["sha256"].items():
            assert h == (
                sha(batch("raw", int(p[-8:-6]) - 1))
                if p.startswith("isolated/")
                else sums[p]
            )
        rec = [
            json.loads(z.read(name + "-receipt.json"))
            for name in ("L1", "L2", "P", "P-format")
        ]
        assert [
            r
            for r in (
                rec[0]["aggregate_sha256"],
                rec[1]["aggregate"]["sha256"],
                rec[2]["sha256"],
                rec[3]["sha256"],
            )
        ] == [sums[n + ".jsonl"] for n in ("L1", "L2", "P", "P-format-corrected")]
        assert (
            rec[3]["previous_sha256"] == rec[2]["sha256"]
            and rec[3]["previous_receipt_sha256"] == sums["P-receipt.json"]
        )
        raw, meta, l1, l2, prior, repaired = [
            parse(z.read(k + ".jsonl"))
            for k in ["raw", "sidecar", "L1", "L2", "P", "P-format-corrected"]
        ]
        assert (
            len(raw)
            == len(meta)
            == len({r["id"] for r in raw})
            == len({r["family_id"] for r in meta})
            == 120
        )
        by_id = {x["id"]: x for x in meta}
        assert set(by_id) == {r["id"] for r in raw}
        meta = [by_id[x["id"]] for x in raw]
        first = []
        with ZipFile(io.BytesIO(z.read("P-batches.zip"))) as nested:
            for member in [
                "P.jsonl",
                "P-receipt.json",
                "P-format-corrected.jsonl",
                "P-format-receipt.json",
            ]:
                assert nested.read(member) == z.read(member)
            for i in range(12):
                for n, r in zip(
                    ["L1", "L2", "P", "P-format-corrected"], rec, strict=True
                ):
                    b = r["batches"][i]
                    assert b["batch"] == i + 1 and b["final_sha256"] == sha(batch(n, i))
                    if n in ["L1", "L2"]:
                        assert b["first_sha256"] == b["final_sha256"] and b[
                            "input_sha256"
                        ] == sha(batch("raw", i))
                v = rec[3]["batches"][i]
                orig = nested.read(f"original/P{i + 1}.jsonl")
                first.extend(parse(orig))
                assert (
                    sha(orig)
                    == v["first_sha256"]
                    == rec[2]["batches"][i]["first_sha256"]
                )
                assert sha(batch("P", i)) == v["locked_sha256"]
                assert nested.read(f"final/P{i + 1}.jsonl") == batch(
                    "P-format-corrected", i
                )
    changes = []
    for j, (a, b, c) in enumerate(zip(first, prior, repaired, strict=True)):
        if a != b:
            assert a["id"] in ["m050", "m083"]
            if a["id"] == "m050":
                assert a["items"] == b["items"] and a["public"] != b["public"]
            else:
                assert {
                    **a,
                    "items": [{**x, "links": sorted(x["links"])} for x in a["items"]],
                } == {
                    **b,
                    "items": [{**x, "links": sorted(x["links"])} for x in b["items"]],
                }
        if b != c:
            assert j // 10 + 1 in {3, 5, 10, 12} and a == b
            stripped = [
                {
                    k: v
                    for k, v in x.items()
                    if k not in {"voice", "actor", "mode", "cores"}
                }
                if x["category"] == "uncertain"
                else x
                for x in b["items"]
            ]
            assert {**b, "items": stripped} == c
            changes.append(b["id"])
    primary = [
        a if a["id"] == "m050" else b for a, b in zip(first, repaired, strict=True)
    ]
    invalid = {
        k: errors(raw, items)
        for k, items in [
            ("L1", l1),
            ("L2", l2),
            ("first", first),
            ("P", prior),
            ("corrected", repaired),
            ("primary", primary),
        ]
    }
    assert not invalid["L1"] and not invalid["L2"]
    assert len(invalid["P"]) == 10 and len(changes) == 8
    assert (
        set(invalid["corrected"]) == INVALID - {"m050"}
        and set(invalid["primary"]) == INVALID
    )
    return dict(
        zip(
            ("raw", "meta", "L1", "L2", "primary", "secondary"),
            (raw, meta, l1, l2, primary, repaired),
            strict=True,
        )
    ), {
        "zip_sha256": LOCK,
        "files": sums,
        "invalid": invalid,
        "format_repairs": changes,
    }
