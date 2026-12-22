"""Select, classify and summarise an immutable set of cleaned sources."""

import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from .local import CATEGORIES, PASSAGE_KINDS, Presidio, Qwen
from .records import (
    Document,
    Evidence,
    ProcessingError,
    Revision,
    Segment,
    SetupError,
    Source,
    Span,
)

# Apply conservative guards to the complete input before slicing selected text.
# In particular a quote can omit the label immediately preceding a secret.
_GUARDS = {
    "never": (
        r"\b(?:https?|ftp)://[^\s<>\"']+|\bwww\.[^\s<>]+",
        (
            r"\b(?:password|passphrase|passcode|pin|otp|secret|token|bearer|api[ _-]?key|"
            r"(?:access|verification|recovery|security|one[ -]time|login|authentication|backup|reset|sign[ -]?in) "
            r"(?:code|key|password|number|link)s?|(?:bank )?account (?:number|no\.?|#)|iban)\b[^\n]*(?:\n\s*\S+)?"
        ),
        r"\b(?:\d[ -]?){12,19}\b|\b[A-Z]{2}\d{2}(?:[ \-]?[a-z0-9]){11,30}\b",
        r"\b\d{4,8}\b(?=.{0,35}(?:code|password|pin|otp)\b)",
        r"\b(?:code|account|acct|a/c)\s*(?:is|:|=|#)?\s*[\d -]{4,}\b",
        r"\b(?:sk[-_]|gh[pousr]_|eyJ)[a-zA-Z0-9._-]{12,}|[a-z0-9_+/=-]{32,}",
    ),
    "email": (r"[^\s<>@]+@[^\s<>@]+",),
    "phone": (r"(?<!\w)\+?\d(?:[ ().-]*\d){9,14}(?!\w)",),
    "course_code": (r"\b[A-Z]{2,8}[- ]?\d{3,6}[A-Z]?\b",),
    "meeting_time": (
        r"\b\d{1,2}(?::\d{2}(?:\s*[ap]m)?|\s*[ap]m)\b",
        r"\b\d{4}-\d\d-\d\d\b",
    ),
    "deadline": (r"\b(?:deadline|due|submit by)\b[^.\n]*",),
    "student_id": (r"\b(?:student (?:id|number)\W*\w+|s\d{7,9})\b",),
    "employee_id": (r"\b(?:employee|staff) (?:id|number)\W*\w+\b",),
}
# Sensitive context restricts the entire line, including apparently routine
# times, names and places. Keep these annotations independent of entity spans.
_LINE_GUARDS = {
    "private_meeting": r"private meeting|confidential meeting|one[ -]to[ -]one",
    "application_status": r"application (?:has|was|status|approved|rejected|is)",
    "health": r"hospital|health|medic\w*|clinic\w*|surgery|treatment|diagnos\w*|dentist|doctor|prescription|therapy|patient|GP",
    "finance": r"balance|invoice|salary|payment|mortgage|loan|financial|pension",
    "home_address": r"home address|residential address|address|\d+ [\w ]{1,40} (?:st|street|avenue|lane|road|rd|drive)",
    "birth_date": r"date of birth|born|dob|birth\s*date|birthday",
    "government_id": r"passport|driving licen[cs]e|social security|national insurance|government id",
    "legal": r"court|lawyer|legal|solicitor|lawsuit",
    "disciplinary": r"disciplinary|misconduct|discipline",
}


def rules(source: Source):
    text = source.text
    if source.kind == "sender":
        yield Span(0, len(text), "email" if "@" in text else "name", "metadata")
    if source.kind == "sent_at":
        yield Span(0, len(text), "meeting_time", "metadata")
    event = source.kind == "attachment_excerpt" and "/event/" in source.locator
    if event:
        if re.search(
            r"^CLASS:(?:PRIVATE|CONFIDENTIAL)$", text, re.MULTILINE | re.IGNORECASE
        ):
            yield Span(0, len(text), "private_meeting", "context_rule")
        for entry in re.finditer(
            r"^(DTSTAMP|DTSTART|DTEND|RECURRENCE-ID|LAST-MODIFIED|DURATION|RRULE|UID|LOCATION)[:;].+$",
            text,
            re.MULTILINE,
        ):
            category = (
                "private_meeting" if entry[1] in {"UID", "LOCATION"} else "meeting_time"
            )
            yield Span(*entry.span(), category, "rule")
    for category, patterns in _GUARDS.items():
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                yield Span(*match.span(), category, "rule")
    for line in re.finditer(r"[^\n]+", text):
        for category, pattern in _LINE_GUARDS.items():
            if re.search(r"\b(?:" + pattern + r")\b", line[0], re.IGNORECASE):
                bounds = (0, len(text)) if event else line.span()
                yield Span(*bounds, category, "context_rule")


