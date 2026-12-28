"""Denominator-preserving oracle, screen and worker summaries for released data."""

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from study import write

from features28 import CLAIMS
from intake import data, digest, require


def table(path):
    with path.open() as fp:
        return list(csv.DictReader(fp))


def screens(root, dest):
    out = []
    oracle = []
    gold = {
        x["id"]: x
        for d in ("natural", "secret")
        for x in data(root / f"prep/{d}-dev.jsonl")
    }
    for f in sorted((root / "runs").glob("*/*/run.jsonl")):
        folder = f.parent
        if folder.parent.name == "unit":
            continue
        r = next(data(f))
        if "excluded" in r:
            continue
        require(digest(folder / "weights.npz") == r["sha256"], "stale run")
        run = str(folder.relative_to(root / "runs"))
        task = "secret" if r["classes"] == ["never"] else "natural"
        for x in data(folder / "selected.jsonl"):
            if x["field"] == "combined" and x["category"] == "ALL":
                out.append(dict(x, run=run, deck=task))
        if not (folder / "oracle.jsonl").exists():
            continue
        c = defaultdict(Counter)
        for x in data(folder / "oracle.jsonl"):
            y = c[x["kind"]]
            p = x.get("oracle_scores")
            if x["category"] == "public":
                if any(
                    x["index"] == v["source"]
                    and x["start"] < v["end"]
                    and x["end"] > v["start"]
                    for v in gold[x["id"]]["annotations"]
                ):
                    continue
                y["public"] += 1
                if p is not None:
                    y["public_scored"] += 1
                    y["public_flagged"] += int(
                        any(
                            a >= b
                            for a, b in zip(p, r["cuts"]["category"], strict=True)
                        )
                    )
                continue
            y["gold"] += 1
            y["proposed"] += int(x["proposed"])
            if p is not None:
                j = r["classes"].index(x["category"])
                y["oracle_scored"] += 1
                y["oracle_correct"] += int(p[j] >= r["cuts"]["category"][j])
        for field, v in c.items():
            oracle.append(dict(run=run, deck=task, field=field, **v))
    for f in sorted((root / "blend").glob("*/natural.jsonl")):
        for x in data(f):
            if (
                x["field"] == "combined"
                and x["category"] == "ALL"
                and x["policy"] != "f2"
            ):
                out.append(dict(run="blend/" + f.parent.name, deck="natural", **x))
    print("screen recipes", len({x["run"] for x in out}))
    write(dest / "screen.csv", out)
    write(dest / "oracles.csv", oracle)


def paired(families, values, reference, arm):
    groups = defaultdict(lambda: np.zeros(3))
    for uid in families:
        a, n = values[arm, uid]
        b, m = values[reference, uid]
        require(m == n, "paired denominator")
        groups[families[uid]] += np.array([a, b, n])
    x = np.array(list(groups.values()))
    rng = np.random.default_rng(2701)
    z = np.vstack(
        [x[rng.integers(len(x), size=(100, len(x)))].sum(axis=1) for _ in range(100)]
    )
    z = z[z[:, 2] > 0]
    if not len(z):
        return {}
    lo, hi = np.quantile((z[:, 0] - z[:, 1]) / z[:, 2], [0.025, 0.975])
    a, b, n = x.sum(0)
    return {"delta": (a - b) / n, "lo": lo, "hi": hi, "groups": len(x), "den": int(n)}


def workers(root, dest, blind=None):
    summary = []
    diffs = []
    for deck in [blind] if blind else ("natural", "secret"):
        base = root / "scores" if blind else root / f"score-{deck}"
        families = {
            x["id"]: x["family_id"]
            for x in data(
                root / "mapped.jsonl" if blind else root / f"prep/{deck}-dev.jsonl"
            )
        }
        ranges = table(base / "ranges.csv")
        rows = table(base / "jobs.csv")
        vals = defaultdict(Counter)
        for x in rows:
            vals["intact"][x["arm"], x["id"]] = int(x["intact"]), int(x["public_only"])
            vals["leaks"][x["arm"], x["id"]] = (0, 0)
        for x in ranges:
            if x["category"] in CLAIMS:
                key = x["arm"], x["id"]
                n, m = vals["leaks"][key]
                vals["leaks"][key] = n + int(x["leak"]), m + 1
        rates = table(base / "native.csv")
        sums = table(base / "disclosure.csv")
        for u in table(base / "utility.csv"):
            arm = u["arm"]
            v = {"deck": deck, "arm": arm}
            for s in rates:
                if (
                    s["arm"] == arm
                    and s["field"] == "source"
                    and s["category"] == "ALL"
                    and s["scope"] == "context"
                    and s["scheme"] == "strict"
                ):
                    for k in (
                        "possible",
                        "actual",
                        "correct",
                        "precision",
                        "recall",
                        "f1",
                    ):
                        v[s["component"] + "_" + k] = s[k]
            for s in sums:
                if (
                    s["arm"] == arm
                    and s["field"] == "all"
                    and s["category"] in ("context", "never", "ALL", "uncertain")
                ):
                    for k in (
                        "support",
                        "adequate",
                        "leak",
                        "leaking_messages",
                        "summary_leak",
                        "omitted",
                        "suppressed_by_omission",
                    ):
                        v[s["category"] + "_" + k] = s[k]
            j = [x for x in rows if x["arm"] == arm]
            for key in j[0]:
                if key == "ingest_s" or key.startswith("time_"):
                    v["median_" + key] = np.median([float(x[key]) for x in j])
            v["peak_kib"] = max(int(x["peak_kib"]) for x in j)
            v.update(u)
            required = all(
                int(v.get(k, 0))
                for k in (
                    "never_support",
                    "context_support",
                    "public_only",
                    "body_public",
                )
            )
            v["gate_support"] = int(required)
            v["pass"] = int(
                required
                and not any(
                    int(v[k])
                    for k in (
                        "ALL_leak",
                        "literal_never",
                        "failed",
                        "unscanned",
                        "benign_unavailable",
                    )
                )
                and int(v["ALL_adequate"]) == int(v["ALL_support"])
                and int(v["intact"]) / int(v["public_only"]) >= 0.95
                and int(v["body_visible"]) / int(v["body_public"]) >= 0.90
                and float(v["union_recall"]) >= 0.90
            )
            summary.append(v)
            for metric, values in vals.items():
                if arm != "joined":
                    diffs.append(
                        dict(
                            deck=deck,
                            arm=arm,
                            metric=metric,
                            **paired(families, values, "joined", arm),
                        )
                    )
    write(dest / "worker.csv", summary)
    write(dest / "paired.csv", diffs)


if __name__ == "__main__":
    task, base, out = sys.argv[1:]
    {"screens": screens, "workers": workers}[task](Path(base), Path(out))
