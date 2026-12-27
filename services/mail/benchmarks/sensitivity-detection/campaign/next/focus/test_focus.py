from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    here = Path(__file__).resolve().parent
    monkeypatch.setenv("MAIL_MODELS_DIR", str(tmp_path))
    for path in [
        here.parents[4] / "scripts",
        *(here.parents[2] / k for k in ("shared", "few-shot", "calibration")),
        here.parents[1],
        here.parent,
        here,
    ]:
        monkeypatch.syspath_prepend(str(path))


def test_new_families():
    from collections import Counter

    from mail.processing.parse import parse

    from data import sample
    from fresh import make

    seen = set()
    for split, n in [("slots", 64), ("links", 48), ("blind", 64)]:
        arr = make(split)
        assert len(arr) == n
        assert set(Counter(c["family"] for c in arr).values()) == {2}
        for c in arr:
            assert c["core"] not in seen
            seen.add(c["core"])
            body = next(
                s for s in parse(c["mime"].encode()).sources if s.kind == "body_excerpt"
            )
            assert "{" not in body.text
    assert Counter((i // 2) % 3 for i in sample("blind")) == {0: 8, 1: 8, 2: 8}


def test_budget_and_coverage():
    from mail.processing.pipeline import locate

    from choose import bounded

    raw = (
        "Hi,\n"
        + "\n".join(f"Check the list in drawer {j}." for j in range(12))
        + "\nThanks."
    )
    src = [SimpleNamespace(kind="body_excerpt", text=raw)]
    kept, summary = bounded(src)
    assert len(kept) == 8 and summary == kept[:3]
    assert all(locate(raw, k["quote"]) and "drawer" in k["quote"] for k in kept)


def test_role_outputs_and_speaker_changes():
    pytest.importorskip("sklearn")
    import json

    from improved import bridge
    from roles import apply, infer

    s = [SimpleNamespace(text="The padlock needs 4382 and 2475.", kind="body_excerpt")]
    rows = infer(s, json.loads(Path(__file__).with_name("model.json").read_text()))
    assert sum("number" in v["roles"] for u in rows for v in u["candidates"]) == 2
    for u in rows:
        for v in u["candidates"]:
            v["score"] = 0
    assert apply(rows, "scoped", 0.5)[1]
    t = "My foot hurts."
    for sep in ("\nPat: ", "\n> ", "\n\n"):
        assert not bridge(
            [SimpleNamespace(text=t + sep + "It still hurts.", kind="body_excerpt")],
            [(0, 0, len(t), "health")],
            True,
        )