def locate(text: str, quote: str) -> tuple[int, int] | None:
    if not isinstance(quote, str) or not quote.strip():
        return None
    start = text.find(quote)
    if start < 0 or text.find(quote, start + 1) >= 0:
        return None
    return start, start + len(quote)


def _aliases(sources, annotations, uncertain):
    """Keep flags on every rendition of a passage."""
    # Exact replicas share the same Unicode coordinates. Preserve provenance
    # from every detector, including warnings on an unselected alternative.
    labels = {}
    blocked = {sources[i].text for i in uncertain}
    for source, spans in zip(sources, annotations, strict=True):
        labels.setdefault(source.text, {}).update(dict.fromkeys(spans))
    bodies = {s.text for s in sources if s.kind == "body_excerpt"}
    if blocked & bodies:
        blocked.update(bodies)
    if len(bodies) > 1 and not blocked & bodies:
        # Only transfer a restriction by a literal match, never via an
        # inferred offset. Different wording can hide a complete secret
        # behind a different label. Suppress the alternative in that case.
        facts = [(text, span) for text in sorted(bodies) for span in labels[text]]
        for original, span in facts:
            phrase = original[span.start : span.end]
            if not phrase.strip():
                continue
            for text in bodies - {original} - blocked:
                found = False
                for match in re.finditer(re.escape(phrase), text, re.IGNORECASE):
                    found = True
                    labels[text][Span(*match.span(), span.category, span.detector)] = (
                        None
                    )
                    if len(labels[text]) > 2048:
                        blocked.add(text)
                        break
                if not found and span.category == "never":
                    blocked.add(text)
    return (
        [tuple(labels[s.text]) for s in sources],
        {i for i, s in enumerate(sources) if s.text in blocked},
    )


def _record(source):
    # A spreadsheet cell needs its headings and an event time needs
    # cancellation and update status, even if only a value was selected.
    return source.kind == "attachment_excerpt" and (
        "/event/" in source.locator or "/row/" in source.locator
    )


def _slice(source, start, end, annotations):
    text = list(source.text[start:end])
    spans = []
    for span in annotations:
        a, b = max(start, span.start) - start, min(end, span.end) - start
        if a < b:
            spans.append(Span(a, b, span.category, span.detector))
            if span.category == "never":
                text[a:b] = "█" * (b - a)
    return Segment(
        source.kind,
        "".join(text),
        tuple(spans),
        source.locator,
        start,
        end,
        source.attachment,
    )


def _complete(text, start, end):
    # Allow complete units only. In particular "approved" cannot be extracted
    # as a summary of "not approved".
    return (
        start == 0
        or text[start - 1] == "\n"
        or text[:start].rstrip().endswith((".", "!", "?"))
    ) and (
        end == len(text)
        or text[end] == "\n"
        or (text[end].isspace() and text[end - 1] in ".!?")
    )


