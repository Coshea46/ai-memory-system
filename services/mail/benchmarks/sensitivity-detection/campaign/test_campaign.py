"""Lightweight contracts. Model-backed budget and tail checks also run in models.py."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def path(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parent
    monkeypatch.setenv("MAIL_MODELS_DIR", str(tmp_path))
    for folder in [
        root.parent.parent.parent / "scripts",
        *(root.parent / f for f in ["shared", "few-shot", "calibration"]),
        root,
    ]:
        monkeypatch.syspath_prepend(str(folder))


def test_corpus():
    from fixture import labels
    from mail.processing.parse import parse

    from corpus import CATS, batch
    from training import bank
    from units import units

    cases = batch("fresh")
    assert len(cases) == 96 and len({c["family"] for c in cases}) == 48
    assert len({r for r, c in bank()}) == 96
    total = claims = secret = 0
    trained = {t.casefold() for t, c in bank(True)}
    for c in cases:
        sources = parse(c["mime"].encode()).sources
        gold = labels(c, sources)
        for u in units(sources):
            assert u["text"] == sources[u["source"]].text[u["start"] : u["end"]]
            assert u["text"].casefold() not in trained
        total += len(gold)
        claims += sum(z[-1] in CATS for z in gold)
        secret += sum(z[-1] == "never" for z in gold)
    assert (total, claims, secret) == (145, 68, 16)
    locks = "".join(json.dumps(c, sort_keys=True) + "\n" for c in batch("locks"))
    assert (
        hashlib.sha256(locks.encode()).hexdigest()
        == "54117a8715966c20d76863b5e62a092384b35fb493cfd1285d2b0c8f627fc874"
    )


def test_inputs():
    from models import BudgetError, Guard, validate, vector

    def tok(values, **kw):
        assert "max_length" not in kw and not kw["truncation"]
        assert values[0].endswith("TAIL")

        class Mask:
            def sum(self, dim):
                assert dim == 1
                return np.asarray([len(t.split()) for t in values])

        return {"attention_mask": Mask()}

    guard = Guard(tok)
    guard(["ok " * 511 + "TAIL"], truncation=True, max_length=512)
    with pytest.raises(BudgetError):
        guard(["ok " * 512 + "TAIL"])
    for matrix in [
        np.zeros((1, 6)),
        np.zeros((2, 5)),
        np.full((2, 6), np.nan),
        np.full((2, 6), 2),
    ]:
        with pytest.raises(ValueError):
            validate(matrix, 2)
    with pytest.raises(ValueError):
        vector([{"label": "A", "score": 0.5}] * 2, ["A", "B"], "score")


def test_offsets():
    from types import SimpleNamespace

    from units import exact, split_text

    t = "🔸Hello; doors open.\n> Go home.\n"
    assert list(split_text(t)) == [
        (0, 6, "🔸Hello"),
        (8, 19, "doors open."),
        (22, 30, "Go home."),
    ]
    src = [
        SimpleNamespace(
            kind="body_excerpt",
            text="Public inventory code 183251.\nEnter 374621 to unlock the padlock.",
        )
    ]
    h = exact(src)
    assert len(h) == 1 and src[0].text[h[0][1] : h[0][2]] == "374621"
    assert len(exact(src, "broad")) == 2


def test_omission_accounting():
    from audit import availability
    from corpus import batch

    c = next(c for c in batch("fresh") if not c["gold"])
    stats = availability(c, {"views": [], "scans": []})
    assert (
        stats["body_available"] == 0
        and stats["body_public"] == stats["body_omitted"] > 0
    )
    assert stats["negative_body_omitted"] == 1 and stats["useful_public_t0"] == 0


def test_boundary_views():
    from collections import Counter

    from fixture import labels
    from mail.processing.parse import parse

    from boundaries import regroup
    from corpus import batch
    from units import units

    counts = Counter()
    for c in batch("boundary"):
        src = parse(c["mime"].encode()).sources
        for fn in (units, regroup):
            offsets = set()
            for u in fn(src):
                i, a, b = (u[k] for k in ("source", "start", "end"))
                assert src[i].text[a:b] == u["text"]
                offsets.add((i, a, b))
            for i, a, b, cat in labels(c, src):
                counts[fn.__name__, c["id"].split("-")[-1]] += (i, a, b) in offsets
    assert counts["units", "aligned"] == counts["regroup", "aligned"] == 24
    assert counts["units", "mixed"] == counts["units", "cross"] == 0
    assert counts["regroup", "mixed"] == 24
    assert 0 < counts["regroup", "cross"] < 24
