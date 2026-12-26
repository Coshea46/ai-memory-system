"""Negative controls through worker.step. Fail before publication even on summary-only error."""

import json
import sys
import tempfile
from pathlib import Path

import candidates
import numpy as np
from mail.embedding import MiniLM
from mail.processing.smoke import _offline
from run import Probe, one

from corpus import batch
from models import BudgetError
from units import ROOT
from worker_testbed import Scan, replay


class Broken:
    def __init__(self, mode):
        self.mode = mode
        self.n = 0

    def run(self, data, variant):
        self.n += 1
        if self.mode == "summary" and self.n == 1:
            return np.zeros((len(data), 6))
        if self.mode == "budget":
            raise BudgetError()
        if self.mode == "nonfinite":
            return np.full((len(data), 6), np.nan)
        if self.mode == "label":
            return np.zeros((len(data), 5))
        return np.zeros((len(data) - 1, 6))


if __name__ == "__main__":
    sys.addaudithook(_offline)
    replay(Path(sys.argv[1]))
    encoder = MiniLM(ROOT)
    p = Probe.load(ROOT)
    scan = Scan("fixed", encoder)
    p.qwen = candidates.Adapter(p.qwen, scan)
    for mode in ["budget", "nonfinite", "label", "row", "summary"]:
        scan.trace = []
        m = Broken(mode)
        scan.models["mini"] = m
        with tempfile.TemporaryDirectory() as tmp:
            row = one(batch("fresh")[0], p, encoder, Path(tmp))
        assert m.n == (2 if mode == "summary" else 1)
        assert (
            row["status"] != "complete" and not row["views"] and "revision" not in row
        )
        print(json.dumps(dict(injection=mode, trace=scan.trace, **row)), flush=True)
