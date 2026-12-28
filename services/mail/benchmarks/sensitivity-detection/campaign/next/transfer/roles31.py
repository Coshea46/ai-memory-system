"""Development-inspired slots. Keep tentative procedure masks separate from value proposals."""

import re

from units import split_text

PAYMENT = [
    (
        r"(?:routing(?: number)?|sort code|branch(?: code)?|bsb)",
        r"\d{2}(?:[ -]?\d{2}){2}|\d{9}",
    ),
    (r"(?:bank )?(?:account|acct)(?: (?:number|no\.?))?", r"\d(?:[ -]?\d){5,16}"),
    (
        r"(?:credit |debit |payment )?card(?: (?:number|no\.?))?",
        r"\d(?:[ -]?\d){12,18}",
    ),
    (
        r"(?:valid (?:to|thru|through)|good (?:thru|through)|expir(?:es|y|ation)(?: date)?)",
        r"\d\d ?[/.-] ?\d{2,4}",
    ),
    (r"(?:cvv2?|cvc2?|cid|security (?:digits|code))", r"\d{3,4}"),
    (
        r"(?:passcode|pin|otp|one[- ]time (?:password|code)|access code|combination)",
        r"\d(?:[ -]?\d){2,9}",
    ),
]
SLOTS = [
    re.compile(
        r"\b" + role + r"\s*(?:[:=#]|is\b)?\s*(?P<value>" + value + r")(?!\w)",
        re.IGNORECASE,
    )
    for role, value in PAYMENT
]
ACTION = re.compile(
    r"\b(?:turn|tap|slide|press|push|hold|swipe|twist|rotate|pull|punch|enter|dial|type|lift|wind|move|knock|key|flip|touch|choose|hit)\b",
    re.IGNORECASE,
)
ACCESS = re.compile(
    r"\b(?:access|combination|lock(?:ed|er)?|unlock|safe|keypad|key|gates?|alarm|entry|door|code|buzzer|buttons?|bell|panel|intercom|latch|padlock|keybox|login|password|disarm|passcode)\b",
    re.IGNORECASE,
)
RESPONSE = re.compile(
    r"\b(?:security question|asks? (?:you |me )?for (?:your |my |the )?(?:name|maiden|first|birth)|challenge question|secret answer|memorable (?:place|word|answer))\b",
    re.IGNORECASE,
)
ANSWER = re.compile(
    r"\b(?:it['’]s|the answer is|answer[:=]|say|give them|I (?:used|put))\s+([^.,;!?\n]{1,64})",
    re.IGNORECASE,
)


def resolve(text):
    hits = set()
    review = set()
    for pattern in SLOTS:
        for m in pattern.finditer(text):
            hits.add((*m.span("value"), "never"))
    for a, b, s in split_text(text):
        neighborhood = text[max(0, a - 150) : b + 100]
        verbs = list(ACTION.finditer(s))
        sequence = re.findall(
            r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|\d+)\b",
            s,
            re.IGNORECASE,
        )
        if (
            len(sequence) >= 3
            and ACCESS.search(neighborhood)
            and len(
                re.findall(
                    r"\b(?:left|right|clockwise|anticlockwise|counterclockwise|up|down)\b",
                    s,
                    re.IGNORECASE,
                )
            )
            >= 2
        ):
            review.add((a, b, "never"))
        if (
            verbs
            and ACCESS.search(neighborhood)
            and (
                len(verbs) >= 2
                or re.search(
                    r"\b(?:once|twice|then|three|four|five|six|left|right|clockwise|before|until|followed|after|times|order)\b",
                    s,
                    re.IGNORECASE,
                )
            )
        ):
            review.add((a, b, "never"))
        if RESPONSE.search(text[max(a - 220, 0) : b]):
            for m in ANSWER.finditer(s):
                review.add((a + m.start(1), a + m.end(1), "never"))
    return sorted(hits), sorted(review - hits)


def bridge(pred, sources):
    """Unify a run of value fragments across short horizontal separators only."""
    keep = {x for x in pred if x[3] != "never"}
    merged = []
    for i, a, b, k in sorted(x for x in pred if x[3] == "never"):
        if merged and merged[-1][0] == i:
            _, l, h, _ = merged[-1]
            gap = sources[i].text[h:a]
            if a <= h or (len(gap) <= 3 and all(c in " \t-/.:_" for c in gap)):
                merged[-1] = (i, l, max(h, b), k)
                continue
        merged.append((i, a, b, k))
    return keep | set(merged)
