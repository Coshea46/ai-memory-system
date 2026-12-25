"""SD-05. Fit only on development sources. Independently re-run Mail at frozen settings."""

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from mail.embedding import MiniLM
from mail.processing.local import CATEGORIES
from mail.processing.parse import parse
from mail.processing.records import ProcessingError
from mail.processing.smoke import _offline
from samples import development, held

from candidates import Boundary, load, units
from fixture import labels
from rank import digest
from run import Probe, one
from study import evaluate, write

HERE = Path(__file__).resolve().parent
FILES = {
    "original": HERE.parent / "shared" / "labels.json",
    "expanded": HERE / "expanded.json",
}
LEVELS = (0.10, 0.20, 0.30, 0.40, 0.50, 0.60)
SIZES = ("base", "small")
TAX = set(CATEGORIES)


def schema(name):
    return json.loads(FILES[name].read_text())


def uniform(level):
    return dict.fromkeys(CATEGORIES, level)


def profiles():
    for mode in FILES:
        yield mode + "-30", mode, uniform(0.30)
        yield mode + "-fit", mode, None
    yield "expanded-10", "expanded", uniform(0.10)


def predict(model, text, descriptions, thresholds):
    setup = {
        k: {"description": d, "threshold": thresholds[k]}
        for k, d in descriptions.items()
    }
    rec = model.processor.transform_record(
        text, model.create_schema().entities(setup), max_len=None
    )
    size = len(rec.input_ids)
    if size > 512:
        raise ProcessingError("model_input_limit")
    raw = model.extract_entities(
        text,
        setup,
        threshold=0.30,
        include_spans=True,
        include_confidence=True,
        max_len=None,
        overlap_policy="allow",
    )["entities"]
    if set(raw) != TAX:
        raise ProcessingError("invalid_model_output")
    found = []
    for cat, items in raw.items():
        for item in items:
            a, b, q, p = (item[k] for k in ("start", "end", "text", "confidence"))
            if (
                type(a) != int
                or type(b) != int
                or not 0 <= a < b <= len(text)
                or text[a:b] != q
                or not math.isfinite(p)
                or not thresholds[cat] - 1e-7 <= p <= 1
            ):
                raise ProcessingError("invalid_model_output")
            found.append(
                {"category": cat, "start": a, "end": b, "quote": q, "confidence": p}
            )
    return {"tokens": size, "raw": found}


def score(rows, cat, level):
    gold = pred = tp = 0
    for row in rows:
        truth = {(a, b) for a, b, k in row["gold"] if k == cat}
        found = {
            (e["start"], e["end"])
            for e in row["raw"]
            if e["category"] == cat and e["confidence"] >= level
        }
        gold += len(truth)
        pred += len(found)
        tp += len(truth & found)
    return {
        "category": cat,
        "threshold": level,
        "gold": gold,
        "predicted": pred,
        "exact": tp,
        "f2": 5 * tp / (4 * gold + pred) if gold else 0,
    }


def fit(rows):
    """Strict F2. Keep 0.30 on tied scores, avoid indiscriminately lowering thresholds."""
    table = []
    chosen = {}
    for cat in CATEGORIES:
        options = [score(rows, cat, t) for t in LEVELS]
        assert options[0]["gold"]
        best = max(
            options,
            key=lambda x: (
                x["f2"],
                -round(abs(x["threshold"] - 0.30), 3),
                x["threshold"],
            ),
        )
        chosen[cat] = best["threshold"]
        for opt in options:
            table.append(dict(**opt, chosen=opt is best))
    return chosen, table


def options(models, arm):
    return SimpleNamespace(
        arm=arm,
        ctx=8192,
        think=128,
        models=models,
        threshold=0.30,
        schema=FILES["original"],
    )


