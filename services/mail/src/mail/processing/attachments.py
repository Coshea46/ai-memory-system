"""Local, bounded text extraction. No attachment filenames reach model input."""

import csv
import re
from io import BytesIO, StringIO
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring

MAX_FILE = 5 * 1024 * 1024
MAX_ROWS = 256
MAX_COLUMNS = 128
MAX_TEXT = 16000
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TYPES = {
    "md": "text/markdown",
    "markdown": "text/markdown",
    "txt": "text/plain",
    "csv": "text/csv",
    "htm": "text/html",
    "html": "text/html",
    "ics": "text/calendar",
    "pdf": "application/pdf",
    "docx": DOCX,
    "xlsx": XLSX,
}
# Location within the part and the canonical text in that representation.
Pieces = list[tuple[str, str]]


def decode(data: bytes, charset: str | None) -> str:
    encoding = (charset or "utf-8-sig").lower()
    if encoding not in {
        "us-ascii",
        "ascii",
        "utf8",
        "utf-8",
        "utf-8-sig",
        "utf-16",
        "iso-8859-1",
        "iso-8859-15",
        "windows-1252",
        "cp1252",
    }:
        raise ValueError
    text = data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n").strip()
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f\ufffd]", text) or not text:
        raise ValueError
    return text


def _hidden(style: str) -> bool:
    compact = re.sub(r"\s+", "", style).lower()
    return bool(
        re.search(
            r"(?:^|;)(?:display:none|visibility:(?:hidden|collapse)|opacity:0|font-size:0(?:px|em)?)"
            r"(?:!important)?(?:;|$)",
            compact,
        )
    )


