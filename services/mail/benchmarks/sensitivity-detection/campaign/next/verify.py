"""Read-only consistency checks on evidence. Derive matched live controls and value flow."""

import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from assess import lines
from fixture import labels
from mail.processing.parse import parse
from rank import digest
from study import write
from training import bank

from claim import prior
from deck import cases
from jobs import sample

HASHES = {
    "transfer2": "f7205d0f65a37a589139fe70c5d2adbef108c381600fd8e03c919ad076814136",
    "deck": "7ff992897ff7717bc99355cd242022f38750f8ecd0eeb2e2e0f23964da5256fb",
    "repeat": "fb08502601823760f3a3fb818cdf56d88b21194640c3a3c1248f8dc48d632062",
    "probe": "3a2bb6ec9dfca328d771de4596bcebfcf706062b2e8f0f01c290751bbbd35256",
}


def deck_checks(out):
    seen = {t.casefold() for t, k in bank(True)}
    seen.update(t.casefold() for c in prior() for k, t in c["key"])
    for name, expected in HASHES.items():
        rows = [
            c
            for s in (("calibrate", "final") if name == "deck" else (name,))
            for c in cases(s)
        ]
        raw = "".join(json.dumps(c, sort_keys=True) + "\n" for c in rows).encode()
        assert hashlib.sha256(raw).hexdigest() == expected
        for c in rows:
            core = c["key"][0][1].casefold()
            assert core not in seen, c["id"]
            seen.add(core)
        if out:
            assert raw == (out / (name + ".jsonl")).read_bytes()
            ranks = lines(out / ("ranks.jsonl" if name == "deck" else name + ".rank"))
            for c, r in zip(rows, ranks, strict=True):
                assert c["id"] == r["id"]
                docs = parse(c["mime"].encode()).sources
                assert r["digest"] == digest(docs)
                assert len(labels(c, docs)) == len(c["gold"])
    if out:
        for name in ["cuts.json", "objects.json", "closure.json", "valuecut.json"]:
            assert (out / name).read_bytes() == Path(__file__).with_name(
                name
            ).read_bytes()


def fixed(row):
    return [
        (i, s)
        for i, group in enumerate(row["scans"][0]["spans"])
        for s in group
        if s["detector"] != "qwen"
    ]


def live(a, b):
    for k in (
        "scans",
        "gold",
        "conflict",
        "status",
        "views",
        "revision",
        "opened",
        "trace",
    ):
        assert a.get(k) == b.get(k), (a["id"], k)


def counts(r, arm):
    from types import SimpleNamespace

    from approach import ARMS
    from integrity import validate_values

    truth = {tuple(x) for x in r["gold"] if x[3] == "never"}
    scan = r["scans"][0]
    d = Counter(gold=len(truth))
    value = r["trace"][0]["outputs"].get("value", {}) if r["trace"] else {}
    if (
        arm not in ARMS
        or ARMS[arm][2] in ("access", "gate12")
        or not value
        or not all(isinstance(x, dict) for x in value["scores"])
    ):
        return d
    for result, trace in zip(r["scans"], r["trace"], strict=True):
        validate_values(
            [SimpleNamespace(**s) for s in result["sources"]],
            trace["outputs"]["value"]["scores"],
        )
    proposed = {tuple(x["span"]) for x in value["scores"]}
    enriched = {tuple(x) for u in r["trace"][0].get("purpose", []) for x in u["extra"]}
    accepted = {tuple(x) for x in value["hits"]}
    suppressed = {tuple(x) for x in value["abstain"]}
    assert accepted <= proposed | enriched
    d.update(
        base_hit=len(truth & proposed),
        extended_hit=len(truth & (proposed | enriched)),
        accepted=len(accepted),
        hit=len(truth & accepted),
        abstentions=len(suppressed),
        false_action=int(not truth and bool(accepted | suppressed)),
    )
    for i, a, b, c in truth:

        def enough(arr, i=i, a=a, b=b):
            return all(
                any(t == i and l <= j < h for t, l, h, _ in arr)
                for j in range(a, b)
                if scan["sources"][i]["text"][j].isalnum()
            )

        d.update(
            before_fallback=int(enough(accepted)),
            after_fallback=int(enough(accepted | suppressed)),
        )
    return d


def verify(out):
    deck_checks(out)
    flows = []
    controls = []
    checks = []
    for split in ("final", "repeat", "probe", "transfer2", "calibrate"):
        ref = out / f"fixed.{split}.rank.worker"
        baseline = {r["id"]: r for r in list(lines(ref))[1:]}
        ids = (
            {list(baseline)[j] for j in sample(split)}
            if split != "calibrate"
            else set()
        )
        for p in sorted(out.glob(f"*.{split}.*.worker")):
            cfg, *items = lines(p)
            rows = {r["id"]: r for r in items}
            ranked = cfg["config"]["ranks"]
            assert set(rows) == (set(baseline) if ranked else ids)
            matched = 0
            flow = Counter()
            if not ranked and cfg["config"]["arm"] != "qwen":
                ref_run = out / (p.name.replace(".live.", ".rank."))
                replay = {r["id"]: r for r in list(lines(ref_run))[1:]}
            for k, r in rows.items():
                assert fixed(r) == fixed(baseline[k]), (p.name, k)
                if cfg["config"]["arm"] != "qwen":
                    assert len(r["trace"]) == len(r["scans"])
                    for t in r["trace"]:
                        assert "error" not in t
                    if not ranked:
                        live(r, replay[k])
                        matched += 1
                flow.update(counts(r, cfg["config"]["arm"]))
            checks.append(
                {"run": p.stem, "source_fixed": len(rows), "live_match": matched}
            )
            if "accepted" in flow:
                flows.append(dict(run=p.stem, **flow))
            if ids:
                with p.with_suffix(".cases.csv").open() as stream:
                    subset = [row for row in csv.DictReader(stream) if row["id"] in ids]
                assert len(subset) == len(ids)
                controls.append(
                    dict(
                        run=p.stem,
                        **{
                            k: sum(int(r[k] or 0) for r in subset)
                            for k in subset[0]
                            if k not in ("id", "topic", "family")
                        },
                    )
                )
    for name, rows in [
        ("checks", checks),
        ("live-controls", controls),
        ("flow", flows),
    ]:
        write(out / (name + ".csv"), rows)
    print(
        len(checks),
        "runs",
        sum(r["source_fixed"] for r in checks),
        "fixed matches",
        sum(r["live_match"] for r in checks),
        "live matches",
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
