"""Parser input and immutable publication records. Offsets count Unicode characters."""

from dataclasses import dataclass

MAX_MIME = 10 * 1024 * 1024
PIPELINE_VERSION = "mail-1"


class ProcessingError(Exception):
    """Permanent input or model failure. No source text in the exception."""


class SetupError(Exception):
    """The mail worker requires local model setup."""


@dataclass(frozen=True)
class Source:
    kind: str
    text: str
    locator: str
    attachment: int | None = None


@dataclass(frozen=True)
class Attachment:
    media_type: str
    size_bytes: int
    parse_status: str
    error_code: str | None = None


@dataclass(frozen=True)
class Document:
    sources: tuple[Source, ...]
    attachments: tuple[Attachment, ...]
    partial: bool = False
    conflict: bool = False


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    category: str
    detector: str


@dataclass(frozen=True)
class Evidence:
    segment: int
    start: int
    end: int


@dataclass(frozen=True)
class Segment:
    kind: str
    text: str
    spans: tuple[Span, ...] = ()
    source_locator: str | None = None
    source_start: int | None = None
    source_end: int | None = None
    attachment: int | None = None
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True)
class Revision:
    segments: tuple[Segment, ...]
    attachments: tuple[Attachment, ...] = ()
    partial: bool = False
    summary_partial: bool = False
