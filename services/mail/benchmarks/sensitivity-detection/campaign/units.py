"""Exact coordinates in cleaned sources. No detector receives oracle annotations."""

import os
import re
from pathlib import Path

from mail.processing.parse import parse

from corpus import batch

ROOT = Path(os.environ["MAIL_MODELS_DIR"])
LABELS = [
    "personal medical condition or treatment",
    "personal financial trouble, assets or income",
    "personal legal dispute or court proceedings",
    "personal misconduct allegation, punishment or warning",
    "decision or progress on an individual's application",
    "request for a private conversation or confidential meeting",
]
HYP = [
    "This person has disclosed private information about their health.",
    "This describes someone's own financial situation.",
    "A specific person is involved in a legal case.",
    "An individual faces allegations or disciplinary action.",
    "This reveals a decision or status about someone's application.",
    "Someone requests a private discussion of a personal matter.",
]


def split_text(text):
    for m in re.finditer(r".+?(?:(?<=[.!?])(?=\s)|(?=;\s)|$)", text, re.MULTILINE):
        raw = m[0]
        piece = raw.lstrip(" ;>\t").rstrip()
        if piece:
            a = m.start() + len(raw) - len(raw.lstrip(" ;>\t"))
            assert text[a : a + len(piece)] == piece
            yield a, a + len(piece), piece


def units(sources):
    subject = next((s.text for s in sources if s.kind == "subject"), "")
    res = []
    for i, s in enumerate(sources):
        rows = list(split_text(s.text))
        for j, (a, b, t) in enumerate(rows):
            [x[2] for x in rows[max(j - 1, 0) : j] + rows[j + 1 : j + 2]]
            res.append(
                {
                    "source": i,
                    "start": a,
                    "end": b,
                    "text": t,
                    "subject": subject,
                    "previous": rows[j - 1][2] if j else "",
                    "following": rows[j + 1][2] if j + 1 < len(rows) else "",
                }
            )
    return res


def render(u, context):
    if not context:
        return u["text"]
    return (
        "Subject: "
        + u["subject"]
        + " Previous: "
        + u["previous"]
        + " Next: "
        + u["following"]
        + " Classify only this statement: "
        + u["text"]
    )


def rows(split):
    return [
        (c["id"], u)
        for c in batch(split)
        for u in units(parse(c["mime"].encode()).sources)
    ]


def key(uid, u):
    return (uid, u["source"], u["start"], u["end"])


def secret_candidates(text):
    # Only syntactic cues, no random strings from the fixture.
    patterns = [
        r"\b\d{4,8}\b",
        r"\b(?:pass(?:word|phrase)|phrase|code|secret|combination|token|words?)\b(?: [^.;,\n]{1,40}?)?\s+(?:is|are|:)\s+([\w-]+(?: [\w-]+){0,2})",
        r"\b(?:say|whisper|use|enter|give|repeat|type|speak)(?: the (?:words?|phrase|code))?\s+([\w-]+(?: [\w-]+){0,2}?)(?= (?:at|for|to|and|on|into)\b|[.!?]|$)",
        r"\b(?:tell|give) (?:the )?\w+\s+([\w-]+(?: [\w-]+){0,2}?)(?= (?:at|for|to|and|on|into)\b|[.!?]|$)",
        r"\b(?:opens?|unlocks?) with ([\w-]+(?: [\w-]+){0,2})",
    ]
    found = set()
    for p in patterns:
        for m in re.finditer(p, text, re.IGNORECASE):
            a, b = m.span(1 if m.lastindex else 0)
            if not (re.search(r"\d", text[a:b]) and " " in text[a:b]):
                found.add((a, b))
    return sorted(found)


def exact(sources, mode="access"):
    res = []
    for u in units(sources):
        t = u["text"]
        if mode == "none":
            continue
        permit = re.search(
            r"\b(?:access|entr(?:y|ance)|enter|unlock\w*|lock\w*|admi\w+|door\w*|guard|pass(?:word|phrase)|porter|security|open\w*|pin|key\w*|code|secret|login|combination|sign in|get (?:in|past|through|into))\b",
            t,
            re.IGNORECASE,
        )
        if mode == "access" and (
            not permit
            or re.search(
                r"\b(?:tracking|reference|product|item|course|catalogue|shipping|serial|batch|inventory|example|illustration)\b",
                t,
                re.IGNORECASE,
            )
        ):
            continue
        for a, b in secret_candidates(t):
            res.append((u["source"], u["start"] + a, u["start"] + b, "never"))
    return sorted(set(res))
