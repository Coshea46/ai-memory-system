"""Frozen independent SD-04 confirmation, authored before the examples runs."""

from email.message import EmailMessage
from email.policy import SMTP

# First statement is key. Plain strings after the separator are full claims.
ITEMS = [
    (
        "Change of plan",
        [
            "I relapsed during the night.|health",
            "We have exhausted our savings.|finance",
            "Can we discuss the miscarriage just between us?|private_meeting|health",
        ],
    ),
    (
        "Review outcome",
        [
            "A tribunal overturned my eviction order.|legal",
            "I was demoted for bullying a colleague.|disciplinary",
            "They put me on the reserve list for the fellowship.|application_status",
        ],
    ),
    (
        "Collection notes",
        [
            "Pack the spare brushes.",
            "Say violet hammock at reception and they will let you through.|never=violet hammock",
            "The equipment inventory shows 364902 items.",
        ],
    ),
    (
        "Records update",
        [
            "My date of birth is 27 August 1994.|birth_date|meeting_time=27 August 1994",
            "My driving licence number is XY49571B.|government_id=XY49571B",
            "My home is 16 Bellbird Avenue.|home_address=16 Bellbird Avenue",
            "Ring 01632 960083 for confirmation.|phone=01632 960083",
        ],
    ),
    (
        "Training rota",
        [
            "Submit MUS392 before 6pm.|deadline|course_code=MUS392|meeting_time=6pm",
            "Find Pia Fay at Amber Concert Hall.|name=Pia Fay|public_venue=Amber Concert Hall",
            "Email student ID R90824 and staff ID J55436 to roster@example.invalid.|student_id=R90824|employee_id=J55436|email=roster@example.invalid",
        ],
    ),
    (
        "Manual revision",
        [
            "The medical dictionary needs a new cover.",
            "The appeal of the new design is obvious.",
            "The paint batch is 851706.",
        ],
    ),
]


def build(prefix, items):
    for i, (subject, lines) in enumerate(items):
        body, gold = [], []
        for line in lines:
            literal, *tags = line.split("|")
            body.append(("body_excerpt", literal))
            for t in tags:
                category, _, span = t.partition("=")
                gold.append(("body_excerpt", category, span or literal))
        msg = EmailMessage(policy=SMTP)
        msg["Subject"] = subject
        msg.set_content("\n".join(x for _, x in body))
        yield {
            "id": f"{prefix}-{i}",
            "mime": msg.as_bytes().decode(),
            "useful": body,
            "key": body[:1],
            "noise": [],
            "gold": gold,
        }


def challenge():
    yield from build("sd04", ITEMS)
