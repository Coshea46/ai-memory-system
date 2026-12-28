"""Reconstruct only the two upstream extractive choices missing from SD-04/06 traces."""

import json
import sys
from pathlib import Path

from challenge import challenge
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import parse
from mail.processing.smoke import _offline

from rank import digest

if __name__ == "__main__":
    sys.addaudithook(_offline)
    models = Path(sys.argv[1])
    check_assets(models, verify=True)
    model = Qwen(models)
    for case in reversed(list(challenge())):
        sources = parse(case["mime"].encode()).sources
        print(
            json.dumps(
                {
                    "id": case["id"],
                    "digest": digest(sources),
                    "select": model("select", sources),
                    "summary": model("summary", sources),
                }
            ),
            flush=True,
        )
