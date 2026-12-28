"""Audit the synthetic evidence and produce paired live/replay measurements."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from score import T
from study import write

from assess import lines
from corpus import batch


def check(text, span):
    a, b = span["start"], span["end"]
    c = span["category"]
    assert 0 <= a < b <= len(text) and text[a:b] == span["text"]
    assert span["tier"] == ("never" if c == "never" else T.levels[c])


def static(row):
    return [
        sorted(
            (x["start"], x["end"], x["category"], x["detector"])
            for x in group
            if x["detector"] != "qwen"
        )
        for group in row["scans"][0]["spans"]
    ]


def verify(folder):
    for k, digest in {
        "fixture": "e2aa654451ae9302800766a66b35648e4af2aaa844cec34e9f55f14b87dce68c",
        "locks": "54117a8715966c20d76863b5e62a092384b35fb493cfd1285d2b0c8f627fc874",
        "transfer": "1a1da4b48a3babd5bf2e29def56128de838df748035c925617bd441f841972d0",
        "boundary": "ec389435cdaa887d32d682e0b59805e33a471af807cf7f35507bcf620ed5e6f3",
    }.items():
        assert (
            hashlib.sha256((folder / (k + ".jsonl")).read_bytes()).hexdigest() == digest
        )
    n = Counter()
    for split, expected in [("fresh", 96), ("legacy", 38), ("pool", 300), ("dev", 32)]:
        raw = {r["id"]: r for r in lines(folder / (split + ".gold.jsonl"))}
        assert len(raw) == expected
        for row in raw.values():
            for x in row["gold"]:
                check(row["sources"][x["source"]]["text"], x)
                n["source_gold"] += 1
        seen = set()
        for row in lines(folder / (split + ".pred.jsonl")):
            key = row["id"], row["run"]
            assert key not in seen
            seen.add(key)
            for x in row["predicted"]:
                check(raw[row["id"]]["sources"][x["source"]]["text"], x)
                n["source_predictions"] += 1
        assert len(seen) == len({k for i, k in seen}) * expected
    for split in ("legacy", "fresh", "locks", "transfer", "boundary"):
        ref = lines(folder / f"fixed.{split}.replay.worker")
        next(ref)
        control = {r["id"]: static(r) for r in ref}
        assert set(control) == {c["id"] for c in batch(split)}
        for path in sorted(folder.glob(f"*.{split}.replay.worker")):
            stream = lines(path)
            next(stream)
            for row in stream:
                n["replays"] += 1
                if row["scans"]:
                    assert control[row["id"]] == static(row)
                    n["fixed_same"] += 1
    for path in sorted(folder.glob("*.annotations.jsonl")):
        for r in lines(path):
            n["worker_records"] += 1
            for x in r["predicted"] + r["gold"]:
                check(r["text"], x)
                n["worker_offsets"] += 1
    live = []
    for path in sorted(folder.glob("*.live.worker")):
        stream = lines(path)
        cfg = next(stream)
        arm = cfg["config"]["arm"]
        data = list(stream)
        replay = lines(folder / (arm + ".fresh.replay.worker"))
        next(replay)
        paired = {r["id"]: r for r in replay}
        assert len(data) == 8 and len({x["id"] for x in data}) == 8
        identical = sum(
            all(
                row.get(k) == paired[row["id"]].get(k)
                for k in ("views", "opened", "status", "revision", "scans")
            )
            for row in data
        )
        live.append(
            dict(
                model=arm,
                n=len(data),
                identical=identical,
                load_s=cfg["load_s"],
                cold_s=cfg["load_s"] + data[0]["ingest_s"],
                first_ingest=data[0]["ingest_s"],
                warm_median=median(r["ingest_s"] for r in data[1:]),
                warm_per_hour=3600
                * (len(data) - 1)
                / sum(r["ingest_s"] for r in data[1:]),
                peak_kib=max(r["peak_kib"] for r in data),
                search_open=median(r["search_open_4tiers_s"] for r in data[1:]),
                **{
                    k: median(r["stages"].get(k, 0) for r in data[1:])
                    for k in (
                        "parse",
                        "selection",
                        "presidio",
                        "source_sensitivity",
                        "summary",
                        "summary_sensitivity",
                        "embed_publish",
                    )
                },
            )
        )
        n["live"] += len(data)
        n["identical"] += identical
    assert n["replays"] == 96 * 9 + 38 * 3 + 60 * 8 + 72 * 5 + 84 * 5
    assert n["live"] == 32
    write(folder / "live.csv", live)
    (folder / "verified.json").write_text(json.dumps(n, sort_keys=True, indent=2))
    print(n)


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