def train_free(args):
    boundary = Boundary(options(args.models, args.arm))
    all_rows = []
    sweep = []
    settings = {}
    for mode in FILES:
        desc = schema(mode)
        assert list(desc) == list(CATEGORIES)
        rows = []
        for case in development():
            sources = parse(case["mime"].encode()).sources
            gold = labels(case, sources)
            for i, s in enumerate(sources):
                result = predict(boundary.model, s.text, desc, uniform(0.10))
                rows.append(
                    dict(
                        id=case["id"],
                        mode=mode,
                        source=i,
                        text=s.text,
                        gold=[(a, b, c) for j, a, b, c in gold if i == j],
                        **result,
                    )
                )
        selected, table = fit(rows)
        all_rows.extend(rows)
        settings[mode] = {"descriptions": desc, "thresholds": selected}
        sweep.extend(dict(mode=mode, **r) for r in table)
    write(args.folder / (args.arm + "-sweep.csv"), sweep)
    (args.folder / (args.arm + "-development.jsonl")).write_text(
        "".join(json.dumps(x) + "\n" for x in all_rows)
    )
    frozen = args.folder / (args.arm + "-frozen.json")
    with frozen.open("x") as out:
        json.dump(settings, out, indent=2)
    print(
        args.arm, "frozen", hashlib.sha256(frozen.read_bytes()).hexdigest(), flush=True
    )


class Native:
    def __init__(self, model):
        self.model = model
        self.events = []

    def __call__(self, sources):
        output = []
        for index, s in enumerate(sources):
            start = monotonic()
            event = predict(self.model, s.text, self.desc, self.thresholds)
            self.events.append(
                dict(
                    stage="summary" if s.kind == "summary_statement" else "source",
                    index=index,
                    text=s.text,
                    elapsed=monotonic() - start,
                    **event,
                )
            )
            output.extend(
                {"source": index, "category": t["category"], "quote": t["quote"]}
                for t in event["raw"]
            )
        return output


def evaluate_frozen(args):
    import candidates

    for arm in SIZES:
        assert (args.folder / (arm + "-frozen.json")).exists()
    frozen = json.loads((args.folder / (args.arm + "-frozen.json")).read_text())
    start = monotonic()
    encoder = MiniLM(args.models)
    proc = load(Probe, options(args.models, args.arm))
    engine = proc.qwen.other = Native(proc.qwen.other.model)
    load_seconds = monotonic() - start
    original = candidates.joint
    ranks_path = args.folder / "ranks.json"
    ranks = json.loads(ranks_path.read_text()) if ranks_path.exists() else {}

    def fixed(q, sources):
        key = digest(sources)
        if key not in ranks:
            if ranks_path.exists():
                raise ValueError("unmatched selection")
            ranks[key] = original(q, sources)
        answers = ranks[key]
        possible = units(sources)
        assert answers[1] == answers[0][:3] and all(x in possible for x in answers[0])
        return answers

    candidates.joint = fixed
    for variant, mode, t in profiles():
        name = args.arm + "-" + variant
        engine.desc = frozen[mode]["descriptions"]
        assert engine.desc == schema(mode)
        engine.thresholds = t or frozen[mode]["thresholds"]
        config = {
            "arm": args.arm,
            "split": "sd05",
            "ctx": 8192,
            "think": 128,
            "threshold": None,
            "thresholds": engine.thresholds,
            "schema": mode,
            "ranks": "ranks.json",
            "variant": name,
        }
        with (args.folder / (name + ".jsonl")).open("x") as out:
            print(
                json.dumps({"config": config, "threads": 2, "load_s": load_seconds}),
                file=out,
            )
            for case in held():
                with tempfile.TemporaryDirectory() as temp:
                    engine.events = []
                    row = one(case, proc, encoder, Path(temp))
                    row["events"] = engine.events
                    row.pop("ingest_s")
                    row["stages"].pop("selection", None)
                    print(json.dumps(row), file=out, flush=True)
            if not ranks_path.exists():
                assert len(ranks) == len(held())
                ranks_path.write_text(json.dumps(ranks, indent=2))
        print(name, "completed", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("models", type=Path)
    ap.add_argument("folder", type=Path)
    ap.add_argument("step", choices=["fit", "test", "report"])
    ap.add_argument("arm", choices=SIZES, nargs="?")
    a = ap.parse_args()
    sys.addaudithook(_offline)
    if a.step == "fit":
        train_free(a)
    elif a.step == "test":
        evaluate_frozen(a)
    else:
        evaluate(
            a.folder, {s + "-" + p: held() for s in SIZES for p, _, _ in profiles()}
        )

        from diagnostics import audit

        audit(a.folder)
