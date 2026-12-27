import sys
from collections import Counter
from pathlib import Path

from assess import diagnostics
from fixture import labels
from mail.processing.parse import parse
from models import mini
from study import write

from approach import Trial
from deck import cases

if __name__ == "__main__":
    out = Path(sys.argv[1])
    table = []
    for arm in [
        "balanced",
        "conservative",
        "strong",
        "disc",
        "joined",
        "scoped",
        "precise",
    ]:
        m = Trial(arm, out, mini())
        d = Counter()
        for c in cases("calibrate"):
            src = parse(c["mime"].encode()).sources
            g = labels(c, src)
            m.trace = []
            m(src)
            outputs = m.trace[0]["outputs"]
            h = {
                tuple(t)
                for v in outputs.values()
                for k in ["hits", "abstain"]
                for t in v[k]
            }
            z = diagnostics(g, h, src)
            d.update(z)
            d.update(
                tp=len(set(g) & h),
                extra=len(h - set(g)),
                negative_flagged=int(not g and bool(h)),
                abstain=int(any(v["abstain"] for v in outputs.values())),
            )
        print(arm, d, flush=True)
        table.append(dict(arm=arm, **d))
    write(out / "cal-arm.csv", table)
