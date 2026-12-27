import json

from candidates import joint
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import isolated_parse
from rank import digest
from units import ROOT

from data import cases

if __name__ == "__main__":
    check_assets(ROOT, verify=True)
    q = Qwen(ROOT)
    for c in cases("blind"):
        s = isolated_parse(c["mime"].encode()).sources
        print(
            json.dumps({"id": c["id"], "digest": digest(s), "result": joint(q, s)}),
            flush=True,
        )
