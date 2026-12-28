"""SD-06. Scoped Qwen variations. All final JSON still passes Mail's own checks."""

import json
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from demos import examples, supplement
from mail.processing import local
from paired import Trace

THINK = " Think in one short sentence, then close </think> immediately."
BASE = local.PROMPTS["sensitivity"]
SETTINGS = {
    "main": {},
    "cap32": {"budget": 32},
    "template": {"budget": 0, "keep_directive": True},
    "direct": {"budget": 0},
    "multiline": {"budget": 0, "lines": True},
    "open-category": {"budget": 0, "open_category": True},
    "descriptions": {"budget": 0, "extra": "labels"},
    "short-examples": {"budget": 0, "extra": "short"},
    "all-examples": {"budget": 0, "extra": "all"},
    "split": {"budget": 0, "separate": True},
    "sample": {"budget": 0, "sample": True},
    "ctx4096": {"budget": 0, "ctx": 4096},
}


def extra(name):
    if name == "all":
        return supplement()
    if name == "labels":
        desc = json.loads(
            (Path(__file__).resolve().parents[1] / "shared" / "labels.json").read_text()
        )
        return " Definitions. " + " ".join(
            f"{cat}: {definition}." for cat, definition in desc.items()
        )
    if name == "short":
        allowed = {"health", "finance", "never", "private_meeting"}
        selected = [
            e for e in examples() if any(a["category"] in allowed for a in e[1])
        ]
        selected.insert(0, next(e for e in examples() if not e[1]))
        return (
            " Examples. "
            + " ".join(json.dumps(i) + " => " + json.dumps(o) for i, o in selected)
            + " Label only the input."
        )
    if name is not None:
        raise ValueError(name)
    return ""


class Trial:
    def __init__(self, q, options):
        self.q = q
        self.fits = q.fits
        self.params = options
        self.trace = Trace(q)
        self.budget = options.get("budget", 128)
        self.cap = min(6400, q.model.n_ctx() - local.ANSWER_TOKENS - self.budget - 8)
        if self.budget and self.budget != 128:
            from llama_cpp import LlamaGrammar

            end = f"<[{q.end_think[0]}]>"
            self.limit = LlamaGrammar.from_string(
                f"root ::= (!{end}){{1,{self.budget}}} {end}", verbose=False
            )
        else:
            self.limit = q.thinking_grammar

    def __call__(self, task, sources):
        if task != "sensitivity":
            with patch.object(local, "PROMPT_TOKENS", self.cap):
                return self.q(task, sources)
        if self.params.get("separate"):
            hits = []
            for i, s in enumerate(sources):
                found = self.scan((s,))
                self.trace.calls[-1]["original_index"] = i
                hits.extend(dict(item, source=i) for item in found)
            return hits
        return self.scan(sources)

    def scan(self, sources):
        q = self.q
        opts = self.params
        render, generate, grammar, sample = (
            q._prompt,
            q._generate,
            q._answer_grammar,
            q.model.generate,
        )

        def format_input(system, data, *, thinking):
            assert thinking and system.endswith(THINK)
            if not self.budget and not opts.get("keep_directive"):
                system = system.removesuffix(THINK)
            return render(system, data, thinking=bool(self.budget))

        def answer(prompt, g, *, thinking):
            return generate(prompt, g, thinking=bool(self.budget))

        def constrain(schema, task):
            spec = deepcopy(schema)
            if opts.get("open_category"):
                del spec["items"]["properties"]["category"]["enum"]
            return grammar(spec, "select" if opts.get("lines") else task)

        def stochastic(*args, **kwargs):
            q.model.set_seed(1234)
            return sample(*args, **dict(kwargs, temp=0.5, top_p=0.8, top_k=20, min_p=0))

        with ExitStack() as stack:
            stack.enter_context(
                patch.dict(local.PROMPTS, sensitivity=BASE + extra(opts.get("extra")))
            )
            for obj, key, val in [
                (local, "PROMPT_TOKENS", self.cap),
                (local, "THINK_TOKENS", self.budget),
                (q, "thinking_grammar", self.limit),
                (q, "_prompt", format_input),
                (q, "_generate", answer),
                (q, "_answer_grammar", constrain),
            ]:
                stack.enter_context(patch.object(obj, key, val))
            if opts.get("sample"):
                stack.enter_context(patch.object(q.model, "generate", stochastic))
            return self.trace("sensitivity", sources)
