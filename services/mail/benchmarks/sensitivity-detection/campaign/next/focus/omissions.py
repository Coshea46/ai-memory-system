"""Attribute every absent SD-19 position by provenance, before redaction."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from candidates import units
from deck import cases
from fixture import labels
from mail.processing.parse import parse
from mail.processing.pipeline import locate
from rank import digest
from study import write


def count(out):
    ranks = {r["digest"]: r for r in map(json.loads, (out / "old.rank").open())}
    by = []
    total = Counter()
    for c in cases("final"):
        src = parse(c["mime"].encode()).sources
        r = ranks[digest(src)]
        assert r["id"] == c["id"]
        g = labels(c, src)
        i = next(i for i, v in enumerate(src) if v.kind == "body_excerpt")
        t = src[i].text

        def positions(arr, i=i, t=t):
            return {
                j
                for x in arr
                if x["source"] == i
                for j in range(*locate(t, x["quote"]))
            }

        candidates = positions(units(src))
        selected = positions(r["result"][0])
        assert selected <= candidates
        needed = {
            j
            for kind, s in c["useful"]
            if kind == src[i].kind
            for j in range(*locate(t, s))
        }
        sensitive = {j for q, a, b, k in g if q == i for j in range(a, b)}
        d = Counter()
        for m in re.finditer(r"[^\n]+", t):
            for j in range(*m.span()):
                if not t[j].isalnum() or j in sensitive:
                    continue
                d["public"] += 1
                if j in selected:
                    d["kept"] += 1
                    continue
                d["lost"] += 1
                tag = (
                    "rank"
                    if j in candidates
                    else "greeting"
                    if m[0] == "Hi,"
                    else "closing"
                    if m[0] == "Thanks."
                    else "ineligible"
                )
                d[tag] += 1
                d[tag + ("_useful" if j in needed else "_other")] += 1
        total.update(d)
        by.append(dict(id=c["id"], **d))
    assert total["public"] == 8882 and total["lost"] == 1478
    print(total)
    write(out / "omissions.csv", by)


if __name__ == "__main__":
    count(Path(sys.argv[1]))
