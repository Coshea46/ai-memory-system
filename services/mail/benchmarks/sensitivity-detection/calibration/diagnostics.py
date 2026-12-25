"""Compare confidence filtering to native decoding and separate length from boundary losses."""

import json

from aggregate import read_run
from spans import match, spans
from study import write


def audit(folder):
    data = {}
    tokens = []
    diffs = []
    for size in ("base", "small"):
        for variant in (
            "original-30",
            "original-fit",
            "expanded-30",
            "expanded-fit",
            "expanded-10",
        ):
            run = size + "-" + variant
            config, rows = read_run(folder / (run + ".jsonl"))
            mapped = {}
            for row in rows:
                for event in row["events"]:
                    k = (row["id"], event["stage"], event["index"])
                    assert k not in mapped
                    mapped[k] = event
                    tokens.append(
                        {
                            "run": run,
                            "sample_id": row["id"],
                            "stage": event["stage"],
                            "index": event["index"],
                            "tokens": event["tokens"],
                            "hits": len(event["raw"]),
                            "elapsed_s": round(event["elapsed"], 5),
                        }
                    )
            data[run] = (config, mapped)
        for variant in ("expanded-30", "expanded-fit"):
            run = size + "-" + variant
            cfg, events = data[run]
            low = data[size + "-expanded-10"][1]
            for k, e in events.items():
                if k not in low:
                    continue
                assert e["text"] == low[k]["text"]

                def hits(items, cfg=cfg):
                    return {
                        (x["start"], x["end"], x["category"])
                        for x in items
                        if x["confidence"] >= cfg["config"]["thresholds"][x["category"]]
                    }

                left, right = hits(low[k]["raw"]), hits(e["raw"])
                diffs.append(
                    {
                        "run": run,
                        "sample_id": k[0],
                        "stage": k[1],
                        "index": k[2],
                        "filtered": len(left),
                        "native": len(right),
                        "disagree": len(left ^ right),
                    }
                )
    write(folder / "lengths.csv", tokens)
    write(folder / "filter-check.csv", diffs)
    # Compare the identical claim with and without the added neutral tail.
    pairs = []
    for line in (folder / "annotations.jsonl").open():
        d = json.loads(line)
        if (
            d["sample_id"] not in ("sd05-0", "sd05-1")
            or d["stage"] != "source"
            or d["kind"] != "body_excerpt"
        ):
            continue
        gold = spans(d["gold"])
        guesses = spans(d["predicted"], "model")
        hit = next((k, p) for k, g, p in match(gold, guesses) if g)
        evt = data[d["run"]][1][d["sample_id"], "source", d["index"]]
        pairs.append(
            {
                "run": d["run"],
                "sample_id": d["sample_id"],
                "tokens": evt["tokens"],
                "outcome": hit[0],
                "start": hit[1][0] if hit[1] else "",
                "end": hit[1][1] if hit[1] else "",
                "category": hit[1][2] if hit[1] else "",
            }
        )
    write(folder / "length-pairs.csv", pairs)
