"""Synthetic parser, model-boundary and fail-closed publication checks."""

import io
from email.message import EmailMessage
from zipfile import ZipFile

import pytest
from mail.processing import MAX_MIME, ProcessingError, Processor, SetupError, Span
from mail.processing.assets import cpu_threads
from mail.processing.attachments import DOCX, XLSX, extract, visible_html
from mail.processing.parse import isolated_parse, parse
from mail.processing.pipeline import locate
from mail.processing.records import Document, Evidence, Source
from reportlab.pdfgen.canvas import Canvas


def test_bounded_inference_thread_setting(monkeypatch):
    monkeypatch.delenv("MAIL_CPU_THREADS", raising=False)
    assert cpu_threads() == 2
    monkeypatch.setenv("MAIL_CPU_THREADS", "4")
    assert cpu_threads() == 4
    for invalid in ("0", "17", "many"):
        monkeypatch.setenv("MAIL_CPU_THREADS", invalid)
        with pytest.raises(SetupError):
            cpu_threads()


def office(mime: str, entries: dict[str, str]) -> bytes:
    content = io.BytesIO()
    with ZipFile(content, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            f'<Types><Override ContentType="{mime}.main+xml"/></Types>',
        )
        for path, xml in entries.items():
            archive.writestr(path, xml)
    return content.getvalue()


def spreadsheet(cell: str = "<v>84</v>") -> bytes:
    return office(
        XLSX,
        {
            "xl/workbook.xml": '<workbook xmlns:r="rel"><sheets><sheet name="Marks" r:id="s1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="s1" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl/sharedStrings.xml": "<sst><si><t>Exam</t></si><si><t>Score</t></si></sst>",
            "xl/worksheets/sheet1.xml": f"""
            <worksheet><sheetData>
            <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
            <row r="2"><c r="A2" t="inlineStr"><is><t>Maths</t></is></c><c r="B2">{cell}</c></row>
            </sheetData></worksheet>""",
        },
    )


def pdf(*, scanned=False):
    data = io.BytesIO()
    canvas = Canvas(data, pagesize=(600, 800))
    if not scanned:
        for x, y, text in (
            (400, 700, "Right one"),
            (100, 700, "Left one"),
            (400, 600, "Right two"),
            (100, 600, "Left two"),
        ):
            canvas.drawString(x, y, text)
        canvas.showPage()
    canvas.rect(10, 10, 100, 100)
    canvas.showPage()
    canvas.save()
    return data.getvalue()


def attach(msg: EmailMessage, data: bytes, mime: str, filename: str):
    main, sub = mime.split("/")
    msg.add_attachment(data, maintype=main, subtype=sub, filename=filename)


def test_formats_and_order():
    message = EmailMessage()
    message.set_content("Please read the material.")
    attach(message, b"# Intro\nLine 1\nLine 2", "text/markdown", "a.md")
    attach(message, b"First\r\nSecond", "text/plain", "b.txt")
    attach(message, b"<h1>Section</h1><p>One</p><p>Two</p>", "text/html", "c.htm")
    attach(message, b"Language,Version\nPython,3.12\nGo,1.22\n", "text/csv", "d.csv")
    attach(
        message,
        office(
            DOCX,
            {
                "word/document.xml": """
      <w:document xmlns:w="w"><w:body>
      <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>List</w:t></w:r></w:p>
      <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Book</w:t></w:r></w:p></w:tc>
      <w:tc><w:p><w:r><w:t>Title</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
      </w:body></w:document>"""
            },
        ),
        DOCX,
        "e.docx",
    )
    attach(message, spreadsheet(), XLSX, "f.xlsx")
    attach(
        message,
        b"""BEGIN:VCALENDAR
VERSION:2.0
METHOD:CANCEL
BEGIN:VEVENT
UID:room1
DTSTAMP:20260501T090000Z
DTSTART;TZID=Europe/London:20260515T100000
DTEND;TZID=Europe/London:20260515T110000
SEQUENCE:2
STATUS:CANCELLED
SUMMARY:Class
END:VEVENT
END:VCALENDAR""",
        "text/calendar",
        "g.ics",
    )
    attach(message, pdf(), "application/pdf", "h.pdf")
    document = isolated_parse(message.as_bytes())
    assert [a.parse_status for a in document.attachments] == ["complete"] * 7 + [
        "partial"
    ]
    assert (
        document.partial
        and document.attachments[-1].error_code == "unprocessed_pages_2"
    )
    _, md, txt, html, csv2, csv3, doc, xls, event, page = document.sources
    assert md.text == "# Intro\nLine 1\nLine 2"
    assert txt.text == "First\nSecond"
    assert html.text == "Section\nOne\nTwo"
    assert csv2.text == "Language: Python | Version: 3.12"
    assert csv3.locator.endswith("row/3")
    assert doc.text == "# List\nBook | Title"
    assert (
        xls.locator.endswith("sheet/1/row/2")
        and xls.text == "Marks | Exam: Maths | Score: 84"
    )
    for value in (
        "STATUS:CANCELLED",
        "UID:room1",
        "SEQUENCE:2",
        "METHOD:CANCEL",
        "DTSTART;TZID=Europe/London:20260515T100000",
        "DTEND;TZID=Europe/London:20260515T110000",
    ):
        assert value in event.text
    assert page.locator.endswith("page/1") and page.attachment == 7
    assert page.text == "Left one\nLeft two\nRight one\nRight two"


