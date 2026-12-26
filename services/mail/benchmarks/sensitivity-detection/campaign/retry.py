"""Replay only failed direct-answer synthetic inputs. Never log token buffers."""

import json
import sys
from pathlib import Path

from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import parse
from mail.processing.records import ProcessingError

from assess import lines
from corpus import batch
from qprobe import classifier
from units import ROOT

if __name__ == "__main__":
    check_assets(ROOT, verify=True)
    q = Qwen(ROOT)
    cases = {c["id"]: c for c in batch("fresh")}
    for r in lines(Path(sys.argv[1])):
        if "failed" not in r:
            continue
        src = parse(cases[r["id"]]["mime"].encode()).sources
        try:
            classifier(q, src, r["mode"])
        except ProcessingError as e:
            result = str(e)
        else:
            result = "success"
        print(
            json.dumps({"id": r["id"], "mode": r["mode"], "replay": result}), flush=True
        )
