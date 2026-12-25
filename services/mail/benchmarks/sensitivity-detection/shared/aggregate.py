"""Export comparable per-arm counts. Replay results cannot generate throughput."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from score import T, quantify


def read_run(filename):
    with Path(filename).open() as f:
        config = json.loads(next(f))
        rows = list(map(json.loads, f))
    return config, rows


def totals(rows):
    counts = Counter()
    categories = {k: Counter() for k in sorted(T.levels)}
    for row in rows:
        c, per = quantify(row)
        counts.update(c)
        for cat, n in per.items():
            categories[cat].update(n)
    return counts, categories


def timing(rows):
    stages = [
        "parse",
        "selection",
        "presidio",
        "source_sensitivity",
        "summary",
        "summary_sensitivity",
        "embed_publish",
    ]
    complete = [r for r in rows if r["status"] == "complete"]
    if not complete:
        return {}
    timed = all("ingest_s" in r for r in rows)
    result = {
        k: round(median(r["stages"].get(k, 0) for r in complete), 4)
        for k in stages
        if timed or k != "selection"
    }
    result["peak_kib"] = max(r["peak_kib"] for r in rows)
    result["search_open_4tiers"] = round(
        median(r["search_open_4tiers_s"] for r in complete), 4
    )
    result["sensitivity_total"] = round(
        median(
            sum(
                r["stages"].get(k, 0)
                for k in ("source_sensitivity", "summary_sensitivity")
            )
            for r in complete
        ),
        4,
    )
    if timed:
        result["median_s"] = round(median(r["ingest_s"] for r in complete), 3)
        result["ingest_hours_rate"] = round(
            3600 * len(complete) / sum(r["ingest_s"] for r in rows), 2
        )
    return result


def export(base, dest):
    runs = {
        "main": ["baseline"],
        "ids": ["optimised", "optimised2"],
        "small": ["small-paired"],
        "base": ["base-paired"],
    }
    dest.mkdir(exist_ok=True, parents=True)
    blocks = []
    by_case = []
    by_cat = []
    overview = []
    measures = []
    for split in ("test", "confirm"):
        reference = None
        for arm, names in runs.items():
            rows = []
            for name in names if split == "test" else [arm + "-confirm"]:
                cfg, data = read_run(base / (name + ".jsonl"))
                assert cfg["config"]["arm"] == arm and cfg["config"]["split"] == split
                rows.extend(data)
                measures.append(
                    dict(
                        run=name,
                        threads=cfg["threads"],
                        jobs=len(data),
                        post_first_s=round(
                            median(
                                [
                                    r["ingest_s"]
                                    for r in data[1:]
                                    if "ingest_s" in r and r["status"] == "complete"
                                ]
                            ),
                            3,
                        )
                        if any(
                            "ingest_s" in r and r["status"] == "complete"
                            for r in data[1:]
                        )
                        else "",
                        loaded=round(cfg["load_s"], 3),
                        first=round(data[0]["ingest_s"], 3)
                        if "ingest_s" in data[0]
                        else "",
                        **timing(data),
                    )
                )
            assert (
                len({r["id"] for r in rows})
                == len(rows)
                == (22 if split == "test" else 3)
            )
            ids = [r["id"] for r in rows]
            if reference is None:
                reference = ids
            assert reference == ids
            if split == "test":
                for start, end in [(0, 8), (8, 22)]:
                    block = rows[start:end]
                    threads = 4 if arm == "ids" and start == 0 else 2
                    block_name = names[1] if arm == "ids" and start else names[0]
                    assert str(
                        read_run(base / (block_name + ".jsonl"))[0]["threads"]
                    ) == str(threads)
                    blocks.append(
                        dict(
                            arm=arm,
                            threads=threads,
                            first_index=start,
                            **totals(block)[0],
                            **timing(block),
                        )
                    )
            stats, cats = totals(rows)
            overview.append(dict(split=split, arm=arm, **stats))
            by_cat.extend(
                dict(split=split, arm=arm, category=k, **v) for k, v in cats.items()
            )
            for row in rows:
                by_case.append(
                    dict(
                        arm=arm,
                        id=row["id"],
                        seconds=round(row["ingest_s"], 3) if "ingest_s" in row else "",
                        **quantify(row)[0],
                    )
                )
    for name, table in [
        ("blocks", blocks),
        ("cases", by_case),
        ("categories", by_cat),
        ("quality", overview),
        ("timings", measures),
    ]:
        keys = list(dict.fromkeys(k for row in table for k in row))
        with (dest / (name + ".csv")).open("w") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=keys,
                restval="" if name in ("timings", "blocks") else 0,
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(table)


if __name__ == "__main__":
    export(Path(sys.argv[1]), Path(sys.argv[2]))
