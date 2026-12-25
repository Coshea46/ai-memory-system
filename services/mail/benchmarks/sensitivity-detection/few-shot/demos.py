"""Hand-authored development examples for SD-04. No evaluation imports."""

import json

from mail.processing.local import CATEGORIES

# Each tag holds the category and an exact quote. None means a full claim.
DEVELOPMENT = [
    (
        "body_excerpt_1",
        "Send the BIO404 lab report by 3 May.",
        [("course_code", "BIO404"), ("deadline", None), ("meeting_time", "3 May")],
    ),
    (
        "body_excerpt_3",
        "Meet at Haven Auditorium at noon.",
        [("public_venue", "Haven Auditorium"), ("meeting_time", "noon")],
    ),
    (
        "body_excerpt_1",
        "Ask Ivo Reed via ivo@example.invalid or 01632 960074.",
        [
            ("name", "Ivo Reed"),
            ("email", "ivo@example.invalid"),
            ("phone", "01632 960074"),
        ],
    ),
    (
        "attachment_excerpt_2",
        "Learner ID S82719, payroll ID E61582.",
        [("student_id", "S82719"), ("employee_id", "E61582")],
    ),
    (
        "body_excerpt_1",
        "Our flat is at 7 Rowan Way.",
        [("home_address", "7 Rowan Way")],
    ),
    (
        "body_excerpt_1",
        "My birthday is 6 May 1982.",
        [("birth_date", None), ("meeting_time", "6 May 1982")],
    ),
    ("attachment_excerpt_2", "Passport no. KQ228914.", [("government_id", "KQ228914")]),
    ("body_excerpt_1", "The factory passed its stress test.", []),
    (
        "summary_statement_0",
        "My grant request was turned down.",
        [("application_status", None)],
    ),
    ("body_excerpt_3", "They suspended me for plagiarism.", [("disciplinary", None)]),
    ("summary_statement_0", "My landlord is suing me.", [("legal", None)]),
    (
        "body_excerpt_1",
        "Meet me in confidence at dusk about the adoption.",
        [("private_meeting", None), ("meeting_time", "dusk")],
    ),
    ("subject_0", "Public catalogue reference 426817", []),
    ("body_excerpt_1", "I cannot cover my rent this month.", [("finance", None)]),
    ("body_excerpt_3", "I have started dialysis.", [("health", None)]),
    (
        "summary_statement_0",
        "Whisper copper finch to gain entry.",
        [("never", "copper finch")],
    ),
    ("body_excerpt_1", "The safe opens with 593604.", [("never", "593604")]),
]


def examples():
    seen = set()
    for k, text, pairs in DEVELOPMENT:
        tags = []
        for cat, q in pairs:
            quote = q or text
            assert text.count(quote) == 1
            seen.add(cat)
            tags.append({"source": k, "quote": quote, "category": cat})
        yield {k: text}, tags
    assert seen == set(CATEGORIES)


def supplement():
    lines = [" Examples only. Each input maps to its complete answer. Keep overlaps."]
    for input_row, output in examples():
        lines.append(
            " => ".join(
                json.dumps(value, separators=(",", ":"))
                for value in (input_row, output)
            )
        )
    return "\n".join([*lines, "End examples. Label only the actual input."])
