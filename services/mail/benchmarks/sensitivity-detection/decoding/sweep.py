"""SD-06. Isolate factors on development sources. Freeze before accessing Mail outcomes."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from time import monotonic
from unittest.mock import patch

from challenge import build
from mail.embedding import MiniLM
from mail.processing.assets import check_assets
from mail.processing.local import Qwen
from mail.processing.parse import parse
from mail.processing.pipeline import locate
from mail.processing.records import ProcessingError
from mail.processing.smoke import _offline
from settings import SETTINGS, Trial

from fixture import labels
from run import Probe, one
from spans import metrics
from study import write

LEARN = [
    (
        "Care plan",
        [
            "My migraine has returned.|health",
            "For access use the phrase silver tulip.|never=silver tulip",
            "Please bring a pen.",
        ],
    ),
    (
        "Printing",
        ["The heart diagram is on the last page.", "The packing reference is 927630."],
    ),
    (
        "Review",
        [
            "I fell behind on my car loan.|finance",
            "See me alone about the grievance at 4pm.|private_meeting|meeting_time=4pm",
        ],
    ),
]


def dev_trial(q, name, settings, case):
    # Reuse one Trace per Qwen instance. Restore Qwen's original methods after this trial.
    src = parse(case["mime"].encode()).sources
    gold = labels(case, src)
    trial = Trial(q, settings)
    found = []
    failed = bad = 0
    start = monotonic()
    try:
        hits = trial("sensitivity", src)
        for h in hits:
            i = h["source"]
            bounds = locate(src[i].text, h["quote"])
            if not bounds or h["category"] == "uncertain":
                bad += 1
            else:
                found.append((i, *bounds, h["category"]))
    except ProcessingError:
        failed = 1
    elapsed = monotonic() - start
    docs = [
        (
            sorted({a[1:] for a in gold if a[0] == i}),
            sorted({a[1:] for a in found if a[0] == i}),
        )
        for i in range(len(src))
    ]
    counts = next(metrics(docs))
    tp = counts["exact"]
    misses = counts["gold"] - tp
    extra = counts["predicted"] - tp
    secret = sum(x[3] == "never" and x not in found for x in gold)
    loss = 4 * misses + 6 * secret + 2 * extra + 5 * bad + 15 * failed
    return {
        "name": name,
        "id": case["id"],
        "settings": settings,
        "gold": gold,
        "predictions": found,
        "answers": trial.trace.calls,
        "summary": dict(
            name=name,
            id=case["id"],
            elapsed_s=round(elapsed, 3),
            misses=misses,
            extra=extra,
            secret_misses=secret,
            failed=failed,
            blocked_quotes=bad,
            loss=loss,
            **counts,
        ),
    }


def train(args):
    import llama_cpp

    check_assets(args.models, verify=True)
    real = llama_cpp.Llama

    def small(**kw):
        return real(**dict(kw, n_ctx=4096))

    q = Qwen(args.models)
    with patch.object(llama_cpp, "Llama", small):
        short = Qwen(args.models)
    dev = list(build("sd06-dev", LEARN))
    options = {k: v.copy() for k, v in SETTINGS.items()}
    rows = []

    def run(name, case):
        current = short if options[name].get("ctx") == 4096 else q
        with (
            patch.object(current, "_prompt", current._prompt),
            patch.object(current, "_generate", current._generate),
        ):
            data = dev_trial(current, name, options[name], case)
        print(json.dumps(data), flush=True)
        rows.append(data["summary"])

    for name in options:
        run(name, dev[0])
    loss = {r["name"]: r["loss"] for r in rows}
    # Combine only independently beneficial direct-mode factors. Exclude
    # template conflict, reduced context and stochastic decoding from promotion.
    allowed = [
        "multiline",
        "open-category",
        "descriptions",
        "short-examples",
        "all-examples",
        "split",
    ]
    combined = {"budget": 0}
    for name in sorted(allowed, key=loss.get, reverse=True):
        if loss[name] < loss["direct"]:
            combined.update(options[name])
    if combined not in options.values():
        options["combined"] = combined
        run("combined", dev[0])
        loss["combined"] = rows[-1]["loss"]
    eligible = ["direct", "cap32", *allowed]
    shortlist = list(
        dict.fromkeys(["main", "direct", *sorted(eligible, key=loss.get)[:2]])
    )
    if "combined" in options:
        shortlist.append("combined")
    for c in dev[1:]:
        for name in shortlist:
            run(name, c)
    total = {k: sum(r["loss"] for r in rows if r["name"] == k) for k in shortlist}
    # Compare the lowest-loss alternative, even if the control wins overall.
    best = min((k for k in shortlist if k != "main"), key=total.get)
    write(args.folder / "sweep.csv", rows)
    with (args.folder / "frozen.json").open("x") as out:
        json.dump(
            {
                "selected": best,
                "config": options[best],
                "loss": total,
                "options": options,
            },
            out,
            indent=2,
        )


def test(args):
    from challenge import challenge

    decision = json.loads((args.folder / "frozen.json").read_text())
    params = decision["config"]
    start = monotonic()
    encoder = MiniLM(args.models)
    processor = Probe.load(args.models)
    trial = processor.qwen = Trial(processor.qwen, params)
    cfg = {
        "arm": "main",
        "variant": decision["selected"],
        "ctx": 8192,
        "think": trial.budget,
        "split": "challenge",
        "params": params,
    }
    print(
        json.dumps({"config": cfg, "threads": 2, "load_s": monotonic() - start}),
        flush=True,
    )
    for case in challenge():
        trial.trace.calls = []
        with tempfile.TemporaryDirectory() as temp:
            row = one(case, processor, encoder, Path(temp))
            row["answers"] = trial.trace.calls
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("step", choices=["fit", "test", "report"])
    a = parser.parse_args()
    sys.addaudithook(_offline)
    if a.step == "fit":
        train(a)
    elif a.step == "test":
        test(a)
    else:
        from challenge import challenge
        from report import answer_stats

        from study import evaluate

        runs = {
            n + "-challenge": list(challenge())
            for n in ("control", "examples", "tuned")
        }
        evaluate(a.folder, runs)
        answer_stats(a.folder, runs)
