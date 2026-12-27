"""Role inference from training templates only. No token identities in the classifier."""

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from deck import cases
from fixture import labels
from mail.processing.parse import parse
from passgate import NEG, POS
from secure import intervals
from study import write
from units import units


def rx(pattern):
    return re.compile(r"\b(?:" + pattern + r")\b", re.IGNORECASE)


PURPOSE = rx(
    r"unlock\w*|access|gate\w*|password\w*|safe|padlock|let .{0,14} (?:in|inside|pass|through)|barrier|turnstile|who you are|authori[sz]\w*|authenticat\w*|account|transfer|funds|withdraw\w*|payment|card|iban|keypad|key|door\w*|locker|latch|decrypt\w*|encrypted|protected|secret|pass\w*|admi\w*|alarm|concierge|guard|buzzer|intercom|collect\w*|pickup|release\w*|security|verif\w*|approve|cash|identity|proof|identif\w*|clearance|entry|grant\w*|entrance|reception|desk|open\w*|private|session|backup|pin|code|combination|otp|token|login|log in|wifi|router|reset|vault|recovery|challenge|inside|confirm|prove|administrator|factor|pattern"
)
STRONG = rx(
    r"passphrase|password|otp|pin|verification|passcode|keypad|combination|bearer|token|secret|one.time|access|entry|alarm|security|unlock\w*|login|decrypt\w*|buzzer|vault|lock\w*|gate\w*|admi\w*|identity|prove"
)
PUBLIC = rx(
    r"poster|public|stock|parcel|brochure|catalog\w*|demo\w*|drill|fiction\w*|rehears\w*|exercise|diagram|example|sample|reference|puzzle|stage|inventory|flyer|ticket|index|art|film|recital|poem|guide|practice|title|edition|version|model|display|label|article|print|voice|copies|revision|pack\w*|forms?|tracking|manual|class|audience|essay|invoice|product|club|poetry|music|page|classroom|notice|show|sales|museum|chart|theatre|test case"
)
ACTION = rx(
    r"whisper|say(?:ing)?|tell(?: the \w+| them| him| her)?|hear(?:ing)?|show(?: the \w+| them)?|present|recite|speak|mention|enter|tap|type|supply|submit|key in|punch(?: in)?|trace|draw|use|provide|quote|reply(?: with)?|repeat|call|confirm|read(?: out)?|respond(?: with)?|send|give(?: the \w+| them)?|dial|press|message|announce|accepts|requires?|needs?|expects?|try|using|answer(?: is)?|is|are|was|it.s|with|code|passphrase|password|words?|phrase|number|token|key|pin|pattern"
)
BOUND = rx(
    r"to|for|or|now|instead|as|then|only|next|on|if|and|from|in|into|before|at|after|when|once|through|until|will|with|gets|opens|lets|unlocks|this time"
)
LINK = rx(
    r"it|that|these|those|they|one|words?|number|digits?|mine|today|this|instead|reply|say|use|show|tell|mention|answer|enter|type|supply|write|below|above|following|next|previous|former|latter|second"
)
START = re.compile(
    r"^(?:is |are |the words? |the phrase |the number |the code |the password |the passphrase |the answer |with |them |it is |it's |to |the person )+",
    re.IGNORECASE,
)
SHAPE = re.compile(r"[\w]+(?:[-_@#!+*/][\w]+)*")


def continuity(s, a, b):
    sep = s[a["end"] : b["start"]]
    return not (
        "\n\n" in sep
        or re.match(r"^[A-Z][\w -]{0,16}: ", b["text"])
        or (">" in sep and not s[: a["start"]].rstrip().endswith(">"))
        or (s[: a["start"]].rstrip().endswith(">") and "\n" in sep and ">" not in sep)
    )


def turns(src):
    arr = units(src)
    for j, u in enumerate(arr):
        i = u["source"]
        s = src[i].text
        if u["previous"] and not continuity(s, arr[j - 1], u):
            u["previous"] = ""
        if u["following"] and not continuity(s, u, arr[j + 1]):
            u["following"] = ""
    return arr


