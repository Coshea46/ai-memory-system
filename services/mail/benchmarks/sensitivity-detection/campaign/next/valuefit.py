import json
import sys
from collections import Counter
from pathlib import Path

from assess import diagnostics
from fixture import labels
from mail.processing.parse import parse
from passgate import Gate
from study import write
from units import exact

from deck import cases
from fitnew import GRID
from secure import Secret, decide, narrow


def trial(folder, split, load=False):
    m = Secret()
    old = Gate()
    rows = []
    for c in cases(split):
        src = parse(c["mime"].encode()).sources
        g = [z for z in labels(c, src) if z[-1] == "never"]
        values = m.score(src)
        historic = old.score(src)
        rows.append((c["id"], src, g, values, historic))
    table = []
    for mode in [
        "access",
        "gate12",
        "rules",
        "gate",
        "both",
        "guard",
        "precise",
        "scoped",
    ]:
        for cut in (
            GRID
            if mode in ("gate", "both", "guard") and not load
            else [json.loads((folder / "valuecut.json").read_text()) if load else 0.2]
        ):
            if mode in ("precise", "scoped") and not load:
                continue
            d = Counter()
            for uid, src, g, values, historic in rows:
                p, a = decide(src, values, mode, cut)
                if mode in ("precise", "scoped"):
                    p, a = narrow(src, values, cut, mode == "scoped")
                proposal = {tuple(r["span"]) for r in values}
                if mode == "access":
                    p = exact(src)
                    proposal = set(exact(src, "broad"))
                if mode == "gate12":
                    proposal = {tuple(v[:4]) for v in historic}
                    p = [tuple(v[:4]) for v in historic if v[4] >= 0.2]
                g = set(g)
                z = diagnostics(g, p + a, src)
                d.update(z)
                d.update(
                    gold=len(g),
                    offered=len(proposal & g),
                    proposals=len(proposal),
                    accepted=len(p),
                    hit=len(set(p) & g),
                    false_messages=int(not g and bool(p + a)),
                    suppressed=len(a),
                )
            d.update(f2=5 * d["hit"] / (4 * d["gold"] + d["accepted"]))
            table.append(
                dict(
                    mode=mode,
                    cut=0.2
                    if mode == "gate12"
                    else ""
                    if mode in ("rules", "access")
                    else cut,
                    **d,
                )
            )
    if not load:
        cut = max(
            (r for r in table if r["mode"] == "gate"),
            key=lambda r: (r["f2"], -r["over"], -abs(0.5 - r["cut"])),
        )["cut"]
        (folder / "valuecut.json").write_text(json.dumps(cut))
    write(folder / (split + "-values.csv"), table)
    with (folder / (split + "-values.jsonl")).open("w") as f:
        for uid, src, g, v, h in rows:
            print(json.dumps({"id": uid, "gold": g, "values": v, "sd12": h}), file=f)


if __name__ == "__main__":
    trial(Path(sys.argv[1]), sys.argv[2], sys.argv[2] != "calibrate")