def test_skipped_and_failed_parts_leave_valid_body():
    message = EmailMessage()
    message.set_content("Independent text.")
    attach(message, pdf(scanned=True), "application/pdf", "scan.pdf")
    attach(message, b"not a PDF", "text/html", "suspicious.pdf")
    attach(message, b"PK\x03\x04", "application/zip", "data.zip")
    attach(message, spreadsheet("<f>WEBSERVICE()</f>"), XLSX, "formulas.xlsx")
    attach(message, b"\x00\x01\x02", "text/plain", "data.txt")
    msg = parse(message.as_bytes())
    assert [a.parse_status for a in msg.attachments] == [
        "failed",
        "failed",
        "skipped",
        "failed",
        "failed",
    ]
    assert msg.attachments[0].error_code == "unprocessed_pages_1"
    assert msg.attachments[1].error_code == "type_mismatch"
    assert [s.text for s in msg.sources] == ["Independent text."]
    revision = Processor(verbatim, no_entities).ingest(msg)
    assert revision.partial and [s.text for s in revision.segments] == [
        "Independent text."
    ]


def test_zip_and_xml_safety():
    bad_xml = """<!DOCTYPE test [ <!ENTITY ex SYSTEM 'file:///etc/hostname'> ]>
                 <doc><body><p><t>&ex;</t></p></body></doc>"""
    for archive in (
        office(DOCX, {"word/document.xml": bad_xml}),
        office(DOCX, {"word/document.xml": "<doc/>", "word/vbaProject.bin": "ignore"}),
        office(
            DOCX, {"word/document.xml": "<doc/>", **{str(i): "" for i in range(512)}}
        ),
    ):
        with pytest.raises(ValueError):
            extract(archive, DOCX, None)


def test_html_alternatives_are_independent_and_headers_excluded(monkeypatch):
    def offline(*args):
        pytest.fail("HTML tried network access")

    monkeypatch.setattr("socket.socket", offline)
    message = EmailMessage()
    message["From"] = "Lex Example <lex@example.org>"
    message["Subject"] = "Meeting"
    message["Date"] = "Thu, 28 May 2026 10:15:00 +0100"
    message["Received"] = "internal-route"
    message["Authentication-Results"] = "internal-auth"
    message.set_content("Meeting at 10.")
    html = """<script>ignore()</script><img src="https://example.org/tracker">
    <span hidden>hidden</span><div style="display: none">unseen</div>
    <p>Meeting at <a href="https://example.org/join">11.</a></p>"""
    assert visible_html(html) == "Meeting at 11."
    message.add_alternative(html, subtype="html")
    document = parse(message.as_bytes())
    assert document.conflict
    assert "internal" not in repr(document)
    assert document.sources[2].text == "2026-05-28T09:15:00Z"
    assert "text/plain" in document.sources[3].locator
    assert "text/html" in document.sources[4].locator
    revision = Processor(verbatim, no_entities).ingest(document)
    assert revision.partial and len(revision.segments) == 5
    assert revision.segments[1].spans and revision.segments[2].spans
    assert all(s.kind != "summary_statement" for s in revision.segments)


def verbatim(task, sources):
    if task == "sensitivity":
        return []
    return [
        {"source": i, "quote": source.text}
        for i, source in enumerate(sources)
        if source.kind.endswith("_excerpt")
    ]


def no_entities(text):
    return []


def single(text):
    return Document((Source("body_excerpt", text, "mime/1/text/plain"),), ())


