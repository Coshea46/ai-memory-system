"""SD-04. Local, synthetic worker only. Capture final answers before parsing."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from time import monotonic

from mail.embedding import MiniLM
from mail.processing.local import CATEGORIES, PROMPTS
from mail.processing.pipeline import locate
from mail.processing.smoke import _offline

from fixture import cases
from run import Probe, one


def batch(split):
    if split == "screen":
        pool = list(cases("test"))
        return [pool[i] for i in (0, 7, 1, 3, 21)]
    from challenge import challenge

    return list(challenge())


class Trace:
    def __init__(self, qwen):
        self.qwen = qwen
        self.fits = qwen.fits
        self.calls = []
        self.active = None
        generate = qwen._generate
        render = qwen._prompt

        def prompt(*a, **kw):
            tokens = render(*a, **kw)
            if self.active is not None:
                self.active["prompt_tokens"] = len(tokens)
            return tokens

        def capture(*a, **kw):
            final = generate(*a, **kw)
            if self.active is not None:
                self.active["final"] = final.decode("utf-8")
            return final

        qwen._prompt = prompt
        qwen._generate = capture

    def __call__(self, task, sources):
        if task != "sensitivity":
            return self.qwen(task, sources)
        payload = self.qwen._payload(sources)[0]
        entry = {
            "stage": "summary" if sources[0].kind == "summary_statement" else "source",
            "input": payload,
            "final": None,
        }
        self.calls.append(entry)
        self.active = entry
        try:
            result = self.qwen(task, sources)
            entry["grounding"] = [
                "unresolved"
                if not locate(sources[x["source"]].text, x["quote"])
                else "uncertain"
                if x["category"] not in CATEGORIES
                else "accepted"
                for x in result
            ]
            return result
        except Exception as e:
            entry["error"] = type(e).__name__
            raise
        finally:
            self.active = None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("variant", choices=["control", "examples"])
    parser.add_argument("split", choices=["screen", "challenge"])
    args = parser.parse_args()
    sys.addaudithook(_offline)
    if args.variant == "examples":
        from demos import supplement

        PROMPTS["sensitivity"] += supplement()
    config = {
        "arm": "main",
        "variant": args.variant,
        "split": args.split,
        "think": 128,
        "ctx": 8192,
        "sensitivity_sha256": hashlib.sha256(
            PROMPTS["sensitivity"].encode()
        ).hexdigest(),
    }
    data = batch(args.split)
    start = monotonic()
    encoder = MiniLM(args.models)
    processor = Probe.load(args.models)
    trace = processor.qwen = Trace(processor.qwen)
    print(
        json.dumps({"config": config, "threads": 2, "load_s": monotonic() - start}),
        flush=True,
    )
    for case in data:
        trace.calls = []
        with tempfile.TemporaryDirectory() as temp:
            row = one(case, processor, encoder, Path(temp))
            row["answers"] = trace.calls
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
