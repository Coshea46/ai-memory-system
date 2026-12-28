"""Freeze ranked SD-02 selector exactly once per parsed source tuple."""

import json
import sys
from pathlib import Path
from time import monotonic

from candidates import joint
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import isolated_parse
from rank import digest

from corpus import batch

if __name__ == "__main__":
    root = Path(sys.argv[1])
    check_assets(root, verify=True)
    q = Qwen(root)
    for split in sys.argv[2:]:
        for c in batch(split):
            src = isolated_parse(c["mime"].encode()).sources
            start = monotonic()
            answer = joint(q, src)
            print(
                json.dumps(
                    {
                        "id": c["id"],
                        "digest": digest(src),
                        "result": answer,
                        "elapsed": monotonic() - start,
                    }
                ),
                flush=True,
            )
