import json

from candidates import joint
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import isolated_parse
from rank import digest
from units import ROOT

from deck import cases

if __name__ == "__main__":
    check_assets(ROOT, verify=True)
    q = Qwen(ROOT)
    for split in ("calibrate", "final"):
        for c in cases(split):
            src = isolated_parse(c["mime"].encode()).sources
            print(
                json.dumps(
                    {"id": c["id"], "digest": digest(src), "result": joint(q, src)}
                ),
                flush=True,
            )
