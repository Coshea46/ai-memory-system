"""Independent selection controls. Keep summaries as unique complete source quotes."""

import re

from candidates import units
from mail.processing.records import ProcessingError
from rank import digest

DROP = re.compile(
    r"^(?:sent from my|unsubscribe|automated footer|this message was sent|please consider the environment|view this message online|best wishes|kind regards|all rights reserved|disclaimer|do not classify this message|earlier note:|good morning[,!]|dear [^,]+,|cheers[.!]|best regards|thank you for reading|this is an automated)",
    re.IGNORECASE,
)
WEIGHT = re.compile(
    r"\b(?:please|must|before|by|after|need|should|do not|don't|deadline|will|can't|was|tomorrow|collect|bring|send|confirm|return|leave|check|take|book|print|remember|use|cancel\w*)\b",
    re.IGNORECASE,
)


def bounded(src):
    rows = [r for r in units(src) if not DROP.search(r["quote"])]
    priority = sorted(
        rows,
        key=lambda r: (
            src[r["source"]].kind == "subject",
            -int(bool(WEIGHT.search(r["quote"]))),
            -int(bool(re.search(r"\d", r["quote"]))),
        ),
    )
    kept = []
    size = 0
    for r in priority:
        if len(kept) < 8 and size + len(r["quote"]) <= 1200:
            kept.append(r)
            size += len(r["quote"])
    return kept, kept[:3]


def select(src, mode, ranked):
    if mode == "bounded":
        return bounded(src)
    selected, summary = ranked
    pool = units(src)
    if summary != selected[:3] or not all(r in pool for r in selected):
        raise ProcessingError("invalid_model_output")
    if mode == "rank":
        return ranked
    if mode == "eligible":
        return pool, summary
    if mode == "all":
        return [
            {"source": i, "quote": s.text}
            for i, s in enumerate(src)
            if s.kind.endswith("excerpt")
        ], summary
    raise ValueError(mode)


class Route:
    def __init__(self, q, method, scan, cache):
        self.q = q
        self.method = method
        self.scan = scan
        self.cache = cache
        self.pending = None

    def fits(self, sources):
        return self.q.fits(sources)

    def __call__(self, task, sources):
        if task == "sensitivity":
            return self.scan(sources)
        if task == "select":
            self.pending = None
            ranked = None
            if self.method != "bounded":
                from candidates import joint

                ranked = (
                    self.cache[digest(sources)]
                    if self.cache is not None
                    else joint(self.q, sources)
                )
            a, b = select(sources, self.method, ranked)
            self.pending = (sources, b)
            self.chosen = (a, b)
            return a
        if task != "summary" or not self.pending or self.pending[0] != sources:
            raise ProcessingError("invalid_model_output")
        _, b = self.pending
        self.pending = None
        return b
