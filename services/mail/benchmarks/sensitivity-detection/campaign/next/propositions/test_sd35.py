"""Development-only structure checks, no model downloads."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest
from mail.policy import Taxonomy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit35 import intervals, values
from exchange35 import FIELDS, VERSION, load, paired, validate


def example():
    raw = dict.fromkeys(FIELDS, "")
    raw.update(id="format", body="✓ A. B. A.")
    x = {
        "category": "health",
        "actor": "writer",
        "voice": "current",
        "mode": "affirm",
        "parts": [["body", 2, 3, "A"], ["body", 5, 6, "B"]],
        "cores": [["body", 2, 3, "A"], ["body", 5, 6, "B"]],
        "links": [],
    }
    return raw, {
        "id": "format",
        "version": VERSION,
        "checked": sorted(FIELDS),
        "items": [x],
        "public": [["body", 8, 9, "A"]],
    }


def test_unicode_overlaps_and_links():
    raw, v = example()
    v["items"].append({"category": "name", "parts": [["body", 2, 3, "A"]], "links": []})
    validate(raw, v, Taxonomy.load())
    assert paired(v, v) == (1, 1, 1)
    x = deepcopy(v)
    x["items"][0]["mode"] = "deny"
    assert paired(v, x) == (1, 1, 0)
    x = deepcopy(v)
    x["items"][0]["parts"].pop()
    x["items"][0]["cores"].pop()
    assert paired(v, x) == (1, 1, 0)
    x = deepcopy(v)
    x["items"].append({**v["items"][0], "parts": [["body", 2, 6, "A. B"]]})
    validate(raw, x, Taxonomy.load())
    assert paired(v, x) == (1, 2, 1)


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "bool",
        "covered",
        "core",
        "tier",
        "duplicate",
        "invented",
        "offset",
        "blank",
    ],
)
def test_reject(bad):
    raw, v = example()
    x = v["items"][0]
    if bad == "missing":
        v["checked"].pop()
    if bad == "bool":
        x["parts"][0][1] = True
    if bad == "covered":
        v["public"] = [["body", 2, 3, "A"]]
    if bad == "core":
        x["cores"].pop()
    if bad == "tier":
        x["tier"] = 0
    if bad == "duplicate":
        v["items"].append(x)
    if bad == "invented":
        x["category"] = "risk"
    if bad == "offset":
        x["parts"][0][1] = 1
    if bad == "blank":
        x["parts"] = []
    with pytest.raises(ValueError):
        validate(raw, v, Taxonomy.load())


def test_no_duplicate_keys(tmp_path):
    p = tmp_path / "records"
    p.write_text('{"id":"a","id":"a"}')
    with pytest.raises(ValueError):
        load(p)


def test_proposal_offsets_and_literal_punctuation():
    t = "✓ A but B. C?"
    p = intervals(t, [(0, 10), (11, 13)])
    assert (0, 9) in p["trim"] and (0, 13) in p["adjacent"]
    assert (8, 9) in p["clause"]
    assert (8, 10) in dict(values(t))["atom16"]
    assert (8, 10) not in dict(values(t))["atom1"]
