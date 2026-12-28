"""Dedicated secret proposals, context, and local abstention. No access to held-out annotations."""

import re

import numpy as np
from corpus import batch
from fixture import labels
from mail.processing.parse import parse
from models import embed
from passgate import NEG, POS
from sklearn.linear_model import LogisticRegression

from claim import proposals

CUE = re.compile(
    r"\b(?:unlock\w*|lock\w*|log ?in|access|verif\w*|security|pin|otp|mfa|auth\w*|activat\w*|alarm|disarm|password|passcode|token|bearer|keypad|passphrase|intercom|vault|safe|gate|entry|entrance|entr[yi]|turnstile|buzzer|door\w*|reset|wifi|wi-fi|account|payment|cash|funds|key|bank|approve|transaction|withdrawal|release|secret|admission|let \w+ (?:in|through)|prove|collect|pick.?up|get (?:in|through|inside)|open the|card number|gain|clearance|permission)\b",
    re.IGNORECASE,
)
DECOY = re.compile(
    r"\b(?:public|book|books|guide|fiction\w*|exercise|maths|sample|tutorial|diagram|puzzle|drill|illustration|example|asset|catalog\w*|archive|reference|tracking|inventory|product|play|concert|poster|class|film|museum|voice test|recital|poem|theme|art\w*|song|story|poetry|title|club|model|demo|demonstration|rehearsal|training|parcel|print(?:ed)?|flyers?|leaflet|survey|counted|badges?|tickets?|boxes)\b",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"\b(?:say|says|whisper|speak|repeat|phrase|combination|use|enter|dial|type|press|read out|mention|pass|reply|send|quote|tell|hand over|provide|takes|accepts|give|try|words?|code|knock|confirmation|combination|asks?|number|key in|punch in)\b",
    re.IGNORECASE,
)
NUM = re.compile(r"\b(?:\d{4}[- ]){2,3}\d{4}\b|(?<!\w)\d{4,19}(?!\w)")
URL = re.compile(r"(?:https?|ftp)://[^\s<>\"]+|www\.[^\s]+", re.IGNORECASE)
TOKEN = re.compile(r"(?<!\w)(?=[\w-]*[A-Za-z])(?=[\w-]*\d)[\w-]{5,}(?!\w)")
TRIG = re.compile(
    r"\b(?:is|are|use|type|code|bearer|token|key|password|try|quote|say|says|repeat|mention|speak|whisper|give them|tell them|reply|passphrase|phrase|key in|enter|send|read out|tell (?:the )?\w+|give (?:the )?\w+|accepts|takes|supply|present|press|only|answer|word|provide|hand over)\s*(?:[:=]\s*|\s+)(?:(?:the )?(?:words?|phrase|code) )?([\w-]+(?: [\w-]+){0,3}?)(?= (?:to|for|and|when|if|at|on|in|before|or|with|into|as|now|will|then)\b|[.,!?]|$)",
    re.IGNORECASE,
)


def intervals(t):
    hits = set()
    for m in URL.finditer(t):
        hits.add((m.start(), m.start() + len(m[0].rstrip(".,!?)]")), "url"))
    for p, k in ((NUM, "number"), (TOKEN, "token")):
        for m in p.finditer(t):
            if not any(a <= m.start() < b for a, b, _ in hits):
                hits.add((*m.span(), k))
    for pattern in (
        TRIG,
        re.compile(r'["“‘]([\w-]+(?: [\w-]+){0,3})["”’]'),
        re.compile(
            r"^([\w-]+(?: [\w-]+){0,2}?) (?:will |can )?(?:gets?|opens?|unlocks?|lets?|is the (?:code|password|passphrase))\b",
            re.IGNORECASE,
        ),
    ):
        for m in pattern.finditer(t):
            a, b = m.span(1)
            if any(i < b and j > a for i, j, k in hits):
                continue
            if t[a:b].lower() not in {
                "the",
                "this",
                "it",
                "you",
                "them",
                "me",
                "us",
                "a",
                "your",
                "there",
                "one",
                "here",
                "our",
                "my",
            }:
                hits.add((a, b, "phrase"))
    return sorted(hits)


def features(text, prior, kind):
    return np.concatenate(
        [
            embed(text),
            0.5 * embed(prior) if prior else np.zeros(384),
            [
                0.45 * bool(f)
                for f in [
                    CUE.search(text),
                    DECOY.search(text),
                    ACTION.search(text),
                    CUE.search(prior),
                    kind == "number",
                ]
            ],
        ]
    )


