"""Score a complete paired study using the existing Mail and NER evaluators."""

import csv
import json
from collections import defaultdict
from pathlib import Path

from aggregate import read_run, timing, totals
from score import ALL, quantify
from spans import match, metrics, native, records, spans, validate


def write(path, data, default=0):
    fields = list(dict.fromkeys(k for r in data for k in r))
    with Path(path).open("w") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=fields, restval=default, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(data)


def evaluate(base, experiments):
    validate()
    base = Path(base)
    groups = defaultdict(list)
    tables = defaultdict(list)
    seen = set()
    with (base / "annotations.jsonl").open("w") as out:
        for run, batch in experiments.items():
            config, rows = read_run(base / (run + ".jsonl"))
            assert [x["id"] for x in batch] == [x["id"] for x in rows]
            for case in batch:
                if case["id"] in ALL:
                    assert case == ALL[case["id"]]
                ALL[case["id"]] = case
            stats, cats = totals(rows)
            stats["public_visible"] = stats["retained_public"] - stats["hidden_public"]
            stats["unpublished_public"] = (
                stats["public_chars"] - stats["retained_public"]
            )
            stats["failed"] = len(rows) - stats["complete"]
            # Missing jobs or withheld sources do not supply public text.
            tables["quality"].append(dict(run=run, **stats))
            tables["categories"].extend(
                dict(run=run, category=k, **v) for k, v in cats.items()
            )
            if all("ingest_s" not in row for row in rows):
                tables["timings"].append(
                    dict(run=run, load_s=config["load_s"], **timing(rows))
                )
            elif all("ingest_s" in row for row in rows):
                tables["timings"].append(
                    dict(
                        run=run,
                        load_s=config["load_s"],
                        first_s=rows[0]["ingest_s"],
                        **timing(rows),
                    )
                )
            for row in rows:
                tables["cases"].append(
                    dict(run=run, sample_id=row["id"], **quantify(row)[0])
                )
                for doc in records(run, config, row):
                    key = (run, row["id"], doc["stage"], doc["index"])
                    assert key not in seen
                    seen.add(key)
                    doc["settings"] = config["config"]
                    doc["alignment"] = {}
                    if doc["scanned"]:
                        for component in ("union", "model"):
                            pair = (
                                spans(doc["gold"]),
                                spans(doc["predicted"], component),
                            )
                            groups[run, doc["stage"], component].append(pair)
                            doc["alignment"][component] = [
                                {"outcome": k, "gold": g, "predicted": p}
                                for k, g, p in match(*pair)
                            ]
                    print(json.dumps(doc, ensure_ascii=False), file=out)
    for (run, stage, component), pairs in groups.items():
        for table, func in [("span-scores", metrics), ("nervaluate", native)]:
            tables[table].extend(
                dict(
                    run=run,
                    stage=stage,
                    component=component,
                    documents=len(pairs),
                    **entry,
                )
                for entry in func(pairs)
            )
    for name, table in tables.items():
        write(base / (name + ".csv"), table, "" if name == "timings" else 0)
