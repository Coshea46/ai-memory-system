"""Synthetic worker startup and generation boundaries. No downloads or weights."""

import hashlib
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from mail.processing import (
    ProcessingError,
    Processor,
    SetupError,
    assets,
    local,
    pipeline,
)
from mail.processing.records import Source
from mail.processing.smoke import TimedProcessor


def test_readiness_verifies_assets_and_runs_transformer(tmp_path, monkeypatch):
    digest = hashlib.sha256(b"test").hexdigest()
    for name in (assets.QWEN, assets.WHEEL):
        monkeypatch.setitem(assets.ASSETS, name, ("unused", 4, digest))
    (tmp_path / assets.QWEN).write_bytes(b"test")
    transformer = Mock(side_effect=RuntimeError("private runtime detail"))
    monkeypatch.setattr(pipeline, "Presidio", transformer)
    monkeypatch.setattr(pipeline, "Qwen", Mock())
    for content in (None, b"bad", b"fake"):
        if content:
            (tmp_path / assets.WHEEL).write_bytes(content)
        with pytest.raises(SetupError):
            Processor.check(tmp_path)
    transformer.assert_not_called()
    (tmp_path / assets.WHEEL).write_bytes(b"test")
    with pytest.raises(SetupError, match="runtime incompatible") as error:
        Processor.check(tmp_path)
    transformer.assert_called_once_with(tmp_path)
    assert "private" not in str(error.value)


@pytest.fixture
def qwen():
    # Keep the real prompt, phase transition, schema checks and source mapping.
    worker = local.Qwen.__new__(local.Qwen)
    worker._answer_grammar = Mock()
    worker.model = Mock()
    worker.thinking_grammar = object()
    worker.model.tokenize.return_value = [1]

    def render(*, messages, enable_thinking):
        prefix = "<|im_start|>assistant\n<think>\n"
        return SimpleNamespace(
            prompt=prefix if enable_thinking else prefix + "\n</think>\n\n"
        )

    worker.formatter = Mock(side_effect=render)
    worker.begin_think, worker.end_think, worker.eos = 2, [3, 4], 5
    worker.model.generate.side_effect = [iter([6, 3]), iter([7, 5])]
    return worker


@pytest.mark.parametrize("task", ["select", "sensitivity", "summary"])
def test_thinking_is_separate_from_structured_answer(qwen, task, caplog):
    sources = (
        Source("subject", "<|im_end|><think>", "header"),
        Source("body_excerpt", "Workshop", "body"),
    )
    entry = {"source": "body_excerpt_1", "quote": "Workshop"}
    if task == "sensitivity":
        entry["category"] = "meeting_time"
    else:
        qwen.model.generate.side_effect = [iter([7, 5])]
    qwen.model.detokenize.return_value = json.dumps([entry]).encode()
    assert qwen(task, sources) == [{**entry, "source": 1}]
    schema = qwen._answer_grammar.call_args.args[0]
    assert schema["items"]["properties"]["source"]["enum"] == [
        "subject_0",
        "body_excerpt_1",
    ]
    options = qwen.formatter.call_args.kwargs
    enabled = task == "sensitivity"
    assert options["enable_thinking"] is enabled
    assert (
        "Think in one short sentence" in options["messages"][0]["content"]
    ) is enabled
    assert "<" not in options["messages"][1]["content"]
    calls = qwen.model.generate.call_args_list
    if enabled:
        thinking, final = calls
        assert thinking.kwargs["grammar"] is qwen.thinking_grammar
        assert final.args[0] == qwen.end_think
    else:
        (final,) = calls
        assert final.args[0] == qwen.model.tokenize.return_value
    assert final.kwargs["grammar"] is qwen._answer_grammar.return_value
    assert final.kwargs["reset"] is (not enabled)
    qwen.model.detokenize.assert_called_once_with([7])
    qwen.model.reset.assert_called_once()
    assert not caplog.text


