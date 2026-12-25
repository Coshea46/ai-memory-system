"""SD-07. Trace-only counterfactuals. No model, mailbox or backing store."""

import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

from challenge import challenge
from demos import examples
from mail.processing import ProcessingError, Processor, Span
from mail.processing.parse import parse
from mail.processing.pipeline import locate

from fixture import labels
from rank import digest
from score import ALL, SUMMARY, T, quantify
from spans import native, spans, validate
from study import write

CASES = {c["id"]: c for c in challenge()}
ALL.update(CASES)
MODES = (
    "observed",
    "no_summary_tags",
    "no_grounded_source",
    "no_false_never",
    "tight_never",
    "tight_all",
    "drop_uncertain",
    "drop_unresolved",
    "drop_both",
    "no_qwen_source",
)


def lines(path):
    with path.open() as f:
        yield from map(json.loads, f)


def decisions(row, doc, mode):
    answer = row["answers"][0]
    assert answer["stage"] == "source" and answer["input"] == {
        f"{s.kind}_{j}": s.text for j, s in enumerate(doc.sources)
    }
    for tag, state in zip(
        json.loads(answer["final"]), answer["grounding"], strict=True
    ):
        i = list(answer["input"]).index(tag["source"])
        category = tag["category"]
        text = doc.sources[i].text
        bounds = locate(text, tag["quote"])
        assert state == (
            "unresolved"
            if not bounds
            else "uncertain"
            if category == "uncertain"
            else "accepted"
        )
        if mode == "no_qwen_source":
            continue
        if state != "accepted" and mode in ("drop_" + state, "drop_both"):
            continue
        if state == "accepted":
            if mode == "no_grounded_source":
                continue
            a, b = bounds
            matching = [
                (lo, hi)
                for j, lo, hi, c in row["gold"]
                if j == i and c == category and a <= lo < hi <= b
            ]
            if category == "never" and mode == "no_false_never" and not matching:
                continue
            if mode == "tight_all" or (category == "never" and mode == "tight_never"):
                for lo, hi in matching:
                    literal = text[lo:hi]
                    assert locate(text, literal) == (lo, hi)
                    yield {"source": i, "quote": literal, "category": category}
                continue
        yield dict(tag, source=i)


def replay(row, doc, choice, mode):
    """Recompute source publication. Never impute a missing summary answer."""
    assert digest(doc.sources) == choice["digest"]
    registry = {}
    for scan in row["scans"]:
        for source, hits in zip(scan["sources"], scan["spans"], strict=True):
            text = source["text"]
            fixed = [Span(**e) for e in hits if e["detector"] == "presidio"]
            assert registry.setdefault(text, fixed) == fixed

    def ask(task, sources):
        if task == "select":
            return choice[task]
        if task == "summary":
            return choice[task] if mode in ("observed", "no_summary_tags") else []
        if sources[0].kind != "summary_statement":
            return list(decisions(row, doc, mode))
        answer = row["answers"][1]
        assert answer["input"] == {
            f"{s.kind}_{i}": s.text for i, s in enumerate(sources)
        }
        if mode == "no_summary_tags":
            return []
        return [
            dict(x, source=list(answer["input"]).index(x["source"]))
            for x in json.loads(answer["final"])
        ]

    class Recorder(Processor):
        def _scan(self, sources):
            flags, blocked = super()._scan(sources)
            scans.append(
                {
                    "sources": [asdict(s) for s in sources],
                    "spans": [[asdict(v) for v in group] for group in flags],
                    "blocked": sorted(blocked),
                }
            )
            return flags, blocked

    scans = []
    proc = Recorder(ask, registry.__getitem__)
    try:
        result = proc.ingest(doc)
    except ProcessingError as exc:
        if str(exc) != "no_reliable_passages":
            raise
        result = None
    if mode == "observed":
        assert scans == row["scans"]
        assert (json.loads(json.dumps(asdict(result))) if result else None) == row.get(
            "revision"
        )
        quantify(row)  # Also verifies original search/open parity for published jobs.
    return (result.segments if result else ()), scans[0]


