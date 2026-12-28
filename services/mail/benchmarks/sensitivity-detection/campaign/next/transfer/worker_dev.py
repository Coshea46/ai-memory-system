"""Run explicit frozen configurations on the development split only."""

import json
import sys
from pathlib import Path

from seal import encoding

from intake import data, digest, require
from live28 import Live, build


def run(prepared, deck, configs, dest):
    require(deck in ("natural", "secret"), "deck")
    f = prepared / f"{deck}-dev.jsonl"
    registry = next(data(prepared / "audit.jsonl"))
    require(
        any(
            row["file"] == f.name and digest(f) == row["sha256"]
            for row in registry["splits"]
        ),
        "input digest",
    )
    rows = list(data(f))
    require(
        rows and all(r["split"] == "dev" and r["deck"] == deck for r in rows),
        "development only",
    )
    specs = json.loads(configs.read_bytes())
    dest.mkdir()
    live = Live()
    for arm, spec in specs.items():
        require(arm and Path(arm).name == arm, "arm name")
        scan = build(spec, live.encoder, configs.parent)
        path = dest / (arm + ".jsonl")
        with path.open("x") as out:
            for row in rows:
                result = live.job(row, arm, scan)
                print(encoding(result), file=out, flush=True)
        print(arm, len(rows), digest(path), flush=True)
    lock = {
        "data": digest(f),
        "configs": digest(configs),
        "outputs": {a: digest(dest / (a + ".jsonl")) for a in specs},
    }
    (dest / "dev-receipt.json").write_text(encoding(lock) + "\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