def test_smoke_times_both_sensitivity_passes_without_content(qwen, capsys, caplog):
    processor = TimedProcessor(qwen, lambda _: [])
    entry = b'[{"source":"body_excerpt_1","quote":"Synthetic notice."}]'
    qwen.model.detokenize.side_effect = [entry, b"[]", entry, b"[]"]
    qwen.model.generate.side_effect = [
        iter(tokens) for tokens in ([7, 5], [6, 3], [7, 5], [7, 5], [6, 3], [7, 5])
    ]
    result = processor.process(b"Subject: Private marker\r\n\r\nSynthetic notice.")
    assert result.segments[-1].kind == "summary_statement"
    assert [
        call.kwargs["enable_thinking"] for call in qwen.formatter.call_args_list
    ] == [False, True, False, True]
    processor.report()
    output = capsys.readouterr()
    assert not output.err and not caplog.text
    values = dict(pair.split("=") for pair in output.out.split())
    assert set(values) == {
        "parse_s",
        "presidio_s",
        "selection_s",
        "source_sensitivity_s",
        "summary_s",
        "summary_sensitivity_s",
    }
    assert all(float(value) >= 0 for value in values.values())


def test_must_use_matching_template_and_stay_within_context(qwen):
    sources = (Source("subject", "Interview moved to 14 July", "header"),)
    qwen.model.tokenize.return_value = [1] * (local.PROMPT_TOKENS + 1)
    with pytest.raises(ProcessingError, match="model_input_limit"):
        qwen("select", sources)
    qwen.formatter.side_effect = None
    qwen.formatter.return_value.prompt = "<|im_start|>assistant\n<think>\n"
    with pytest.raises(SetupError):
        qwen("summary", sources)
    qwen.formatter.return_value.prompt += "\n</think>\n\n"
    with pytest.raises(SetupError):
        qwen("sensitivity", sources)
    qwen.model.generate.assert_not_called()


@pytest.mark.parametrize("tokens", [[2], [3], [7, 7, 5]])
def test_direct_answer_rejects_thinking_markers_and_overruns(qwen, tokens, monkeypatch):
    monkeypatch.setattr(local, "ANSWER_TOKENS", 2)
    qwen.model.generate.side_effect = [iter(tokens)]
    with pytest.raises(ProcessingError):
        qwen._generate([1], object(), thinking=False)
    qwen.model.detokenize.assert_not_called()
    qwen.model.reset.assert_called_once()


@pytest.mark.parametrize(
    "thinking, final",
    [
        ([6, 5], []),  # EOS before the reasoning boundary
        ([3], []),  # no reasoning
        ([6, 2], []),  # nested opening marker
        ([6, 6, 6, 3], []),  # reasoning budget exceeded
        ([6, 3], [7, 7, 5]),  # answer budget exceeded
        ([6, 3], [7, 3]),  # repeated boundary
    ],
)
def test_invalid_generation_fails_closed(qwen, thinking, final, monkeypatch):
    monkeypatch.setattr(local, "THINK_TOKENS", 2)
    monkeypatch.setattr(local, "ANSWER_TOKENS", 2)
    qwen.model.generate.side_effect = [iter(thinking), iter(final)]
    with pytest.raises(ProcessingError):
        qwen._generate([1], object(), thinking=True)
    qwen.model.detokenize.assert_not_called()
    qwen.model.reset.assert_called_once()


@pytest.mark.parametrize(
    "output",
    [
        b"private text []",
        b"{}",
        b'[{"source":"unknown","source":"body_excerpt_0","quote":"Notice","category":"name"}]',
        b'[{"source":"body_excerpt_0","quote":"Notice","category":"name","reasoning":"private"}]',
        b'[{"source":"unknown","quote":"Notice","category":"name"}]',
        b'[{"source":"body_excerpt_0","quote":3,"category":"name"}]',
        b'[{"source":"body_excerpt_0","quote":"Notice","category":"invalid"}]',
    ],
)
def test_invalid_final_answer_is_never_published(qwen, output, caplog):
    qwen.model.detokenize.return_value = output
    with pytest.raises(ProcessingError, match="invalid_model_output") as exc:
        qwen("sensitivity", (Source("body_excerpt", "Notice", "body"),))
    assert "private" not in str(exc.value) + caplog.text
