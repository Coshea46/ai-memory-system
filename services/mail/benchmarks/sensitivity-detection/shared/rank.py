"""Freeze selector results for paired quality checks, never for speed tests."""

import hashlib
import json
import sys
from pathlib import Path
from time import monotonic

from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import isolated_parse
from mail.processing.smoke import _offline

from candidates import joint
from fixture import cases


def digest(sources):
    return hashlib.sha256(repr(sources).encode()).hexdigest()


if __name__ == "__main__":
    sys.addaudithook(_offline)
    root = Path(sys.argv[1])
    check_assets(root, verify=True)
    q = Qwen(root)
    for case in list(cases(sys.argv[2]))[: int(sys.argv[3])]:
        sources = isolated_parse(case["mime"].encode()).sources
        started = monotonic()
        pair = joint(q, sources)
        print(
            json.dumps(
                {
                    "id": case["id"],
                    "digest": digest(sources),
                    "result": pair,
                    "elapsed": monotonic() - started,
                }
            ),
            flush=True,
        )
