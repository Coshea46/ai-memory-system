"""SD-22 typed secondary hypotheses with an explicit evidence constraint."""

import itertools
import json
import re
import sys
from collections import Counter
from pathlib import Path

from corpus import CATS
from fixture import labels
from mail.processing.parse import parse
from score import T
from study import write

from claim import PERSON, ROUTINE, TOPIC, Head
from deck import cases

IDENTIFIERS = {
    "employee_id": r"\b(?:payroll|staff|personnel|employee|worker)\s+(?:id|no\.?|number|ref)\s*(?:(?:is|was)\s+|[:#=]\s*)?([a-z0-9-]*\d[a-z0-9-]+)\b",
    "student_id": r"\b(?:pupil|student|matriculation|learner)\s+(?:id|no\.?|number|ref)\s*(?:(?:is|was)\s+|[:#=]\s*)?([a-z0-9-]*\d[a-z0-9-]+)\b",
    "home_address": r"\b(?:live at|staying at|moved to|my place is|my flat is|address is|home is|i'm at)\s+(\d+[a-z]?\s+(?:[\w-]+\s+){1,4}(?:walk|park|close|crescent|lane|grove|way|gardens|street|terrace|square|mews|avenue|row|court|road|hill|drive|view|place|green|quay|rise))\b",
}
JOINER = re.compile(
    r"\s*,?\s*(?:and|so|but|while|although|yet|however)\s+", re.IGNORECASE
)


def extra(src, parts, x, prior, threshold, anchors):
    found = set(prior)
    if anchors:
        for i, s in enumerate(src):
            for cat, pattern in IDENTIFIERS.items():
                for m in re.finditer(pattern, s.text, re.IGNORECASE):
                    found.add((i, *m.span(1), cat))
    active = []
    for u, scores in zip(parts, x, strict=True):
        i, a, b, t = (u[k] for k in ("source", "start", "end", "text"))
        key = i, a, b
        known = {r[-1] for r in prior if r[:3] == key}
        if PERSON.search(t) and not TOPIC.search(t) and not ROUTINE.search(t):
            if not known and scores.max() >= threshold:
                known.add(CATS[int(scores.argmax())])
            if known:
                # Extra high-tier label can matter even where a lower-tier one passes.
                known.update(k for k, v in zip(CATS, scores, strict=True) if v >= 0.35)
        active.append((i, a, b, known))
        found.update((*key, c) for c in known)
    for (i, a, b, f), (j, h, k, g) in itertools.pairwise(active):
        if i == j and f and g and JOINER.fullmatch(src[i].text[b:h]):
            # One bridging span at the stronger of the two restrictions.
            label = max(f | g, key=lambda t: (T.levels[t], t))
            found.add((i, a, k, label))
    return sorted(found)


def calibrate(out):
    from approach import balance

    key = "join/cues/rich"
    head = Head(key)
    cuts = json.loads((out / "cuts.json").read_text())[key]["per"]
    rows = []
    for c in cases("calibrate"):
        src = parse(c["mime"].encode()).sources
        g = [v for v in labels(c, src) if v[-1] in CATS]
        u, x = head.predict(src)
        prior, uncertain = balance(src, u, x, cuts, True)
        rows.append((src, g, u, x, prior, uncertain))
    table = []
    for cut in (0.025, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.45, 0.5):
        d = Counter()
        for src, g, u, x, p, z in rows:
            v = extra(src, u, x, p, cut, False)
            d.update(
                gold=len(g),
                tp=len(set(v) & set(g)),
                pred=len(v),
                negative=int(not g and bool(v)),
            )
        table.append(dict(cut=cut, f2=5 * d["tp"] / (4 * d["gold"] + d["pred"]), **d))
    winner = max(table, key=lambda t: (t["f2"], -t["negative"], t["cut"]))
    write(out / "closure-grid.csv", table)
    (out / "closure.json").write_text(json.dumps(winner["cut"]))
    print(winner)


if __name__ == "__main__":
    calibrate(Path(sys.argv[1]))
