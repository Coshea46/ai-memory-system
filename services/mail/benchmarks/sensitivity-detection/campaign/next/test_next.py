"""No model downloads or user data."""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def path(monkeypatch, tmp_path):
    base = Path(__file__).resolve().parent
    monkeypatch.setenv("MAIL_MODELS_DIR", str(tmp_path))
    for f in [
        base.parents[3] / "scripts",
        *(base.parents[1] / s for s in ["shared", "few-shot", "calibration"]),
        base.parent,
        base,
    ]:
        monkeypatch.syspath_prepend(str(f))


def test_splits():
    from fixture import labels
    from mail.processing.parse import parse
    from score import T

    from deck import cases

    seen = set()
    for split, n, ngold, nnegative in [
        ("calibrate", 104, 52, 52),
        ("final", 176, 107, 80),
        ("repeat", 120, 61, 60),
        ("probe", 108, 55, 54),
        ("transfer2", 64, 39, 32),
    ]:
        arr = cases(split)
        assert len(arr) == n == len({r["id"] for r in arr})
        assert sum(not c["gold"] for c in arr) == nnegative
        assert sum(len(c["gold"]) for c in arr) == ngold
        counts = Counter(c["family"] for c in arr)
        assert counts and set(counts.values()) <= {1, 2}
        if split == "final":
            assert {g[1] for c in arr for g in c["gold"]} == set(T.levels)
        for c in arr:
            key = c["key"][0][1].casefold()
            assert key not in seen
            seen.add(key)
            docs = parse(c["mime"].encode()).sources
            assert len(labels(c, docs)) == len(c["gold"])


def source(t):
    return SimpleNamespace(kind="body_excerpt", text=t)


def test_context_is_local():
    pytest.importorskip("sklearn")
    from claim import proposals

    src = [
        source("My appeal failed. They reopened it."),
        source("It was cancelled, and please pack the bag."),
    ]
    parts = proposals(src, "join")
    assert [u["text"] for u in parts] == [
        src[0].text,
        "It was cancelled",
        "please pack the bag.",
    ]
    assert parts[0]["following"] == parts[1]["previous"] == ""
    for u in parts:
        assert src[u["source"]].text[u["start"] : u["end"]] == u["text"]


def test_incomplete_candidates_fail():
    pytest.importorskip("sklearn")
    from integrity import validate_values

    src = [source("💌 6241")]
    valid = {"span": (0, 2, 6, "never"), "kind": "number", "score": 0.9}
    validate_values(src, [valid])
    for bad in [
        [],
        [valid, valid],
        [dict(valid, score=np.nan)],
        [dict(valid, score=-0.1)],
        [dict(valid, span=(0, 1, 6, "never"))],
    ]:
        with pytest.raises(ValueError):
            validate_values(src, bad)


def test_do_not_bridge_routine_instruction():
    pytest.importorskip("sklearn")
    from claim import proposals
    from closure import extra

    src = [source("I owe rent and I am broke, and please sign here.")]
    parts = proposals(src, "clause")
    p = [(0, u["start"], u["end"], "finance") for u in parts[:2]]
    spans = extra(src, parts, np.zeros((3, 6)), p, 0.25, True)
    assert (0, 0, parts[1]["end"], "finance") in spans
    assert all(end <= parts[1]["end"] for _, _, end, _ in spans)
