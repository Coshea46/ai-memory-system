import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from mail.policy import Taxonomy
from mail.processing import Processor
from mail.processing.local import CATEGORIES
from mail.processing.parse import parse
from mail.processing.records import Document, ProcessingError, Source, Span

from candidates import Adapter, Boundary, resolve, units
from fixture import cases, labels

T = Taxonomy.load()


def test_all_annotations_and_frozen_split():
    rows = []
    for name in ("dev", "test", "confirm"):
        for c in cases(name):
            doc = parse(c["mime"].encode())
            c["spans"] = labels(c, doc.sources)
            for kind, text in c["useful"]:
                assert any(s.kind == kind and text in s.text for s in doc.sources)
            if name != "confirm":
                rows.append(c)
    assert len({c["mime"] for c in rows}) == len(rows) == 300
    assert sum(len(c["gold"]) for c in rows) == 1304
    assert sum(not c["gold"] for c in rows) == 50
    assert {v[1] for c in rows for v in c["gold"]} == set(CATEGORIES)
    assert set(json.loads(Path(__file__).with_name("labels.json").read_text())) == set(
        T.levels
    )
    assert (
        sha256(
            "".join(json.dumps(c, sort_keys=True) + "\n" for c in rows).encode()
        ).hexdigest()
        == "e2d2c30d9ab8765c91c2f6bb146f249dd6c753bdf7c6bb0d5997f438b25dbf7d"
    )


@pytest.mark.parametrize("bad", [[False], [-1], [1.0], [1], {}, None, ["0"], [0] * 129])
def test_unknown_id_rejected(bad):
    with pytest.raises(ProcessingError):
        resolve([{"quote": "x", "source": 0}], bad)


def test_ids():
    source = Source(
        "body_excerpt", "Hello,\nDo not cancel unless it rains.\nWait.\nWait.", "body"
    )
    rows = units([source])
    assert rows == [{"quote": "Do not cancel unless it rains.", "source": 0}]
    assert resolve(rows, [0, 0]) == (rows, rows)
    with pytest.raises(ProcessingError):
        Adapter(None, None)("summary", (source,))


def fake_boundary(raw, n=4):
    model = Boundary.__new__(Boundary)
    model.schema = {"never": "credentials"}
    model.threshold = 0.30
    model.model = SimpleNamespace(
        processor=SimpleNamespace(
            transform_record=lambda *a, **kw: SimpleNamespace(input_ids=range(n))
        ),
        create_schema=lambda: SimpleNamespace(entities=lambda schema: schema),
        extract_entities=lambda *a, **kw: {"entities": raw},
    )
    return model


def hit(start=2, end=6, text="1234", confidence=0.8):
    return {
        "never": [{"start": start, "end": end, "text": text, "confidence": confidence}]
    }


@pytest.mark.parametrize(
    "bad",
    [
        {},
        hit(start=1),
        hit(end=7),
        hit(confidence=float("nan")),
        hit(text="2345"),
        hit(confidence=0.1),
    ],
)
def test_boundary_rejects_malformed(bad):
    with pytest.raises(ProcessingError):
        fake_boundary(bad)([Source("body_excerpt", "🔒 1234", "a")])


def test_no_truncation_or_byte_offsets():
    s = Source("body_excerpt", "🔒 1234", "a")
    assert fake_boundary(hit())([s]) == [
        {"category": "never", "quote": "1234", "source": 0}
    ]
    with pytest.raises(ProcessingError):
        fake_boundary(hit(), 513)([s])


def test_summary_check_and_presidio_union(monkeypatch):
    text = "Order the copies."
    doc = Document((Source("body_excerpt", text, "body"),), ())
    row = [{"quote": text, "source": 0}]
    monkeypatch.setattr("candidates.joint", lambda q, s: (row, row))
    calls = []

    def detector(sources):
        calls.append(sources[0].kind)
        if len(calls) == 2:
            return [{"category": "never", "quote": "copies", "source": 0}]
        return []

    adapter = Adapter(SimpleNamespace(fits=lambda s: True), detector)
    revision = Processor(
        adapter, lambda text: [Span(0, 5, "health", "presidio")]
    ).ingest(doc)
    assert calls == ["body_excerpt", "summary_statement"]
    assert len(revision.segments) == 1
    assert (
        T.render(revision.segments, revision.segments[0], 2) == "[hidden] the copies."
    )