def proposals(t):
    values = {}

    def add(a, b, role):
        if a < b and any(x.isalnum() for x in t[a:b]):
            values.setdefault((a, b), set()).add(role)

    for a, b, k in intervals(t):
        add(a, b, k)
    for m in re.finditer(r"""["“‘']([^"”’'\n]{1,65})["”’']""", t):
        add(*m.span(1), "quote")
    for m in ACTION.finditer(t):
        a = m.end()
        while a < len(t) and t[a] in " :#=—–-":
            a += 1
        z = START.match(t[a:])
        if z:
            a += z.end()
        b = re.search(
            r"[,;?!.\"“”]|\s+(?:" + BOUND.pattern + r")", t[a:], re.IGNORECASE
        )
        end = a + (b.start() if b else len(t) - a)
        if len(t[a:end].split()) <= 6:
            add(a, end, "argument")
    for m in re.finditer(
        r"\b([\w-]+(?: [\w-]+){0,4}?) (?:(?:will |can )?(?:gets?|lets?|opens?|unlocks?|is the|grants?|will do))\b",
        t,
        re.IGNORECASE,
    ):
        add(*m.span(1), "front")
    words = list(SHAPE.finditer(t))
    for j, w in enumerate(words):
        for v in words[j : j + 6]:
            if v.end() - w.start() > 65:
                break
            add(w.start(), v.end(), "window")
    return values


def records(src):
    for u in turns(src):
        i = u["source"]
        t = u["text"]
        p = u["previous"]
        n = u["following"]
        local = bool(PURPOSE.search(t))
        hard = bool(STRONG.search(t))
        public = bool(PUBLIC.search(t))
        prev = bool(PURPOSE.search(p))
        nxt = bool(PURPOSE.search(n) and LINK.search(n))
        action = bool(ACTION.search(t))
        candidates = []
        for (a, b), tags in proposals(t).items():
            value = t[a:b]
            before = t[:a]
            after = t[b:]
            num = bool(re.search(r"\d", value))
            single = " " not in value
            anchored = bool(set(tags) - {"window"})
            form = bool(
                "url" in tags or anchored and sum(x.isdigit() for x in value) >= 12
            )
            numonly = bool(re.fullmatch(r"[\d -]+", value))
            right = bool(not after.strip(".,!?") or BOUND.match(after.strip()))
            governing = bool(
                re.search(
                    r"(?:" + ACTION.pattern + r")\s*[:=—-]?\s*$", before, re.IGNORECASE
                )
            )
            near = bool(prev and (LINK.search(t) or len(t.split()) <= 5))
            det = bool(
                re.match(
                    r"(?i)(?:your|a|an|the|this|my|our|their|his|her|it|them|you|us|me)\b",
                    value,
                )
            )
            atom = bool(
                form
                or anchored
                and (
                    num
                    or "quote" in tags
                    or ("argument" in tags or "front" in tags)
                    and not det
                )
            )
            rule = bool(
                form or atom and (hard or (local or near or nxt) and not public)
            )
            x = [
                local,
                hard,
                public,
                prev,
                nxt,
                near,
                action,
                anchored,
                form,
                num,
                single,
                numonly,
                governing,
                right,
                det,
                not before,
                not after.strip(".,!?"),
                len(value.split()) == 2,
                len(value.split()) > 3,
                atom,
                rule,
                bool(ACTION.search(value)),
                bool(PURPOSE.search(value)),
                bool(BOUND.search(value)),
                bool(PUBLIC.search(value)),
                bool(PURPOSE.search(before)),
                bool(PURPOSE.search(after)),
                len(t.split()) < 5,
                not anchored,
            ]
            x.extend(
                k in tags
                for k in (
                    "number",
                    "token",
                    "phrase",
                    "url",
                    "quote",
                    "argument",
                    "front",
                )
            )
            candidates.append(
                {
                    "span": (i, u["start"] + a, u["start"] + b, "never"),
                    "roles": sorted(tags),
                    "rule": rule,
                    "structural": form,
                    "x": x,
                }
            )
        if candidates:
            yield {
                "unit": (i, u["start"], u["end"]),
                "purpose": local,
                "hard": hard,
                "action": action,
                "previous": prev,
                "next": nxt,
                "public": public,
                "candidates": candidates,
            }


