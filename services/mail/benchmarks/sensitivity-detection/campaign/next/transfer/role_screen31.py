"""Compare exact predictions, wider abstention, and explicit slots on the same saved signals."""

import sys
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from intake import data, put, require
from roles31 import resolve
from screen28 import counts


def ablate(path, out):
    rows = defaultdict(Counter)
    unique = set()
    for row in data(path):
        q = SimpleNamespace(**row)
        require((q.id, q.index) not in unique, "repeated source")
        unique.add((q.id, q.index))
        primary = {tuple(x) for x in q.primary}
        low = {tuple(x) for x in q.low}
        a, b = resolve(q.text)
        a, b = set(a), set(b)
        for tag, spans in [
            ("primary", primary),
            ("review", low),
            ("slots", a),
            ("slots+role", a | b),
            ("primary+slots", primary | a),
            ("primary+role", primary | a | b),
            ("review+slots", low | a),
            ("review+role", low | a | b),
        ]:
            c = counts(q, spans, "never")
            rows[q.deck, tag].update(c)
    put(out, (dict(deck=d, arm=k, **v) for (d, k), v in rows.items()))


if __name__ == "__main__":
    ablate(*map(Path, sys.argv[1:]))
