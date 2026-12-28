import json
import sys

from candidates import joint
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import isolated_parse
from rank import digest
from units import ROOT

from deck import cases

if __name__ == "__main__":
    arr = cases(sys.argv[2] if len(sys.argv) > 2 else "repeat")
    if sys.argv[1] == "freeze":
        for c in arr:
            print(json.dumps(c, sort_keys=True))
    else:
        check_assets(ROOT, verify=True)
        q = Qwen(ROOT)
        for c in arr:
            s = isolated_parse(c["mime"].encode()).sources
            print(
                json.dumps({"id": c["id"], "digest": digest(s), "result": joint(q, s)}),
                flush=True,
            )
