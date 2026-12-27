"""Carry source identity through summary rechecks, including repeated text."""

from mail.policy import SUMMARY
from mail.processing.pipeline import PASSAGE_KINDS, _complete, _record, locate
from mail.processing.records import Source
from run import Probe
from score import segment, verify_open
from spans import item


class Recorder(Probe):
    def process(self, raw):
        self.answers = []
        return super().process(raw)

    def _analyse(self, document):
        # Only the last analysis supplies the revision on an attachment fallback.
        self.scans = []
        return super()._analyse(document)

    def _ask(self, task, sources):
        record = {"task": task, "sources": [x.locator for x in sources], "answer": None}
        self.answers.append(record)
        record["answer"] = super()._ask(task, sources)
        return record["answer"]


def links(row, src, segs):
    # Reconcile scan order before the summary detector can veto a statement.
    q = next(x for x in reversed(row["answers"]) if x["task"] == "summary")
    table = {s["locator"]: i for i, s in enumerate(src)}
    seen = set()
    for x in q["answer"][:3]:
        loc = q["sources"][x["source"]]
        i = table[loc]
        s = Source(**src[i])
        text = x["quote"]
        bounds = locate(s.text, text)
        if (
            not bounds
            or not _complete(s.text, *bounds)
            or s.kind not in PASSAGE_KINDS
            or (_record(s) and bounds != (0, len(s.text)))
        ):
            continue
        a, b = bounds
        options = [
            (j, a - z.source_start, b - z.source_start)
            for j, z in enumerate(segs)
            if z.source_locator == loc and z.source_start <= a and z.source_end >= b
        ]
        if len(options) != 1 or options[0] in seen:
            continue
        k, start, end = options[0]
        if segs[k].text[start:end] != text:
            continue
        seen.add(options[0])
        yield {"source": i, "locator": loc, "start": a, "end": b}, options[0]


def documents(row, c):
    src = c["sources"]
    scans = row["scans"]
    segs = [segment(z) for z in row.get("revision", {}).get("segments", [])]
    if row["status"] == "complete":
        verify_open(row, segs)
    else:
        assert not row["views"]
    assert len(scans) <= 2
    paths = list(links(row, src, segs)) if len(scans) == 2 else []
    assert len(paths) == (len(scans[1]["sources"]) if len(scans) == 2 else 0)
    matched = set()
    for j, stage in enumerate(("source", "summary")):
        scan = scans[j] if j < len(scans) else None
        if not scan and j:
            yield {
                "stage": stage,
                "index": None,
                "text": None,
                "scanned": False,
                "blocked": None,
                "predicted": [],
                "evidence": None,
                "published": [],
                "retained": False,
            }
            continue
        for i, v in enumerate(scan["sources"] if scan else src):
            text = v["text"]
            if j:
                e, link = paths[i]
                assert src[e["source"]]["text"][e["start"] : e["end"]] == text
                ordinals = [
                    k
                    for k, z in enumerate(segs)
                    if z.kind == SUMMARY
                    and len(z.evidence) == 1
                    and (z.evidence[0].segment, z.evidence[0].start, z.evidence[0].end)
                    == link
                ]
                assert len(ordinals) <= 1 and all(
                    segs[k].text == text for k in ordinals
                )
            else:
                assert v == src[i]
                e = None
                ordinals = [
                    k for k, z in enumerate(segs) if z.source_locator == v["locator"]
                ]
            matched.update(ordinals)
            checked = bool(scan) and (j == 1 or i not in row.get("omitted_sources", []))
            hits = (
                [
                    item(
                        text,
                        x["start"],
                        x["end"],
                        x["category"],
                        row["arm"] if x["detector"] == "qwen" else x["detector"],
                    )
                    for x in scan["spans"][i]
                ]
                if checked
                else []
            )
            yield {
                "stage": stage,
                "index": i,
                "text": text,
                "kind": v["kind"],
                "locator": v["locator"],
                "scanned": checked,
                "blocked": i in scan["blocked"] if checked else None,
                "predicted": hits,
                "evidence": e,
                "retained": bool(ordinals),
                "published": [
                    dict(
                        ordinal=k,
                        **row["revision"]["segments"][k],
                        views={str(t): s for n, t, s in row["views"] if n == k},
                    )
                    for k in ordinals
                ],
            }
    assert matched == set(range(len(segs)))
