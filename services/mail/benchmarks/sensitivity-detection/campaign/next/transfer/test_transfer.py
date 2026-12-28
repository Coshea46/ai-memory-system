"""Mechanical invariants only. No authored tuning or test set."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def path(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent))


def test_split_barrier():
    from intake import validate_groups

    sample = {"split": "train", "deck": "natural", "author_id": "A", "family_id": "F"}
    other = {"split": "dev", "deck": "natural", "author_id": "B", "family_id": "G"}
    validate_groups([sample, other])
    for change in (
        {"author_id": "a"},
        {"family_id": " F"},
        {"split": "final"},
        {"family_id": ""},
    ):
        with pytest.raises(ValueError):
            validate_groups([sample, {**other, **change}])


def test_duplicates():
    from intake import similarities

    def row(uid, text):
        return {
            "id": uid,
            "split": uid,
            "sources": [{"kind": "body_excerpt", "text": text}],
        }

    z = "a b c d e f g h i j k l m"
    hits = list(
        similarities([row("train", z), row("dev", z + " n"), row("dev", z.upper())])
    )
    assert (
        len(hits) == 3
        and sum(h["exact"] for h in hits) == 1
        and sum(h["cross_split"] for h in hits) == 2
    )


def test_unicode_headers_and_duplicate_ranges():
    from intake import align

    raw = {
        "id": "i",
        "subject": "Θ",
        "from_name": "Ñ",
        "from_email": "n@example.invalid",
        "body": "é 🟠 é",
    }
    meta = {"split": "train", "deck": "natural", "author_id": "x", "family_id": "g"}
    marks = [
        {"field": "body", "start": 4, "end": 5, "quote": "é", "category": k, "tier": 3}
        for k in ["finance", "health"]
    ]
    marks.append(
        {
            "field": "from_name",
            "start": 0,
            "end": 1,
            "quote": "Ñ",
            "category": "name",
            "tier": 2,
        }
    )
    gold = {"annotations": marks, "public_statements": []}
    aligned = align(raw, gold, meta)
    assert aligned["annotations"][1]["start"] == 4
    for v in aligned["annotations"]:
        assert (
            aligned["sources"][v["source"]]["text"][v["start"] : v["end"]] == v["quote"]
        )
    with pytest.raises(ValueError):
        align(raw, {**gold, "annotations": marks + marks}, meta)
    with pytest.raises(ValueError):
        align(raw, {**gold, "annotations": [{**marks[0], "quote": "x"}]}, meta)


def test_windows_and_partial_token():
    from features28 import Sequence, atoms, chunks, proposals

    for n in (1, 254, 255, 512, 10003):
        count = np.zeros(n, dtype=int)
        for a, b in chunks(n):
            assert b - a <= 254
            count[a:b] += 1
        assert count.min() > 0
    text = "aa, β–C. dd"
    q = Sequence("x", 0, "subject", text, atoms(text), np.empty(0))
    assert q.offsets(*q.target(1, 2)) == (0, 2)
    assert (0, 1) in proposals(q, "phrase")
    assert (0, len(q.bounds)) in proposals(q, "phrase")


def test_overlapping_decoders_and_missing_result():
    pytest.importorskip("torch")
    from features28 import Sequence, atoms
    from heads28 import decode, token_targets

    q = Sequence(
        "x",
        0,
        "subject",
        "a b c",
        atoms("a b c"),
        np.empty(0),
        ((0, 3, "a"), (2, 5, "b")),
        ((0, 1),),
    )
    y, m = token_targets(q, ["a", "b"])
    assert m[0, 1, 0] == 0 and m[0, 0, 0] == 1
    assert set(decode(q, ["a", "b"], (None, y), [0.5, 0.5])) == set(q.gold)
    assert set(decode(q, ["a", "b"], ([(0, 2), (1, 3)], np.eye(2)), [0.5, 0.5])) == set(
        q.gold
    )
    with pytest.raises(ValueError):
        list(decode(q, ["a", "b"], (None, y[:-1]), [0.5, 0.5]))


def test_head_roundtrip(tmp_path):
    pytest.importorskip("torch")
    from features28 import Sequence, atoms
    from heads28 import MODES, Head, fit, predict
    from screen28 import coverage

    # Matrix plumbing, no language model or calibration.
    text = "a b c."
    q = Sequence(
        "x",
        0,
        "subject",
        text,
        atoms(text),
        np.eye(4, dtype=np.float32),
        ((0, 6, "a"), (2, 3, "b")),
    )
    for mode in MODES:
        m, _ = fit([q], ["a", "b"], mode, epochs=1)
        p = tmp_path / mode
        m.save(p, {"probe": True})
        other, meta = Head.load(p)
        assert meta["probe"]
        a, x = predict(m, q)
        b, y = predict(other, q)
        assert a == b and np.isfinite(x).all() and np.array_equal(x, y)
    assert [r["proposed"] for r in coverage(q, "sentence")] == [True, False]
    assert all(r["proposed"] for r in coverage(q, "phrase"))


def test_review_only():
    pytest.importorskip("torch")
    from features28 import Sequence, atoms
    from heads28 import span_targets, token_targets

    q = Sequence(
        "x", 0, "subject", "a", atoms("a"), np.eye(1, dtype=np.float32), (), ((0, 1),)
    )
    assert not token_targets(q, ["a"])[1].any()
    assert not span_targets(q, ["a"], [(0, 1)])[1].any()


def test_review_labels_and_unsupported_classes():
    pytest.importorskip("torch")
    from screen28 import GRID, choose

    samples = []
    for k in ("ALL", "a", "b", "c"):
        for cut in GRID:
            samples.append(
                {
                    "field": "combined",
                    "category": k,
                    "cut": cut,
                    "gold": 1 if k == "b" else 16,
                    "covered": 1,
                    "outside_task_chars": 0,
                    "f2": float(cut == (0.5 if k == "ALL" else 0.2)),
                }
            )
    cuts = choose(samples, ["a", "b", "c"], [True, True, False])
    assert cuts["global_cut"] == [0.5, 0.5, 2.0]
    assert cuts["category"] == [0.2, 0.5, 2.0]


def test_no_blind_file_reads(tmp_path):
    from intake import prepare

    path = tmp_path / "paths.json"
    path.write_text('[{"split":"train"},{"split":"dev"},{"split":"final"}]')
    with pytest.raises(ValueError, match="train and dev only"):
        prepare(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_whitespace_bridge_and_separate_values(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    # Test the offset operation independently of the worker's model imports.
    import sys

    monkeypatch.setitem(sys.modules, "units", SimpleNamespace(split_text=None))
    from roles31 import bridge

    src = [SimpleNamespace(text="a b c\nd")]
    preds = {
        (0, 0, 1, "never"),
        (0, 2, 3, "never"),
        (0, 4, 5, "never"),
        (0, 6, 7, "never"),
        (0, 0, 3, "health"),
    }
    assert bridge(preds, src) == {
        (0, 0, 5, "never"),
        (0, 6, 7, "never"),
        (0, 0, 3, "health"),
    }
    assert bridge({(0, 0, 1, "never"), (0, 4, 5, "never")}, src) == {
        (0, 0, 1, "never"),
        (0, 4, 5, "never"),
    }


def test_no_raw_id_or_label_as_feature():
    pytest.importorskip("torch")
    from features28 import Sequence, atoms
    from lattice30 import lattice, shape

    q = Sequence("id", 0, "subject", "a b", atoms("a b"), None)
    base = shape(q)
    q.id = "other"
    q.gold = ((0, 3, "health"),)
    assert np.array_equal(base, shape(q))
    r, s = lattice(
        q, np.array([[0.95, 0.95, 0.04, 0.9, 0.9], [0.95, 0.03, 0.94, 0.9, 0.9]])
    )
    assert r == [(0, 2)] and s.shape == (1, 2)


def test_release_ambiguity_and_thread_groups():
    from release29 import link, normalize

    g = {"annotations": [], "ambiguities": [{"tier": "uncertain", "category": "x"}]}
    v = normalize(g, "H")
    assert v["annotations"][0]["raw_category"] == "x"
    assert v["annotations"][0]["category"] == "uncertain"
    assert not g["annotations"]
    raw = {
        "a-1": {"subject": "Two words", "from_email": "a@example.invalid"},
        "a-2": {"subject": "RE: two words", "from_email": "b@example.invalid"},
    }
    mapping, _, _ = link(raw, [])
    assert len(set(mapping.values())) == 1