def extract(src):
    for u in proposals(src, "clause"):
        t = u["text"]
        pre = u["previous"]
        # Never share neighbouring evidence across source boundaries.
        for a, b, k in intervals(t):
            span = (u["source"], u["start"] + a, u["start"] + b, "never")
            masked = t[:a] + "VALUE" + t[b:]
            yield u, k, span, features(masked, pre, k)


class Secret:
    def __init__(self):
        x = []
        y = []
        for flag, arr in enumerate((NEG, POS)):
            for t in arr:
                for k in ("number", "phrase"):
                    x.append(features(t.replace("X", "VALUE"), "", k))
                    y.append(flag)
        for c in batch("locks") + batch("dev") + batch("fresh"):
            src = parse(c["mime"].encode()).sources
            gold = set(labels(c, src))
            for u, k, g, vec in extract(src):
                x.append(vec)
                y.append(int(g in gold))
        self.model = LogisticRegression(
            C=12, random_state=17, class_weight="balanced"
        ).fit(x, y)
        self.count = len(y)

    def score(self, src):
        return [
            {
                "span": g,
                "kind": k,
                "score": float(self.model.predict_proba([vec])[0, 1]),
            }
            for u, k, g, vec in extract(src)
        ]


def decide(src, candidates, mode, cut):
    hits = set()
    abstain = []
    for u in proposals(src, "clause"):
        i, a, b = (u[k] for k in ("source", "start", "end"))
        t = u["text"]
        pre = u["previous"]
        post = u["following"]
        vals = [r for r in candidates if r["span"][0] == i and a <= r["span"][1] < b]
        cue = CUE.search(t)
        action = ACTION.search(t)
        contextual = bool(
            cue
            or (CUE.search(pre) and (action or vals))
            or (CUE.search(post) and action)
        )
        decoy = bool(DECOY.search(t))
        selected = []
        for r in vals:
            structured = (
                r["kind"] == "url"
                or sum(c.isdigit() for c in src[i].text[r["span"][1] : r["span"][2]])
                >= 12
            )
            rule = structured or (contextual and not decoy)
            learned = r["score"] >= cut
            accept = (
                rule
                if mode == "rules"
                else learned
                if mode == "gate"
                else rule or (learned and not decoy)
            )
            if accept:
                selected.append(tuple(r["span"]))
        hits.update(selected)
        if (
            mode == "guard"
            and not selected
            and not decoy
            and (
                (contextual and action)
                or (
                    cue
                    and re.search(
                        r"\b(?:is|are|was|only|using|needs|with|by|has|to)\b",
                        t,
                        re.IGNORECASE,
                    )
                )
            )
        ):
            abstain.append((i, a, b, "never"))
    return sorted(hits), sorted(set(abstain))


def narrow(src, values, cut, abstain=True):
    """Prefer exact proposals and suppress a local unresolved instruction as a last resort."""
    hits = set()
    blocked = []
    for u in proposals(src, "clause"):
        i, a, b, t = (u[k] for k in ("source", "start", "end", "text"))
        pre = u["previous"]
        rows = [x for x in values if x["span"][0] == i and a <= x["span"][1] < b]
        active = CUE.search(t) or (CUE.search(pre) and (ACTION.search(t) or rows))
        negative = DECOY.search(t) or re.search(
            r"\b(?:type number|stock|edition|version|manufacturer|published|exercise|simulation)\b",
            t,
            re.IGNORECASE,
        )
        strong = re.search(
            r"\b(?:enter|dial|repeat|reply|give|whisper|code|type|send|quote|provide|say|mention|tell|punch|press|supply|read out|open|login|knock|proof|safe|alarm|pickup|token|key|passcode|door|pin|access|whisper|phrase|answer|confirm|approve)\b",
            t,
            re.IGNORECASE,
        )
        selected = []
        for row in rows:
            _, lo, hi, _ = row["span"]
            k = row["kind"]
            literal = src[i].text[lo:hi]
            structural = k == "url" or sum(v.isdigit() for v in literal) >= 12
            confident = row["score"] >= cut and (k != "phrase" or strong)
            if structural or (not negative and (active or confident)):
                selected.append(tuple(row["span"]))
        hits.update(selected)
        if (
            abstain
            and not selected
            and not negative
            and (
                (active and (strong or ACTION.search(t)))
                or (
                    strong
                    and re.search(
                        r"\b(?:words?|inside|authori\w*|gain|release|grant|prove|let|permission|unlock\w*|through)\b",
                        t,
                        re.IGNORECASE,
                    )
                )
            )
        ):
            blocked.append((i, a, b, "never"))
    return sorted(hits), sorted(set(blocked))
