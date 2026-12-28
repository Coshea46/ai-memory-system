"""Follow-up experiment invariants, without loading any model."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from mail.processing import local
from mail.processing.parse import parse
from mail.processing.records import ProcessingError, Source

from fixture import cases, labels


@pytest.fixture()
def follow(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root.parents[1] / "scripts"))
    for d in ("few-shot", "calibration", "decoding"):
        monkeypatch.syspath_prepend(str(root / d))
    return root


def test_coverage_and_disjointness(follow):
    from challenge import challenge
    from demos import examples
    from paired import batch
    from samples import development, held

    all_tags = set(local.CATEGORIES)
    bodies = []
    for group in [list(challenge()), development(), held()]:
        seen = set()
        for c in group:
            sources = parse(c["mime"].encode()).sources
            seen.update(g[3] for g in labels(c, sources))
            bodies.extend(x.text for x in sources if x.kind.endswith("excerpt"))
        assert seen == all_tags
    before = list(cases("test")) + list(cases("confirm"))
    bodies.extend(s.text for c in before for s in parse(c["mime"].encode()).sources)
    demos = list(examples())
    assert len(demos) == 17
    assert len(batch("screen")) == 5
    assert len([o for _, o in demos if not o]) >= 2
    for src, answer in demos:
        assert not any(next(iter(src.values())) in body for body in bodies)
        for tag in answer:
            assert list(tag) == ["source", "quote", "category"]
            assert src[tag["source"]].count(tag["quote"]) == 1


def test_threshold_ties_and_strict_credit(follow):
    from tune import fit

    row = {
        "gold": [(0, 3, k) for k in local.CATEGORIES],
        "raw": [
            {"start": 0, "end": 3, "category": "health", "confidence": 0.24},
            {"start": 0, "end": 1, "category": "name", "confidence": 0.14},
        ],
    }
    chosen, table = fit([row])
    assert chosen["name"] == 0.3 and chosen["health"] == 0.2 and chosen["never"] == 0.3
    assert len(table) == 6 * len(local.CATEGORIES)


def test_length_rejects_before_model(follow):
    from tune import predict, schema, uniform

    model = Mock()
    model.processor.transform_record.return_value = SimpleNamespace(
        input_ids=list(range(513))
    )
    with pytest.raises(ProcessingError):
        predict(model, "Test", schema("expanded"), uniform(0.30))
    model.extract_entities.assert_not_called()


def test_schema_no_silent_change(follow):
    from tune import schema

    for variant in ("original", "expanded"):
        assert list(schema(variant)) == list(local.CATEGORIES)


@pytest.mark.parametrize(
    "name",
    [
        "main",
        "template",
        "direct",
        "open-category",
        "multiline",
        "split",
        "sample",
        "all-examples",
    ],
)
def test_qwen_scoped_settings(follow, name):
    from settings import BASE, SETTINGS, Trial

    q = object.__new__(local.Qwen)
    q._generate = Mock(return_value=b"[]")
    q._prompt = Mock(return_value=[42])
    q.model = SimpleNamespace(n_ctx=lambda: 8192, generate=None)
    q.thinking_grammar = None
    q._answer_grammar = Mock(return_value="grammar")
    trial = Trial(q, SETTINGS[name])
    docs = (Source("subject", "Private", "s"), Source("body_excerpt", "Do this.", "b"))
    assert trial("sensitivity", docs) == []
    assert len(trial.trace.calls) == (2 if name == "split" else 1)
    assert all(a["final"] == "[]" for a in trial.trace.calls)
    assert local.PROMPTS["sensitivity"] == BASE and local.THINK_TOKENS == 128
    assert q._answer_grammar.call_args.args[1] == (
        "select" if name == "multiline" else "sensitivity"
    )
    assert (
        "enum" in q._answer_grammar.call_args.args[0]["items"]["properties"]["category"]
    ) == (name != "open-category")
    trial("select", docs)
    assert len(trial.trace.calls) == (2 if name == "split" else 1)