def test_interview_date_only_in_subject_supports_summary():
    from mail.policy import DEFAULT, Taxonomy

    subject = "Interview moved to 14 July"
    document = parse(
        f"Subject: {subject}\r\n\r\nPlease confirm you can attend.".encode()
    )
    scans = []

    def qwen(task, sources):
        if task == "sensitivity":
            scans.append([s.kind for s in sources])
            if sources[0].kind == "subject":
                return [{"source": 0, "quote": "14 July", "category": "meeting_time"}]
            return []
        return [{"source": 0, "quote": subject}]

    revision = Processor(qwen, no_entities).ingest(document)
    header, statement = revision.segments
    assert not revision.partial and not revision.summary_partial
    assert header.kind == "subject" and header.text == subject
    assert statement.kind == "summary_statement" and statement.text == subject
    assert statement.evidence == (Evidence(0, 0, len(subject)),)
    assert scans == [["subject", "body_excerpt"], ["summary_statement"]]
    policy = Taxonomy.load(DEFAULT)
    assert policy.render(revision.segments, statement, 0) is None
    assert policy.render(revision.segments, statement, 3) == subject


def test_body_quote_claiming_subject_is_rejected_without_reassignment():
    document = parse(b"Subject: Interview update\r\n\r\nPlease confirm attendance.")

    def qwen(task, sources):
        if task == "sensitivity":
            return []
        return [{"source": 0, "quote": "Please confirm attendance."}]

    revision = Processor(qwen, no_entities).ingest(document)
    assert revision.partial and revision.summary_partial
    assert [(s.kind, s.text) for s in revision.segments] == [
        ("subject", "Interview update")
    ]


def test_exact_unicode_offsets_and_inherited_context():
    document = single("☀️ Intro. Visit clinic at 11am.")
    calls = []

    def qwen(task, sources):
        calls.append((task, sources))
        if task == "sensitivity":
            if sources[0].kind == "summary_statement":
                return [{"source": 0, "quote": "Visit", "category": "private_meeting"}]
            return [{"source": 0, "quote": "Visit clinic", "category": "health"}]
        return [{"source": 0, "quote": "Visit clinic at 11am."}]

    def entities(text):
        i = text.index("11am")
        return [Span(i, i + 4, "meeting_time", "presidio")]

    revision = Processor(qwen, entities).ingest(document)
    excerpt, statement = revision.segments
    assert not revision.partial
    assert excerpt.source_start == len("☀️ Intro. ")
    assert excerpt.source_end == len(document.sources[0].text)
    assert Span(0, 12, "health", "qwen") in excerpt.spans
    assert Span(16, 20, "meeting_time", "presidio") in excerpt.spans
    assert statement.source_start is None
    assert statement.evidence == (Evidence(0, 0, len(excerpt.text)),)
    assert Span(0, 5, "private_meeting", "qwen") in statement.spans
    assert [task for task, _ in calls] == [
        "select",
        "sensitivity",
        "summary",
        "sensitivity",
    ]
    assert all(s is document.sources for _, s in calls[:3])


def test_ambiguous_or_unreliable_results_fail_closed():
    assert locate("aaa", "aa") is None
    assert locate("Hi Hi", "Hi") is None
    assert locate("Hi", "HI") is None
    for classification in (
        {"source": 0, "category": "name", "quote": "Lex"},
        {"source": 0, "category": "made_up", "quote": "Lex and Lex"},
        {"source": 0, "category": "name", "quote": "absent"},
    ):

        def qwen(task, sources, classification=classification):
            return (
                [classification] if task == "sensitivity" else verbatim(task, sources)
            )

        with pytest.raises(ProcessingError):
            Processor(qwen, no_entities).ingest(single("Lex and Lex"))

    def unsupported(task, sources):
        if task == "summary":
            return [
                {"source": 0, "quote": "approved."},
                {"source": 0, "quote": "Definitely approved."},
            ]
        return verbatim(task, sources)

    revision = Processor(unsupported, no_entities).ingest(
        single("Application not approved.")
    )
    assert (
        not revision.partial
        and revision.summary_partial
        and len(revision.segments) == 1
    )


def test_never_masked_even_when_selection_drops_context():
    # Synthetic fragments, no credentials.
    marker = "example-only"

    def terse(task, sources):
        if task == "sensitivity":
            return []
        return [{"source": 0, "quote": marker}]

    revision = Processor(terse, no_entities).ingest(
        single("Verification code: " + marker)
    )
    assert marker not in repr(revision)
    assert revision.segments[0].text == "█" * len(marker)
    for line in (
        "Recovery code: ",
        "Bank account number: ",
        "https://example.org/",
        "Password: ",
        "API key: ",
    ):
        revision = Processor(verbatim, no_entities).ingest(single(line + marker))
        assert marker not in repr(revision)


def test_activation_and_limits(tmp_path, caplog):
    with pytest.raises(SetupError):
        Processor.load(tmp_path)
    with pytest.raises(ProcessingError):
        Processor(verbatim, no_entities).process(b"x" * (MAX_MIME + 1))

    def faulty(task, sources):
        raise ValueError(sources[0].text)

    with pytest.raises(ProcessingError) as exc:
        Processor(faulty, no_entities).process(b"Subject: unreachable\r\n\r\nBody text")
    assert "unreachable" not in str(exc.value) + caplog.text


