"""Tests of SD-36 matching, abstentions and Unicode positions. No pilot examples."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
from lock36 import locked
from score36 import aligns, breakdown, covered, intervals, positions, proxy


def test_no_guess_on_digest(tmp_path):
    p = tmp_path / "invalid"
    p.write_bytes(b"")
    with pytest.raises(ValueError):
        locked(p)


def test_linked_never_and_hold():
    p = ["body", 0, 1, "x"]
    q = ["body", 2, 4, "–y"]
    x = {"parts": [p, q], "category": "never", "links": []}
    y = {
        "items": [{**x, "parts": [p]}, {**x, "parts": [q], "category": "uncertain"}],
        "public": [],
    }
    assert positions(x["parts"]) == {("body", 0), ("body", 2), ("body", 3)}
    _, r = next(covered(y, [x]))
    assert (
        r["adequate"] == 0
        and r["adequate_or_hold"] == 1
        and r["insufficient_positions"] == 2
    )
    y["items"][1]["category"] = "never"
    _, r = next(covered(y, [x]))
    assert r["adequate"] == 1 and r["exact_group"] == 0 and r["single_item_whole"] == 0


def test_counterfactual_is_not_a_match():
    x = {
        "parts": [["body", 0, 1, "x"]],
        "cores": [["body", 0, 1, "x"]],
        "category": "finance",
        "links": [],
        "voice": "quoted",
        "actor": "third",
        "mode": "affirm",
    }
    v = {**x, "voice": "current"}
    assert not proxy(x, v) and proxy(x, v, ())
    assert aligns([x], [x, x], proxy) == 1
    result = breakdown(
        {"body": "x?"},
        {"items": [x], "public": [["body", 0, 2, "x?"]]},
        {"items": [v], "public": [["body", 0, 1, "x"]]},
    )
    assert result["proxy"] == 0 and result["cores"] == 1
    assert result["lr_missing_terminal_only"] == 1 and result["rl_intact"] == 1


def test_zero_support_and_cluster_ratio():
    absent, full = intervals(
        [{"empty": (0, 0), "all": (1, 1)}, {"empty": (0, 0), "all": (0, 9)}]
    )
    assert absent["estimate"] == "" and absent["defined_draws"] == 0
    assert full["estimate"] == 0.1 and full["defined_draws"] == 10000
