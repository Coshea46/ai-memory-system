"""Internal smoke control only, unrelated to any external author."""

import json
import sys
from pathlib import Path

from deck import cases
from fixture import labels
from mail.processing.parse import parse

out = Path(sys.argv[1])
with (out / "input.jsonl").open("w") as raw, (out / "oracle.jsonl").open("w") as gold:
    for c in [cases("calibrate")[0], cases("calibrate")[1], cases("calibrate")[72]]:
        src = parse(c["mime"].encode()).sources
        print(json.dumps({"id": c["id"], "mime": c["mime"]}), file=raw)
        arr = [
            {
                "source": i,
                "start": a,
                "end": b,
                "text": src[i].text[a:b],
                "category": cat,
            }
            for i, a, b, cat in labels(c, src)
        ]
        t = c["useful"][-1][1]
        i = next(i for i, v in enumerate(src) if t in v.text)
        a = src[i].text.index(t)
        print(
            json.dumps(
                {
                    "id": c["id"],
                    "spans": arr,
                    "useful": [{"source": i, "start": a, "end": a + len(t), "text": t}],
                }
            ),
            file=gold,
        )
    text = "Return the spare chair."
    print(json.dumps({"id": "repeated", "subject": text, "body": text}), file=raw)
    print(
        json.dumps(
            {
                "id": "repeated",
                "spans": [],
                "useful": [{"source": 1, "start": 0, "end": len(text), "text": text}],
            }
        ),
        file=gold,
    )
