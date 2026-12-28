"""Exercise fail-closed handling of candidate loss at the real worker."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from candidates import Adapter
from mail.embedding import MiniLM
from mail.policy import SUMMARY
from mail.processing.smoke import _offline
from run import Probe, one
from units import ROOT
from worker_testbed import replay

from approach import Trial
from deck import cases


def run(out):
    sys.addaudithook(_offline)
    replay(out / "ranks.jsonl")
    encoder = MiniLM(ROOT)
    p = Probe.load(ROOT)
    trial = Trial("conservative", out, encoder)
    p.qwen = Adapter(p.qwen, trial)
    score = trial.model.score
    for mode in ("empty", "duplicate", "nan", "summary"):
        trial.trace = []

        def fault(s, mode=mode):
            v = score(s)
            if mode == "summary":
                if s[0].kind == SUMMARY:
                    raise ValueError("synthetic summary fault")
                return v
            assert v
            if mode == "empty":
                return []
            if mode == "duplicate":
                return v + v
            v[0]["score"] = float("nan")
            return v

        with patch.object(trial.model, "score", fault), TemporaryDirectory() as tmp:
            row = one(
                cases("final")[0 if mode == "summary" else 2], p, encoder, Path(tmp)
            )
        assert trial.trace[-1]["error"] == "ValueError"
        if mode == "summary":
            assert (
                row["status"] == "complete"
                and row["revision"]["summary_partial"]
                and row["views"]
            )
            assert not any(s["kind"] == SUMMARY for s in row["revision"]["segments"])
            assert all(not r["summaries"] for r in row["opened"].values())
        else:
            assert (
                row["status"] != "complete"
                and not row["views"]
                and "revision" not in row
            )
        print(json.dumps({"injection": mode, "trace": trial.trace, **row}), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