def visible_html(text: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(text, "html.parser")
    selectors = []
    for style in soup.find_all("style"):
        for names, rules in re.findall(r"([^{}]+)\{([^{}]+)\}", style.get_text()):
            if _hidden(rules):
                selectors.extend(s.strip() for s in names.split(","))
    # Handle simple inline stylesheet rules without external resources or a
    # general-purpose CSS engine. Fail closed on unsupported hiding selectors.
    if len(selectors) > 64 or not all(
        re.fullmatch(r"[a-zA-Z0-9.#_ -]{1,100}", selector) for selector in selectors
    ):
        raise ValueError
    for selector in selectors:
        for hidden in soup.select(selector):
            hidden.decompose()
    # Prevent text coalescing across distinct blocks, cells or line breaks.
    for tag in soup.find_all(True):
        if not tag.name:
            continue  # ancestor already discarded
        if (
            tag.name
            in {
                "script",
                "head",
                "style",
                "iframe",
                "object",
                "svg",
                "template",
                "title",
                "noscript",
                "form",
                "audio",
                "video",
                "canvas",
            }
            or tag.has_attr("hidden")
            or tag.get("aria-hidden", "").lower() == "true"
            or _hidden(tag.get("style", ""))
        ):
            tag.decompose()
        elif tag.name in {
            "br",
            "p",
            "div",
            "li",
            "tr",
            "article",
            "section",
            "hr",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "blockquote",
            "pre",
        }:
            tag.insert_before("\n")
            tag.insert_after("\n")
        elif tag.name in {"td", "th"}:
            tag.insert_after("\t")
    return "\n".join(s.strip() for s in soup.get_text().splitlines() if s.strip())


def _rows(rows, sheet="") -> Pieces:
    headings = None
    result = []
    for index, row in rows:
        if index > MAX_ROWS or len(row) > MAX_COLUMNS:
            raise ValueError
        if not any(row):
            continue
        if headings is None:
            headings = [s.strip() for s in row]
            if not all(headings) or len(set(headings)) != len(headings):
                raise ValueError
            continue
        if len(row) > len(headings):
            raise ValueError
        pairs = [f"{name}: {value}" for name, value in zip(headings, row) if value]
        result.append((f"row/{index}", sheet + " | ".join(pairs)))
        if sum(len(line) for _, line in result) > MAX_TEXT:
            raise ValueError
    if not result:
        raise ValueError
    return result


def _paragraph(block):
    content = []
    for node in block.iter():
        if node.tag.endswith("}t"):
            content.append(node.text or "")
        elif node.tag.endswith(("}br", "}cr")):
            content.append("\n")
        elif node.tag.endswith("}tab"):
            content.append("\t")
    return "".join(content)


def _docx(archive: ZipFile) -> Pieces:
    root = fromstring(archive.read("word/document.xml"))
    lines = []
    for block in root.find("{*}body"):
        if block.tag.endswith("}p"):
            style = block.find("./{*}pPr/{*}pStyle")
            heading = ""
            if style is not None:
                value = next(iter(style.attrib.values()), "")
                if re.fullmatch(r"Heading[1-9]", value):
                    heading = "#" * int(value[-1]) + " "
            lines.append(heading + _paragraph(block))
        elif block.tag.endswith("}tbl"):
            for row in block.findall("{*}tr"):
                cells = [
                    " ".join(_paragraph(p) for p in cell.iterfind(".//{*}p"))
                    for cell in row.findall("{*}tc")
                ]
                lines.append(" | ".join(cells))
    return [("document", "\n".join(lines).strip())]


def _xlsx(archive: ZipFile) -> Pieces:
    shared = []
    if "xl/sharedStrings.xml" in archive.namelist():
        root = fromstring(archive.read("xl/sharedStrings.xml"))
        shared = ["".join(t.text or "" for t in s.iterfind(".//{*}t")) for s in root]
    links = fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    paths = {
        r.get("Id"): r.get("Target") for r in links if r.get("TargetMode") != "External"
    }
    workbook = fromstring(archive.read("xl/workbook.xml"))
    pieces = []
    for num, sheet in enumerate(workbook.findall("./{*}sheets/{*}sheet"), 1):
        if num > 16:
            raise ValueError
        rel = next(v for k, v in sheet.attrib.items() if k.endswith("}id"))
        path = paths[rel].removeprefix("/xl/")
        if not re.fullmatch(r"worksheets/sheet[0-9]+\.xml", path):
            raise ValueError
        root = fromstring(archive.read("xl/" + path))
        rows = []
        for row in root.findall("./{*}sheetData/{*}row"):
            fields = []
            for cell in row.findall("{*}c"):
                ref = re.fullmatch(r"([A-Z]{1,3})[0-9]+", cell.get("r"))
                column = 0
                for char in ref[1]:
                    column = column * 26 + ord(char) - 64
                if column > MAX_COLUMNS or column <= len(fields):
                    raise ValueError
                if cell.find("{*}f") is not None:
                    raise ValueError  # never evaluate formulas or trust stale values
                value = cell.findtext("{*}v", "")
                if cell.get("t") == "s":
                    if not value.isdecimal():
                        raise ValueError
                    value = shared[int(value)]
                elif cell.get("t") == "inlineStr":
                    value = "".join(t.text or "" for t in cell.iterfind(".//{*}t"))
                fields += [""] * (column - len(fields) - 1) + [value]
            rows.append((int(row.get("r")), fields))
        if rows:
            for locator, text in _rows(rows, sheet.get("name") + " | "):
                pieces.append((f"sheet/{num}/{locator}", text))
    return pieces


def _office(data: bytes, mime: str) -> Pieces:
    if not data.startswith(b"PK\x03\x04"):
        raise ValueError
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        if (
            len(names) > 512
            or len(set(names)) != len(names)
            or sum(z.file_size for z in archive.infolist()) > 16 * 1024 * 1024
            or any("vbaproject" in path.lower() for path in names)
        ):
            raise ValueError
        types = fromstring(archive.read("[Content_Types].xml"))
        expected = mime + ".main+xml"
        if not any(t.get("ContentType") == expected for t in types):
            raise ValueError
        return _docx(archive) if mime == DOCX else _xlsx(archive)


def _page(page) -> str:
    text = page.get_textpage()
    if text.count_chars() > MAX_TEXT or text.count_rects() > 512:
        raise ValueError
    boxes = [text.get_rect(i) for i in range(text.count_rects())]
    # Read down columns separated by an empty central gutter. A full-width
    # heading or footer belongs outside that band.
    middle = page.get_width() / 2
    left = [b for b in boxes if b[2] < middle]
    right = [b for b in boxes if b[0] > middle]
    across = [b for b in boxes if b[0] <= middle <= b[2]]
    if left and right and min(b[0] for b in right) - max(b[2] for b in left) > 16:
        ceiling = max(b[3] for b in left + right)
        floor = min(b[1] for b in left + right)
        if any(b[1] < ceiling and b[3] > floor for b in across):
            raise ValueError  # unresolved reading order
        groups = [
            [b for b in across if b[1] >= ceiling],
            left,
            right,
            [b for b in across if b[3] <= floor],
        ]
    else:
        groups = [boxes]
    lines = []
    for group in groups:
        for box in sorted(group, key=lambda b: (-b[3], b[0])):
            lines.append(text.get_text_bounded(*box, errors="strict").strip())
    return "\n".join(lines).strip()


def _pdf(data: bytes) -> tuple[Pieces, str | None]:
    import pypdfium2

    if not data.startswith(b"%PDF-"):
        raise ValueError
    pieces, skipped = [], []
    with pypdfium2.PdfDocument(data) as doc:
        if len(doc) > 32:
            raise ValueError
        for i in range(len(doc)):
            try:
                page = doc[i]
                text = _page(page)
                page.close()
                if not text or "\ufffd" in text:
                    raise ValueError
                pieces.append((f"page/{i + 1}", text))
            except (ValueError, pypdfium2.PdfiumError):
                skipped.append(str(i + 1))
    return pieces, "unprocessed_pages_" + "_".join(skipped) if skipped else None


def _calendar(text: str) -> Pieces:
    from icalendar import Calendar

    cal = Calendar.from_ical(text)
    events = []
    for index, event in enumerate(cal.walk("VEVENT"), 1):
        if index > 32 or event.errors or not event.get("UID"):
            raise ValueError
        info = []
        if cal.get("METHOD"):
            info.append("METHOD:" + str(cal["METHOD"]))
        for field in (
            "UID",
            "CLASS",
            "SEQUENCE",
            "RECURRENCE-ID",
            "DTSTAMP",
            "LAST-MODIFIED",
            "STATUS",
            "DTSTART",
            "DTEND",
            "DURATION",
            "RRULE",
            "SUMMARY",
            "LOCATION",
            "DESCRIPTION",
        ):
            if field in event:
                entry = event[field]
                zone = entry.params.get("TZID")
                name = field + (";TZID=" + zone if zone else "")
                info.append(name + ":" + entry.to_ical().decode())
        events.append((f"event/{index}", "\n".join(info)))
    return events


def extract(data: bytes, mime: str, charset: str | None) -> tuple[Pieces, str | None]:
    if mime == "application/pdf":
        return _pdf(data)
    if mime in (DOCX, XLSX):
        return _office(data, mime), None
    text = decode(data, charset)
    if mime == "text/calendar":
        return _calendar(text), None
    if mime == "text/csv":
        return _rows(enumerate(csv.reader(StringIO(text), strict=True), 1)), None
    if mime == "text/html":
        if not re.search(r"<[a-zA-Z][^>]*>", text):
            raise ValueError
        return [("html", visible_html(text))], None
    if mime in {"text/markdown", "text/plain"} and not text.startswith(
        ("%PDF-", "PK\x03")
    ):
        return [("text", text)], None
    raise ValueError
