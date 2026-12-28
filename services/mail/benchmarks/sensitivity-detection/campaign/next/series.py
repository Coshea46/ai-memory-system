"""Exact replay of fixed Presidio results for ablations only. Never cache across live jobs."""

import contextlib
import sys
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

from mail.embedding import MiniLM
from run import Probe
from units import ROOT

from jobs import main


def series(out, split, arms):
    p = Probe.load(ROOT)
    q = p.qwen
    encoder = MiniLM(ROOT)
    p.detector = lru_cache(None)(p.detector)
    with (
        patch.object(Probe, "load", return_value=p),
        patch("jobs.MiniLM", return_value=encoder),
    ):
        for arm in arms:
            p.qwen = q
            with (
                (out / f"{arm}.{split}.rank.worker").open("w") as f,
                contextlib.redirect_stdout(f),
            ):
                main(out, arm, split, "rank")
            print(arm, p.detector.cache_info(), flush=True)


if __name__ == "__main__":
    series(Path(sys.argv[1]), sys.argv[2], sys.argv[3:])
