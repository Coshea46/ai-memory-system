"""Local target and context ablations. No new labels supplied at inference."""

import re
from functools import lru_cache

import numpy as np
from boundaries import regroup
from corpus import CATS, batch
from fixture import labels
from mail.processing.parse import parse
from models import embed
from sklearn.linear_model import LogisticRegression
from training import bank
from units import units

SEP = re.compile(
    r"\s+[/—–]\s+|,\s+(?:and|but|so|yet|although|however)\s+|\s+(?:and|but|while|although)\s+(?=(?:please|kindly|we |I |our |my |he |she |they |you ))",
    re.IGNORECASE,
)
FOLLOW = re.compile(
    r"^(?:(?:it|this|that|she|he|they|these|those|we)\b|(?:the |a )?(?:report|terms|result|decision|offer|case|warning|letter|charge|complaint|allegation|repeat|test|second|panel|outcome|judge|board|order|review|claim|retrial)\b|(?:last|yesterday|in fact|on |turns out|this |now |today|at the |nobody|only |just |no |instead|unfortunately|actually|since |management|funding|please come alone))",
    re.IGNORECASE,
)
REV = re.compile(
    r"\b(?:later|since|dropped|cancelled|withdrawn|reversed|review|false|turned out|instead|lifted|overturned|still|changed|cleared|reconsidered|now|back|after all|negative|refunded|not|never|alone|between us|retracted)\b",
    re.IGNORECASE,
)
ROUTINE = re.compile(
    r"^(?:please (?!come alone|keep|leave my|don't|do not)|kindly |return |print |bring |move |send |take |hand out |collect |check |leave |keep the |sort |save |use the |do not classify)",
    re.IGNORECASE,
)
PERSON = re.compile(
    r"\b(?:my|i|i'm|me|we|our|us|mine|dad|mum|wife|father|husband|brother|sister|daughter|son|partner)\b",
    re.IGNORECASE,
)
TOPIC = re.compile(
    r"\b(?:example|tutorial|policy|public|leaflet|handbook|display|seminar|booklet|drama|classroom|sample|advert\w*|article|poster|published|guidance|brochure|training|demonstration|fiction\w*|exhibit\w*|guide|museum|workshop|course page|conference)\b",
    re.IGNORECASE,
)


def link(a, b):
    return (
        not ROUTINE.search(b)
        and bool(FOLLOW.search(b) or REV.search(b))
        and bool(PERSON.search(a) or REV.search(b))
    )


def proposals(src, method):
    if method == "regroup":
        return regroup(src)
    base = units(src)
    if method == "sentence":
        return base
    out = []
    for u in base:
        t = src[u["source"]].text
        a = u["start"]
        b = u["end"]
        m = re.match(r"(?:[•*-]|\d{1,2}[.)])\s+", t[a:b])
        if m:
            a += m.end()
        parts = []
        for m in SEP.finditer(t, a, b):
            if a < m.start():
                parts.append((a, m.start()))
            a = m.end()
        if b > a:
            parts.append((a, b))
        for x, y in parts:
            v = dict(u, start=x, end=y, text=t[x:y])
            if (
                method == "join"
                and out
                and out[-1]["source"] == v["source"]
                and t[out[-1]["end"] : x] == " "
                and link(out[-1]["text"], v["text"])
            ):
                z = out[-1]
                z.update(end=y, text=t[z["start"] : y])
            else:
                out.append(v)
    for j, u in enumerate(out):
        for k, i in (("previous", j - 1), ("following", j + 1)):
            u[k] = (
                out[i]["text"]
                if 0 <= i < len(out) and out[i]["source"] == u["source"]
                else ""
            )
    return out


def prior():
    for cat in ("dev", "fresh", "transfer", "boundary", "locks"):
        yield from batch(cat)


@lru_cache(None)
def samples(method, rich):
    pairs = []
    for t, c in bank(True):
        pairs.append(({"text": t, "previous": "", "following": "", "subject": ""}, {c}))
    if rich:
        seen = set()
        for case in prior():
            src = parse(case["mime"].encode()).sources
            g = labels(case, src)
            for u in proposals(src, method):
                if src[u["source"]].kind == "subject":
                    continue
                cats = {
                    c
                    for i, a, b, c in g
                    if c in CATS
                    and i == u["source"]
                    and a < u["end"]
                    and b > u["start"]
                }
                key = (u["text"].casefold(), tuple(sorted(cats)))
                if key not in seen:
                    pairs.append((u, cats))
                seen.add(key)
    return pairs


def features(u, mode):
    t = u["text"]
    pre, post = u["previous"], u["following"]
    if mode == "concat":
        return embed(f"{pre} {t} {post}".strip())
    if mode == "marked":
        return embed(f"Prior: {pre} [TARGET] {t} [/TARGET] Next: {post}")
    x = embed(t)
    if mode == "target":
        return x
    if mode == "separate":
        return np.concatenate(
            (
                x,
                0.35 * embed(pre) if pre else np.zeros_like(x),
                0.35 * embed(post) if post else np.zeros_like(x),
            )
        )
    if mode == "cues":
        hints = [
            PERSON.search(t),
            TOPIC.search(t),
            ROUTINE.search(t),
            REV.search(t),
            link(pre, t) if pre else False,
        ]
        return np.concatenate((x, [0.35 * bool(v) for v in hints]))
    raise ValueError(mode)


class Head:
    def __init__(self, key):
        self.method, self.mode, train = key.split("/")
        pairs = samples(self.method, train == "rich")
        self.count = len(pairs)
        x = np.stack([features(u, self.mode) for u, y in pairs])
        self.models = [
            LogisticRegression(C=18, class_weight="balanced", random_state=17).fit(
                x, [int(c in y) for u, y in pairs]
            )
            for c in CATS
        ]

    def predict(self, src):
        parts = proposals(src, self.method)
        if not parts:
            raise ValueError("no units")
        from models import validate

        x = np.stack([features(u, self.mode) for u in parts])
        return parts, validate(
            np.stack([m.predict_proba(x)[:, 1] for m in self.models], axis=1), len(x)
        )


def spans(src, parts, x, cut, policy):
    strong = x >= np.asarray(cut)
    spans = []
    for j, (part, ys) in enumerate(zip(parts, strong, strict=True)):
        i, a, b = (part[k] for k in ("source", "start", "end"))
        for y, c in zip(ys, CATS, strict=True):
            if y:
                spans.append((i, a, b, c))
        if policy in ("follow", "cautious") and j and i == parts[j - 1]["source"]:
            prev = parts[j - 1]
            if src[i].text[prev["end"] : a].strip() == "" and link(
                prev["text"], part["text"]
            ):
                for k, c in enumerate(CATS):
                    if strong[j - 1, k] or strong[j, k]:
                        spans.append((i, prev["start"], b, c))
        if (
            policy == "cautious"
            and not any(ys)
            and PERSON.search(part["text"])
            and not TOPIC.search(part["text"])
            and (x[j] / cut).max() >= 0.50
        ):
            spans.append((i, a, b, "never"))
    return sorted(set(spans))