def stats(row, segs, scan, mode, ledger, arm):
    src = scan["sources"]
    idx = {s["locator"]: i for i, s in enumerate(src)}
    assert len(idx) == len(src)
    retained = set()
    visible = [set() for _ in range(4)]
    rendered = []
    for i, s in enumerate(segs):
        for tier in range(4):
            display = T.render(segs, s, tier)
            if display:
                rendered.append([i, tier, display])
            if s.kind == SUMMARY:
                continue
            for j in range(len(s.text)):
                key = (idx[s.source_locator], s.source_start + j)
                retained.add(key)
                if display and T.restriction(s, j, j + 1) <= tier:
                    visible[tier].add(key)
    if mode == "observed":
        assert sorted(rendered) == sorted(row["views"])
    c = Counter(
        jobs=int(bool(segs)), blocked_sources=len(scan["blocked"]), unselected=0
    )
    if mode in ("observed", "no_summary_tags"):
        for tier in range(4):
            c[f"summaries{tier}"] = sum(
                segs[i].kind == SUMMARY and tier == t for i, t, _ in rendered
            )
    for i, s in enumerate(src):
        for j, ch in enumerate(s["text"]):
            if not ch.isalnum() or any(
                k == i and a <= j < b for k, a, b, _ in row["gold"]
            ):
                continue
            flags = [x for x in scan["spans"][i] if x["start"] <= j < x["end"]]
            origins = sorted({x["detector"] for x in flags})
            cats = sorted({x["category"] for x in flags if x["detector"] == "qwen"})
            key = (i, j)
            outcome = (
                "visible"
                if key in visible[0]
                else "hidden"
                if key in retained
                else "blocked"
                if i in scan["blocked"]
                else "unselected"
            )
            c[outcome] += 1
            c["public"] += 1
            if outcome == "hidden":
                if origins == ["qwen"]:
                    c["qwen_only"] += 1
                elif "qwen" in origins:
                    c["shared"] += 1
                else:
                    c["fixed_only"] += 1
            for tier, view in enumerate(visible):
                c[f"tier{tier}"] += int(key in view)
            if mode == "observed":
                ledger.append(
                    {
                        "arm": arm,
                        "sample": row["id"],
                        "source": i,
                        "offset": j,
                        "outcome": outcome,
                        "qwen": "+".join(cats),
                        "detectors": "+".join(origins),
                    }
                )
    for i, a, b, cat in row["gold"]:
        c["exposed"] += int(
            any(
                (i, j) in visible[T.levels[cat] - 1]
                for j in range(a, b)
                if src[i]["text"][j].isalnum()
            )
        )
        if cat == "never":
            c["secret_readable"] += int(any((i, j) in visible[3] for j in range(a, b)))
    if mode == "observed":
        expected = quantify(row)[0]
        assert (
            c["public"] == expected["public_chars"]
            and c["hidden"] == expected["hidden_public"]
        )
        assert c["visible"] == expected["retained_public"] - expected["hidden_public"]
        assert c["exposed"] == expected["excerpt_leak"]
    assert c["public"] == sum(
        c[k] for k in ("visible", "hidden", "blocked", "unselected")
    )
    assert c["hidden"] == c["shared"] + c["qwen_only"] + c["fixed_only"]
    return c


def score_native(orig, root, out):
    groups = defaultdict(list)
    for study, path in [
        ("initial", orig),
        ("prompt", root / "sd04/annotations.jsonl"),
        ("encoder", root / "sd05/annotations.jsonl"),
        ("decoding", root / "sd06/annotations.jsonl"),
    ]:
        for record in lines(path):
            if not record["scanned"]:
                continue
            if study == "prompt" and record["split"] == "challenge":
                continue
            run = record["arm"] if study == "initial" else record["run"]
            for comp in ("model", "union"):
                key = (study, record["split"], run, record["stage"], comp)
                groups[key].append(
                    (spans(record["gold"]), spans(record["predicted"], comp))
                )
    rows = []
    for (study, split, run, stage, component), pairs in groups.items():
        for s in native(pairs):
            if s["category"] == "ALL":
                rows.append(
                    dict(
                        study=study,
                        split=split,
                        run=run,
                        stage=stage,
                        component=component,
                        documents=len(pairs),
                        **s,
                    )
                )
    write(out / "native.csv", rows)


def full_lines(name, rows):
    c = Counter()
    for payload, hits in rows:
        for item in hits:
            text = payload[item["source"]]
            quote = item["quote"]
            c["tags"] += 1
            c[
                "unresolved"
                if not locate(text, quote)
                else "line"
                if quote in text.splitlines()
                else "substring"
            ] += 1
    return dict(arm=name, **c)


def main(root, original, choices, out):
    validate()
    out.mkdir(exist_ok=True, parents=True)
    cache = {r["id"]: r for r in lines(choices)}
    assert set(cache) == set(CASES)
    summary = []
    ledger = []
    history = []
    widths = [full_lines("demonstrations", examples())]
    for arm in ("control", "examples", "tuned"):
        runs = list(lines(root / "sd06" / (arm + "-challenge.jsonl")))[1:]
        assert [r["id"] for r in runs] == list(CASES)
        widths.append(
            full_lines(
                arm,
                [
                    (a["input"], json.loads(a["final"]))
                    for row in runs
                    for a in row["answers"][:1]
                ],
            )
        )
        for mode in MODES if arm == "examples" else ["observed"]:
            total = Counter()
            for row in runs:
                case = CASES[row["id"]]
                doc = parse(case["mime"].encode())
                assert [list(t) for t in labels(case, doc.sources)] == row["gold"]
                segs, scan = replay(row, doc, cache[row["id"]], mode)
                c = stats(row, segs, scan, mode, ledger, arm)
                if mode == "observed":
                    history.append(dict(arm=arm, sample=row["id"], **c))
                total.update(c)
            assert total["public"] == 343
            summary.append(dict(arm=arm, mode=mode, **total))
    write(out / "widths.csv", widths)
    for x in summary:
        if x["mode"] not in ("observed", "no_summary_tags"):
            x.update({f"summaries{t}": "" for t in range(4)})
    write(out / "ablations.csv", summary)
    write(out / "public.csv", ledger)
    by_pos = defaultdict(dict)
    for v in ledger:
        key = (v["sample"], v["source"], v["offset"])
        by_pos[key][v["arm"]] = v["outcome"]
    assert len(by_pos) == 343 and len(ledger) == 1029
    flows = Counter(
        (k[0], v["control"], v["examples"], v["tuned"]) for k, v in by_pos.items()
    )
    write(
        out / "transitions.csv",
        [
            {
                "sample": sample,
                "main": main,
                "examples": examples,
                "direct": direct,
                "characters": count,
            }
            for (sample, main, examples, direct), count in sorted(flows.items())
        ],
    )
    write(out / "messages.csv", history)
    score_native(original, root, out)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