@pytest.mark.parametrize("failure", ["tokens", "characters", "timeout", "generation"])
def test_unbounded_attachment_does_not_displace_body(failure, monkeypatch):
    message = EmailMessage()
    message.set_content("Keep this whole message.")
    attach(
        message,
        b"?" * (20000 if failure == "characters" else 200),
        "text/plain",
        "large.txt",
    )

    class Model:
        def fits(self, sources):
            return failure != "tokens" or sum(len(s.text) for s in sources) < 150

        def __call__(self, task, sources):
            if failure == "generation" and len(sources) > 1:
                raise ProcessingError("model_output_limit")
            return verbatim(task, sources)

    if failure == "timeout":
        import subprocess

        run = subprocess.run

        def timeout_once(args, **kwargs):
            if "--body-only" not in args:
                raise subprocess.TimeoutExpired("child", 20)
            return run(args, **kwargs)

        monkeypatch.setattr("subprocess.run", timeout_once)
    revision = Processor(Model(), no_entities).process(message.as_bytes())
    assert revision.partial
    assert revision.attachments[0].parse_status == "skipped"
    assert [s.text for s in revision.segments] == ["Keep this whole message."]


@pytest.mark.parametrize(
    "variant",
    [
        "Use Lilac at reception.",
        "Use LILAC at a different desk.",
        "Use lilac at reception.",
    ],
)
def test_mime_alternatives_cannot_clear_a_flag(variant):
    message = EmailMessage()
    message.set_content("Use Lilac at reception.")
    message.add_alternative(f"<div>{variant}</div>", subtype="html")

    def mark_one(task, sources):
        if task == "sensitivity":
            return [{"source": 0, "quote": "Lilac", "category": "never"}]
        return verbatim(task, sources)

    revision = Processor(mark_one, no_entities).ingest(parse(message.as_bytes()))
    assert len(revision.segments) == 2
    for segment in revision.segments:
        assert "lilac" not in segment.text.lower()
        assert Span(4, 9, "never", "qwen") in segment.spans


def test_unresolved_secrets_or_uncertainty_withhold_alternatives():
    message = EmailMessage()
    message["Subject"] = "Reception"
    message.set_content("Use Lilac at reception.")
    message.add_alternative(
        "<div>At the reception desk, use Li lac.</div>", subtype="html"
    )

    def mark_one(task, sources):
        if task == "sensitivity":
            return [{"source": 1, "quote": "Lilac", "category": "never"}]
        return verbatim(task, sources)

    revision = Processor(mark_one, no_entities).ingest(parse(message.as_bytes()))
    assert revision.partial
    assert [s.text for s in revision.segments] == [
        "Reception",
        "Use █████ at reception.",
    ]

    def uncertain(task, sources):
        if task == "sensitivity":
            return [{"source": 1, "quote": "Lilac", "category": "uncertain"}]
        return verbatim(task, sources)

    revision = Processor(uncertain, no_entities).ingest(parse(message.as_bytes()))
    assert revision.partial and [s.text for s in revision.segments] == ["Reception"]


def test_cancellation_is_preserved_with_event_time():
    def pick_time(task, sources):
        return (
            []
            if task == "sensitivity"
            else [{"source": 0, "quote": "DTSTART:20260603"}]
        )

    text = "UID:class\nCLASS:PRIVATE\nDTSTART:20260603\nSTATUS:CANCELLED"
    document = Document((Source("attachment_excerpt", text, "mime/1/event/1"),), ())
    revision = Processor(pick_time, no_entities).ingest(document)
    assert [s.text for s in revision.segments] == [text]
    assert (
        Span(0, len(text), "private_meeting", "context_rule")
        in revision.segments[0].spans
    )
    assert any(s.category == "meeting_time" for s in revision.segments[0].spans)
    assert revision.summary_partial and not revision.partial


def test_untrusted_body_and_attachment_encodings():
    html = """<style>.hide, #secret {display: none !important}</style>
    <p class='hide'>first</p><div id='secret'>second</div>
    <div style='visibility: hidden'>third</div><span style='opacity:0.7'>visible</span>"""
    assert visible_html(html) == "visible"
    message = EmailMessage()
    message["Subject"] = "Public title"
    message["Content-Transfer-Encoding"] = "unrecognized"
    message.set_payload("encoded-body")
    result = parse(message.as_bytes())
    assert result.partial and [s.text for s in result.sources] == ["Public title"]