TRAIN_POS = [
    "They check your identity. Reply X.",
    "To enter, show X.",
    "They'll open the shutter on hearing X.",
    "Your temporary key follows. X.",
    "Use the password below. X.",
    "X grants access.",
    "Tell them “X” to claim the deposit.",
    "Door access: X.",
    "The number is X. Use it on the alarm.",
    "Unlock it with X.",
    "For the safe whisper X.",
    "Enter X instead of the item number.",
]
TRAIN_NEG = [
    "Send the report.",
    "The device is locked. Print X copies.",
    "List X for the drill.",
    "Refer to file X.",
    "Enter X in the atlas.",
    "X is just for illustration.",
    "Our public example is X.",
    "The old locker is on display.",
    "Bring the sign.",
    "Write your address.",
    "My appointment was moved.",
    "I lost my job yesterday.",
]


def scorer():
    from sklearn.linear_model import LogisticRegression

    x = []
    y = []
    for positive, templates in enumerate([NEG + TRAIN_NEG, POS + TRAIN_POS]):
        for t in templates:
            for val in ("78421", "clear walnut", "heron", "lost brass bell", "xV-803t"):
                text = t.replace("X", val)
                start = t.find("X")
                for u in records([SimpleNamespace(text=text, kind="body_excerpt")]):
                    for v in u["candidates"]:
                        x.append(v["x"])
                        y.append(
                            int(
                                positive and v["span"][1:3] == (start, start + len(val))
                            )
                        )
    model = LogisticRegression(C=1, max_iter=500, random_state=23).fit(x, y)
    return {
        "coef": model.coef_[0].tolist(),
        "bias": float(model.intercept_[0]),
        "n": len(y),
        "positive": sum(y),
    }


def infer(src, config):
    rows = list(records(src))
    for u in rows:
        arr = u["candidates"]
        x = np.asarray([v.pop("x") for v in arr], dtype=float)
        prob = 1 / (1 + np.exp(-(x @ config["coef"] + config["bias"])))
        if not np.all(np.isfinite(prob)):
            raise ValueError("missing role decision")
        for v, q in zip(arr, prob, strict=True):
            v["score"] = float(q)
    return rows


def apply(rows, mode, cut):
    hits = []
    blocks = []
    for u in rows:
        taken = []
        for v in sorted(
            u["candidates"], key=lambda v: (v["structural"], v["score"]), reverse=True
        ):
            i, a, b, k = v["span"]
            if mode == "rule":
                ok = v["rule"]
            else:
                ok = (
                    v["structural"]
                    or v["score"] >= cut
                    and (mode == "wide" or v["roles"] != ["window"])
                )
            if ok and not any(l < b and a < h for _, l, h, _ in taken):
                taken.append((i, a, b, k))
        if mode == "scoped" and (
            u["hard"]
            or (
                (u["purpose"] and u["action"] or u["previous"] and u["action"])
                and not u["public"]
            )
        ):
            uncertain = not taken or any(
                v["rule"]
                and v["score"] >= cut / 3
                and not any(
                    l <= v["span"][1] and v["span"][2] <= h for _, l, h, _ in taken
                )
                for v in u["candidates"]
            )
            if uncertain:
                blocks.append((*u["unit"], "never"))
        hits.extend(taken)
    return hits, blocks


def fit(out):
    model = scorer()
    data = []
    for c in cases("calibrate"):
        s = parse(c["mime"].encode()).sources
        g = {v for v in labels(c, s) if v[-1] == "never"}
        data.append((g, infer(s, model)))
    curve = []
    for cut in (
        0.005,
        0.01,
        0.02,
        0.03,
        0.05,
        0.075,
        0.10,
        0.15,
        0.20,
        0.25,
        0.35,
        0.50,
    ):
        tp = n = pred = fp = 0
        for g, rows in data:
            h, _ = apply(rows, "wide", cut)
            n += len(g)
            tp += len(g.intersection(h))
            pred += len(h)
            fp += int(not g and bool(h))
        curve.append(
            {
                "cut": cut,
                "tp": tp,
                "gold": n,
                "predicted": pred,
                "false_action": fp,
                "f2": 5 * tp / (4 * n + pred),
            }
        )
    write(out / "dev.csv", curve)
    model["cut"] = max(curve, key=lambda t: (t["f2"], -t["false_action"], t["cut"]))[
        "cut"
    ]
    (out / "model.json").write_text(json.dumps(model, indent=2))
    print(model["n"], model["positive"], model["cut"])


if __name__ == "__main__":
    fit(Path(sys.argv[1]))
