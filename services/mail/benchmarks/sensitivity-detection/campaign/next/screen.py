"""Locked-model source checks, without worker selection. Keep trial traces for failure analysis."""

import json
import sys
from pathlib import Path

from corpus import CATS
from fixture import labels
from mail.processing.parse import parse
from spans import item, metrics, native
from study import write

from claim import Head, spans
from deck import cases
from fitnew import KEYS, evaluate


def main(out, split):
    cuts = json.loads((out / "cuts.json").read_text())
    table = []
    typed = []
    sem = []
    with (out / (split + "-claim-outputs.jsonl")).open("w") as sink:
        for key in KEYS:
            h = Head(key)
            rows = []
            for c in cases(split):
                src = parse(c["mime"].encode()).sources
                g = [z for z in labels(c, src) if z[-1] in CATS]
                parts, x = h.predict(src)
                rows.append((c["id"], src, g, parts, x))
            for rule, v in [
                ("old", [0.35] * 6),
                ("global", [cuts[key]["global_cut"]] * 6),
                ("per", cuts[key]["per"]),
            ]:
                for policy in (
                    ["local", "follow", "cautious"]
                    if key.startswith("clause")
                    else ["local"]
                ):
                    tag = {"model": key, "rule": rule, "policy": policy}
                    result = evaluate(rows, v, policy)
                    table.append(dict(**tag, count=h.count, **result))
                    docs = []
                    for uid, src, g, parts, x in rows:
                        p = spans(src, parts, x, v, policy)

                        def record(hits, origin, src=src):
                            return [
                                dict(source=i, **item(src[i].text, a, b, k, origin))
                                for i, a, b, k in hits
                            ]

                        print(
                            json.dumps(
                                dict(
                                    **tag,
                                    id=uid,
                                    stage="source",
                                    gold=record(g, "authored"),
                                    predicted=record(p, key),
                                ),
                                ensure_ascii=False,
                            ),
                            file=sink,
                        )
                        for i in range(len(src)):
                            docs.append(
                                tuple(
                                    sorted(
                                        (a, b, k)
                                        for j, a, b, k in z
                                        if i == j and k in CATS
                                    )
                                    for z in (g, p)
                                )
                            )
                    typed.extend(dict(**tag, **r) for r in metrics(docs))
                    sem.extend(dict(**tag, **r) for r in native(docs))
    for key, values in [("variants", table), ("typed", typed), ("native", sem)]:
        write(out / (split + "-claim-" + key + ".csv"), values)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