def test_overlap_and_masking(monkeypatch):
    s = Source("body_excerpt", "🔒 1234", "a")
    row = [{"quote": s.text, "source": 0}]
    monkeypatch.setattr("candidates.joint", lambda q, s: (row, row))
    adapter = Adapter(SimpleNamespace(fits=lambda s: True), fake_boundary(hit()))
    r = Processor(adapter, lambda text: [Span(0, 6, "finance", "presidio")]).ingest(
        Document((s,), ())
    )
    assert len(r.segments) == 1 and r.segments[0].text == "🔒 ████"
    assert len(r.segments[0].spans) == 2
    assert T.render(r.segments, r.segments[0], 2) is None
    assert T.render(r.segments, r.segments[0], 3) == "🔒 [hidden]"


def test_exposure_and_suppression_are_separate():
    from dataclasses import asdict

    from mail.processing import Evidence, Revision, Segment

    from score import quantify

    c = next(cases("test"))
    doc = parse(c["mime"].encode())
    phrase = c["key"][0][1]
    source = doc.sources[1]
    scan = {
        "sources": [asdict(s) for s in doc.sources],
        "spans": [[], []],
        "blocked": [],
    }
    row = {
        "id": c["id"],
        "status": "failed",
        "conflict": False,
        "scans": [scan],
        "views": [],
        "gold": labels(c, doc.sources),
    }
    fail, _ = quantify(row)
    assert (
        fail["failed"] == 1
        and fail["under"] == 1
        and fail["leak"] == 0
        and fail["key_hit"] == 0
    )
    seg = Segment("body_excerpt", phrase, (), source.locator, 0, len(phrase))
    summary = Segment(
        "summary_statement", phrase, evidence=(Evidence(0, 0, len(phrase)),)
    )
    row.update(
        status="complete",
        revision=asdict(Revision((seg, summary))),
        views=[[i, t, phrase] for i in (0, 1) for t in range(4)],
        opened={
            str(t): {
                "excerpts": [phrase],
                "summaries": [phrase],
                "subject": None,
                "sender": None,
                "sent_at": None,
            }
            for t in range(4)
        },
    )
    row["scans"].append({"sources": [{"text": phrase}]})
    result, cat = quantify(row)
    assert (
        result["leak"]
        == result["full_leak"]
        == result["summary_leak"]
        == cat["health"]["miss"]
        == 1
    )
    assert result["tier2"] == 1 and result["tier3"] == 0
    row["views"][0][2] = "altered"
    with pytest.raises(AssertionError):
        quantify(row)


def test_no_clearing_by_empty_encoder(monkeypatch):
    s = Source("body_excerpt", "Passcode 882233", "a")
    item = [{"quote": s.text, "source": 0}]
    monkeypatch.setattr("candidates.joint", lambda q, s: (item, item))
    adapter = Adapter(
        SimpleNamespace(fits=lambda s: True), fake_boundary({"never": []})
    )
    revision = Processor(adapter, lambda text: [Span(0, 8, "name", "presidio")]).ingest(
        Document((s,), ())
    )
    assert len(revision.segments) == 1
    passage = revision.segments[0]
    assert passage.text == "█" * len(s.text)
    assert {span.detector for span in passage.spans} == {"presidio", "rule"}


def test_matching_does_not_double_count():
    from spans import metrics

    scores = next(
        metrics(
            [
                (
                    [(0, 5, "health"), (2, 4, "meeting_time")],
                    [(0, 4, "health"), (0, 5, "health"), (2, 4, "name")],
                )
            ]
        )
    )
    assert scores["exact"] == 1 and scores["misclassified"] == 1
    assert scores["spurious"] == 1 and scores["partial"] == 0
    assert scores["strict_recall"] == 0.5


def test_nervaluate_controls():
    pytest.importorskip("nervaluate")
    from spans import validate

    validate()
