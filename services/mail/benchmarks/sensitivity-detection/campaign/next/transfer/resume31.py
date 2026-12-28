"""Resume a stopped development job, preserving every flushed result and its hash."""

import json
import sys
from pathlib import Path

from seal import encoding

from intake import data, digest, put, require
from live28 import Live, build


def append(live, samples, specs, root, dest):
    hashes = {}
    for arm, spec in specs.items():
        require(arm and Path(arm).name == arm, "arm")
        p = dest / (arm + ".jsonl")
        done = list(data(p)) if p.exists() else []
        require(
            [r["id"] for r in done] == [r["id"] for r in samples[: len(done)]]
            and all(r["arm"] == arm for r in done),
            "changed prefix",
        )
        if len(done) < len(samples):
            scan = build(spec, live.encoder, root)
            with p.open("a") as out:
                for sample in samples[len(done) :]:
                    print(encoding(live.job(sample, arm, scan)), file=out, flush=True)
        hashes[arm] = digest(p)
        print(arm, len(samples), hashes[arm], flush=True)
    return hashes


def resume(prep, deck, configs, dest):
    require(deck in ("secret", "natural"), "deck")
    registry = next(data(prep / "audit.jsonl"))
    path = prep / f"{deck}-dev.jsonl"
    require(
        any(
            x["file"] == path.name and x["sha256"] == digest(path)
            for x in registry["splits"]
        ),
        "split",
    )
    receipt = dest / "dev-receipt.json"
    require(not receipt.exists(), "already complete")
    put(
        dest / "resumed.jsonl",
        [
            {
                "config": digest(configs),
                "data": digest(path),
                "files": {p.name: digest(p) for p in dest.glob("*.jsonl")},
            }
        ],
    )
    outputs = append(
        Live(), list(data(path)), json.loads(configs.read_bytes()), configs.parent, dest
    )
    receipt.write_text(
        encoding({"data": digest(path), "configs": digest(configs), "outputs": outputs})
        + "\n"
    )


if __name__ == "__main__":
    resume(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
