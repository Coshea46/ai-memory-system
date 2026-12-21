"""One MIME parser for Gmail RAW and Microsoft Graph MIME."""

import json
import os
import resource
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from itertools import islice

from .attachments import MAX_FILE, MAX_TEXT, TYPES, decode, extract, visible_html
from .records import MAX_MIME, Attachment, Document, ProcessingError, Source

MAX_PARTS = 64
MAX_ATTACHMENTS = 16
MAX_SOURCES = 64


def _parts(message, path="1"):
    if message.get_content_maintype() == "multipart" and not message.is_attachment():
        for i, part in enumerate(message.iter_parts(), 1):
            yield from _parts(part, path + "." + str(i))
    else:
        yield path, message


def _decoded(part):
    encoding = str(part.get("Content-Transfer-Encoding", "7bit")).strip().lower()
    if encoding not in {"7bit", "8bit", "binary", "base64", "quoted-printable"}:
        raise ValueError
    data = part.get_payload(decode=True)
    if part.defects:
        raise ValueError
    return data


def _attachment(part, locator: str, number: int, budget: int, slots: int):
    size, mime = 0, "application/octet-stream"
    try:
        advertised = part.get_content_type()
        if not part.is_multipart():
            data = _decoded(part)
            size = len(data)
        else:
            return Attachment(mime, size, "skipped", "nested_content"), []
        suffix = (part.get_filename() or "").lower().rpartition(".")[2]
        mime = TYPES.get(suffix, advertised)
        if mime not in TYPES.values() or (suffix and suffix not in TYPES):
            return Attachment(
                "application/octet-stream", size, "skipped", "unsupported_type"
            ), []
        if advertised not in {
            mime,
            "application/octet-stream",
            "text/plain",
            "application/ics",
        }:
            return Attachment(mime, size, "failed", "type_mismatch"), []
        if size > MAX_FILE or budget < 1 or slots < 1 or number >= MAX_ATTACHMENTS:
            return Attachment(mime, size, "skipped", "size_limit"), []
        pieces, error = extract(data, mime, part.get_content_charset())
        if not pieces or not all(text.strip() for _, text in pieces):
            return Attachment(mime, size, "failed", error or "no_text"), []
        if len(pieces) > slots or sum(len(s) for _, s in pieces) > budget:
            return Attachment(mime, size, "skipped", "size_limit"), []
        sources = [
            Source("attachment_excerpt", text, locator + "/" + sub, number)
            for sub, text in pieces
        ]
        return Attachment(
            mime, size, "partial" if error else "complete", error
        ), sources
    except Exception:  # noqa: BLE001 - isolate third-party format failures
        return Attachment(mime, size, "failed", "invalid_attachment"), []


def parse(raw: bytes, *, body_only=False) -> Document:
    if len(raw) > MAX_MIME:
        raise ProcessingError("oversize_message")
    message = BytesParser(policy=policy.default).parsebytes(raw)
    partial = bool(message.defects)
    sources, attachments, bodies = [], [], set()
    for header, kind in (
        ("Subject", "subject"),
        ("From", "sender"),
        ("Date", "sent_at"),
    ):
        if header not in message:
            continue
        try:
            value = str(message[header]).strip()
            if kind == "sent_at":
                dt = parsedate_to_datetime(value)
                if dt.tzinfo is None:
                    raise ValueError
                value = dt.astimezone(UTC).isoformat().replace("+00:00", "Z")
            if (
                len(message.get_all(header)) != 1
                or len(value) > 2048
                or "\ufffd" in value
            ):
                raise ValueError
            if value:
                sources.append(Source(kind, value, "header/" + header))
        except (ValueError, TypeError, LookupError, UnicodeError, OverflowError):
            partial = True
    parts = list(islice(_parts(message), MAX_PARTS + 1))
    partial |= len(parts) > MAX_PARTS
    # Give actual message bodies first use of the character budget.
    for part_path, part in sorted(
        parts[:MAX_PARTS], key=lambda pair: pair[1].is_attachment()
    ):
        locator = "mime/" + part_path
        budget = MAX_TEXT - sum(len(s.text) for s in sources)
        try:
            mime = part.get_content_type()
            if (
                mime in {"text/plain", "text/html"}
                and not part.is_attachment()
                and not part.get_filename()
            ):
                content = decode(_decoded(part), part.get_content_charset())
                if mime == "text/html":
                    content = visible_html(content)
                if len(content) > budget or len(sources) >= MAX_SOURCES or not content:
                    raise ValueError
                bodies.add(" ".join(content.split()))
                sources.append(Source("body_excerpt", content, f"{locator}/{mime}"))
            elif body_only:
                partial = True
                attachments.append(
                    Attachment("application/octet-stream", 0, "skipped", "parser_limit")
                )
            else:
                attachment, inputs = _attachment(
                    part, locator, len(attachments), budget, MAX_SOURCES - len(sources)
                )
                partial |= attachment.parse_status != "complete"
                attachments.append(attachment)
                sources.extend(inputs)
        except (ValueError, TypeError, LookupError, UnicodeError, OverflowError):
            partial = True
    if not sources:
        raise ProcessingError("no_readable_text")
    return Document(tuple(sources), tuple(attachments), partial, len(bodies) > 1)


def isolated_parse(raw: bytes) -> Document:
    # Keep MIME, native PDF and XML readers separate from model memory.
    # No credentials or files passed to the child. Only pipes carry content.
    if len(raw) > MAX_MIME:
        raise ProcessingError("oversize_message")
    try:
        for args in ([], ["--body-only"]):
            try:
                child = subprocess.run(
                    [sys.executable, "-B", "-m", "mail.processing.parse", *args],
                    input=raw,
                    capture_output=True,
                    timeout=20,
                    check=True,
                    env={"PYTHONPATH": os.pathsep.join(sys.path)},
                )
                break
            except subprocess.SubprocessError:
                if args:
                    raise
                # A parser that exhausts its time or memory allowance must
                # not take an independently readable body down with it.
        parsed = json.loads(child.stdout)
        return Document(
            tuple(Source(**s) for s in parsed["sources"]),
            tuple(Attachment(**a) for a in parsed["attachments"]),
            parsed["partial"],
            parsed["conflict"],
        )
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError):
        raise ProcessingError("unreadable_message") from None


if __name__ == "__main__":

    def deny_network(event, args):
        if event.startswith("socket."):
            raise PermissionError

    sys.addaudithook(deny_network)
    resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    doc = parse(
        sys.stdin.buffer.read(MAX_MIME + 1), body_only="--body-only" in sys.argv
    )
    print(json.dumps(asdict(doc)))
