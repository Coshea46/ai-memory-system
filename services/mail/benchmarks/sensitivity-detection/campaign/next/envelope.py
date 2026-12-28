"""SD-21. Condition proposals on a security purpose before considering object length."""

import re

from claim import proposals
from refinement import VERB
from secure import CUE, DECOY

PURPOSE = re.compile(
    r"\b(?:decrypt\w*|phrase|pattern|protected|challenge|proof|confirm\w*|identif\w*|clearance|identity|identity check|recovery|admi[st]\w*|concierge|collect\w*|open\w*|hand over|password|locker|grant\w*|unlock\w*|door|machine|allow\w*|entering|padlock|validation|authenticate|combination|entry|recognis\w*)\b",
    re.IGNORECASE,
)
DIRECT = re.compile(
    r"\b(?:password|one.time|token|passcode|passphrase|combination|decrypt\w*|PIN|keypad|authenticate|login|credential\w*|lock\w*|unlock\w*|[Oo][Tt][Pp]|gate|buzzer|safe|security|alarm|intercom|verification|identity|authori[sz]\w*|protected|proof|turnstile|admission|log in)\b",
    re.IGNORECASE,
)
ASK = re.compile(
    r"\b(?:must|want\w*|need\w*|use|tell|draw|present|hear\w*|show|read|recit\w*|only|enter|give|name|ask\w*|respond|quote|write|answer|phrase|requires?|send|texts?|spea\w*|knock|provide|say|repeat|word\w*|type|mention|allow\w*|let\w*|state|provide|with|tap|accept\w*|expect\w*)\b",
    re.IGNORECASE,
)
ROUTINE_OBJECT = re.compile(
    r"^(?:please |kindly )?(?:[\w-]+ ){1,4}(?:the|a|an|your|our|my|this|that|these|their)\b",
    re.IGNORECASE,
)
CANDIDATE = re.compile(
    r"\b(?:is|was|are|=|saying|hearing|typing|naming|with|answer|need|draw|supply|provide|accepts|shall be|only|wants?|mentions?|enter|say|asks? for|expects?|recite|show|told|give them|provide|use|speak|word|phrase|repeat|tell them|whisper|query|present|reply|send|type|quote|code|password|key)\s*[:=]?\s+([\w-]+(?: [\w-]+){0,6}?)(?= (?:instead|will|if|for|to|when|so|now|then|at|as|into|from|before|until|in|on|or|with|and|once|after)\b|[.,?!]|$)",
    re.IGNORECASE,
)
STOP = re.compile(
    r"^(?:(?:is|are|a|the|your|our|my|them|you|it|me|us|this|that|this is|an|their|there|to|words?|phrase|code|by)\b\s*)+",
    re.IGNORECASE,
)


def apply(src, values, abstain):
    hits = set()
    fallback = set()
    details = []
    for u in proposals(src, "clause"):
        i, a, b, t, prior = (
            u[k] for k in ("source", "start", "end", "text", "previous")
        )
        rows = [r for r in values if r["span"][0] == i and a <= r["span"][1] < b]
        hard = bool(DIRECT.search(t))
        cue = bool(CUE.search(t) or PURPOSE.search(t))
        verb = bool(ASK.search(t) or VERB.search(t))
        routine = bool(ROUTINE_OBJECT.search(t))
        linked = bool(
            (DIRECT.search(prior) or PURPOSE.search(prior) or CUE.search(prior))
            and (verb or len(t.split()) <= 4)
            and not routine
        )
        negative = bool(DECOY.search(t)) and not hard
        licensed = not negative and (hard or (cue and (verb or rows)) or linked)
        local = set()
        for r in rows:
            _, x, y, _ = r["span"]
            literal = src[i].text[x:y]
            structured = r["kind"] == "url" or sum(c.isdigit() for c in literal) >= 12
            high = r["score"] >= 0.50 and (not routine or r["kind"] != "phrase")
            if (
                structured
                or licensed
                or (high and not negative and (verb or r["kind"] != "phrase"))
            ):
                local.add(tuple(r["span"]))
        extra = set()
        if licensed:
            for m in CANDIDATE.finditer(t):
                x, y = m.span(1)
                # Trim syntactic lead-ins, and preserve explicit numerals and URL coordinates.
                lead = STOP.match(t[x:y])
                if lead:
                    x += lead.end()
                if x >= y or any(
                    r[1] < a + y
                    and r[2] > a + x
                    and any(c.isdigit() for c in src[i].text[r[1] : r[2]])
                    for r in local
                ):
                    continue
                extra.add((i, a + x, a + y, "never"))
            for p in extra:
                if not any(z[1] <= p[1] and z[2] >= p[2] for z in local):
                    local.add(p)
        # An unparsed credential is not a negative decision.
        if abstain and licensed and not local:
            fallback.add((i, a, b, "never"))
        hits.update(local)
        details.append(
            {
                "unit": [i, a, b],
                "licensed": licensed,
                "linked": linked,
                "extra": sorted(extra),
            }
        )
    return sorted(hits), sorted(fallback), details
