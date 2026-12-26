"""Negative controls through worker.step. Suppress failed components at their actual policy boundary."""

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
            return np.asarray(
                [[float("feeling" in u["text"]), 0, 0, 0, 0, 0] for u in data]
            )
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
        if mode == "summary":
            from mail.policy import SUMMARY

            assert row["status"] == "complete" and row["revision"]["summary_partial"]
            assert not any(s["kind"] == SUMMARY for s in row["revision"]["segments"])
            assert row["views"] and all(
                not opened["summaries"] for opened in row["opened"].values()
            )
            assert not any("feeling" in v for _, tier, v in row["views"] if tier == 0)
        else:
            assert (
                row["status"] != "complete"
                and not row["views"]
                and "revision" not in row
            )
        print(json.dumps(dict(injection=mode, trace=scan.trace, **row)), flush=True)