class Processor:
    def __init__(self, qwen: Callable, presidio: Callable):
        self.qwen = qwen
        self.presidio = presidio

    @classmethod
    def check(cls, models: Path) -> None:
        """Use the same verified runtime startup as the background worker."""
        cls.load(models)

    @classmethod
    def load(cls, models: Path):
        from .assets import check_assets

        check_assets(models, verify=True)
        try:
            # Release spaCy's temporary weight buffers before mapping the GGUF.
            presidio = Presidio(models)
            return cls(Qwen(models), presidio)
        except Exception:  # noqa: BLE001 - sanitize native runtime errors
            raise SetupError(
                "Local inference runtime incompatible. Check Mail worker setup"
            ) from None

    def process(self, raw: bytes) -> Revision:
        from .parse import isolated_parse

        try:
            return self.ingest(isolated_parse(raw))
        except ProcessingError:
            raise
        except Exception:  # noqa: BLE001 - keep provider input out of exception text
            raise ProcessingError("processing_failed") from None

    def _ask(self, task, sources):
        found = self.qwen(task, sources)
        if not isinstance(found, list) or len(found) > 128:
            raise ProcessingError("invalid_model_output")
        for item in found:
            if (
                not isinstance(item, dict)
                or type(item.get("source")) is not int
                or item["source"] not in range(len(sources))
                or not isinstance(item.get("quote"), str)
            ):
                raise ProcessingError("invalid_model_output")
        return found

    def _scan(self, sources):
        annotations, uncertain = [], set()
        for i, source in enumerate(sources):
            spans = [*rules(source), *self.presidio(source.text)]
            if any(
                s.category not in CATEGORIES
                or not 0 <= s.start < s.end <= len(source.text)
                for s in spans
            ):
                uncertain.add(i)
            annotations.append(spans)
        for item in self._ask("sensitivity", sources):
            index = item["source"]
            bounds = locate(sources[index].text, item["quote"])
            if not bounds:
                # A mislabeled source must not clear the true source.
                uncertain.add(index)
                matches = {i for i, s in enumerate(sources) if item["quote"] in s.text}
                uncertain.update(matches or range(len(sources)))
            elif item.get("category") not in CATEGORIES:
                uncertain.add(index)
            else:
                annotations[index].append(Span(*bounds, item["category"], "qwen"))
        return _aliases(sources, annotations, uncertain)

    def _fit(self, document: Document, *, body_only=False) -> Document:
        # Keep complete sources only. Never classify or summarise a truncation.
        fits = getattr(self.qwen, "fits", lambda _: True)
        if not body_only and fits(document.sources):
            return document
        sources = []
        attachments = list(document.attachments)
        for source in document.sources:
            if source.attachment is None and fits([*sources, source]):
                sources.append(source)
        for i, attachment in enumerate(attachments):
            group = [s for s in document.sources if s.attachment == i]
            if not group:
                continue
            if body_only or not fits([*sources, *group]):
                attachments[i] = replace(
                    attachment,
                    parse_status="skipped",
                    error_code="model_output_limit"
                    if body_only
                    else "model_input_limit",
                )
            else:
                sources.extend(group)
        if not sources:
            raise ProcessingError("model_input_limit")
        return Document(tuple(sources), tuple(attachments), True, document.conflict)

    def ingest(self, document: Document) -> Revision:
        document = self._fit(document)
        try:
            return self._analyse(document)
        except ProcessingError as exc:
            if str(exc) != "model_output_limit" or not document.attachments:
                raise
            return self._analyse(self._fit(document, body_only=True))

    def _analyse(self, document):
        sources = document.sources
        selected = self._ask("select", sources)
        annotations, uncertain = self._scan(sources)
        partial = document.partial or bool(uncertain) or document.conflict
        ranges = set()
        for i, s in enumerate(sources):
            if s.kind in {"subject", "sender", "sent_at"}:
                ranges.add((i, 0, len(s.text)))
        for selection in selected:
            i = selection["source"]
            loc = locate(sources[i].text, selection["quote"])
            if loc is None or sources[i].kind not in PASSAGE_KINDS:
                partial = True
            elif sources[i].kind == "subject" or _record(sources[i]):
                # Retain one full subject for metadata and evidence, even if
                # the selection is a shorter, uniquely grounded quote.
                ranges.add((i, 0, len(sources[i].text)))
            else:
                ranges.add((i, *loc))
        retained, segments = [], []
        for i, start, end in sorted(ranges):
            if i not in uncertain:
                segments.append(_slice(sources[i], start, end, annotations[i]))
                retained.append((i, start, end))
        if not segments:
            raise ProcessingError("no_reliable_passages")

        # One summary for the complete message. A missing component or
        # conflicting alternative makes cross-source conclusions unsafe.
        summary_partial = document.partial or document.conflict
        if not summary_partial:
            try:
                summary, summary_partial = self._summary(sources, retained, segments)
                segments.extend(summary)
            except Exception:  # noqa: BLE001 - a failed summary cannot impair source coverage
                summary_partial = True
        return Revision(tuple(segments), document.attachments, partial, summary_partial)

    def _summary(self, sources, retained, segments):
        statements, evidence = [], []
        incomplete = False
        for item in self._ask("summary", sources)[:3]:
            i = item["source"]
            text = sources[i].text
            loc = locate(text, item["quote"])
            if (
                not loc
                or not _complete(text, *loc)
                or sources[i].kind not in PASSAGE_KINDS
                or (_record(sources[i]) and loc != (0, len(text)))
            ):
                incomplete = True
                continue
            start, end = loc
            links = [
                Evidence(j, start - a, end - a)
                for j, (index, a, b) in enumerate(retained)
                if index == i and a <= start and end <= b
            ]
            # Retain only exact, uniquely grounded evidence. A secret already
            # masked in the passage must never reappear through a summary.
            if (
                len(links) != 1
                or segments[links[0].segment].text[links[0].start : links[0].end]
                != item["quote"]
            ):
                incomplete = True
                continue
            if links[0] not in evidence:
                statements.append(
                    Source("summary_statement", item["quote"], "generated")
                )
                evidence.append(links[0])
        if not statements:
            return [], incomplete
        annotations, uncertain = self._scan(tuple(statements))
        result = []
        for i, statement in enumerate(statements):
            if i not in uncertain and not any(
                s.category == "never" for s in annotations[i]
            ):
                result.append(
                    Segment(
                        statement.kind,
                        statement.text,
                        tuple(annotations[i]),
                        evidence=(evidence[i],),
                    )
                )
        return result, incomplete or bool(uncertain)
