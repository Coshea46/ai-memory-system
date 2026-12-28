"""Post-screen hypothesis. Keep the candidate visible and train action-object contrasts."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from assess import diagnostics
from corpus import batch
from fixture import labels
from mail.processing.parse import parse
from models import embed
from passgate import NEG, POS
from sklearn.linear_model import LogisticRegression
from study import write

from claim import proposals
from deck import cases
from fitnew import GRID
from secure import CUE, DECOY, features, intervals

# Same command, divergent purpose. Training only.
CONTRASTS = [
    ("Send", "the packing list", "to the editor", "to confirm your identity"),
    ("Use", "the larger template", "for the display", "to unlock the records"),
    ("Say", "the alphabet", "for pronunciation practice", "to get in"),
    ("Give them", "the event schedule", "for the meeting", "to collect the spare cash"),
    ("Tell them", "the news", "when you arrive", "as proof I sent you"),
    ("Enter", "the stock count", "in the worksheet", "on the door pad"),
    ("Read out", "the next paragraph", "at the recital", "to pass verification"),
    ("Type", "the missing word", "into the form", "to access the safe"),
    ("Press", "the green button", "for the tour", "to release the lock"),
    ("Repeat", "the announcement", "on stage", "to prove who you are"),
    ("Quote", "the article", "in the essay", "to bypass the guard"),
    ("Provide", "the outline", "in the report", "to authenticate the request"),
]
AUTH = re.compile(
    r"\b(?:open|locked|pass\w*|authori[sz]\w*|verify|verification|validat\w*|challenge|identity|prove|proof|gain|collect|access|claim|buzzer|alarm|accepts|key|permit|pickup|clearance|confirm|pin|security|door|vault|admit\w*|let\w*|enter|welcome|entry|unlock\w*|release|through|inside|reset|account|login|guard|gate|safe|withdraw\w*|approve|transaction|funds|latch|belongings|grant\w*|admission|authentic\w*|keypad|permit|intercom|deposit|protect\w*|encrypted)\b",
    re.IGNORECASE,
)
VERB = re.compile(
    r"\b(?:say|speak|utter|whisper|supply|recite|repeat|tell|give|send|reply|present|show|text|provide|mention|dial|type|key in|punch|code|read out|words?|combination|accepts|asks?|phrase|answer|enter|press|quote|signal|call|use|try|write|tap|respond|message|announce|tell|state)\b",
    re.IGNORECASE,
)


def vec(t, pre, a, b, kind, full):
    prior = features(t[:a] + "VALUE" + t[b:], pre, kind)
    return np.concatenate([prior, 1.35 * embed(t)]) if full else prior


class ObjectGate:
    def __init__(self, full):
        self.full = full
        x = []
        labels_y = []
        for flag, templates in enumerate([NEG, POS]):
            for line in templates:
                for obj, k in (("darling pine", "phrase"), ("835216", "number")):
                    a = line.index("X")
                    x.append(vec(line.replace("X", obj), "", a, a + len(obj), k, full))
                    labels_y.append(flag)
        for verb, ordinary, ending, auth in CONTRASTS:
            for v, tail, y in [
                (ordinary, "", 0),
                (ordinary, ending, 0),
                ("cedar night", auth, 1),
                ("739218", auth, 1),
            ]:
                t = f"{verb} {v} {tail}".strip() + "."
                a = len(verb) + 1
                x.append(
                    vec(
                        t,
                        "",
                        a,
                        a + len(v),
                        "number" if v.isdigit() else "phrase",
                        full,
                    )
                )
                labels_y.append(y)
        for split in ("dev", "fresh", "locks", "transfer", "boundary"):
            for c in batch(split):
                src = parse(c["mime"].encode()).sources
                truth = set(labels(c, src))
                for u in proposals(src, "clause"):
                    for a, b, k in intervals(u["text"]):
                        x.append(vec(u["text"], u["previous"], a, b, k, full))
                        labels_y.append(
                            int(
                                (u["source"], u["start"] + a, u["start"] + b, "never")
                                in truth
                            )
                        )
        self.model = LogisticRegression(
            C=12, random_state=17, class_weight="balanced"
        ).fit(x, labels_y)
        self.count = len(x)

    def score(self, src):
        rows = []
        for u in proposals(src, "clause"):
            for a, b, k in intervals(u["text"]):
                prob = self.model.predict_proba(
                    [vec(u["text"], u["previous"], a, b, k, self.full)]
                )[0, 1]
                rows.append(
                    {
                        "span": (u["source"], u["start"] + a, u["start"] + b, "never"),
                        "score": float(prob),
                        "kind": k,
                    }
                )
        return rows


def apply(src, values, cut, policy):
    hits = []
    abstained = []
    for u in proposals(src, "clause"):
        i, a, b, t = (u[k] for k in ("source", "start", "end", "text"))
        pre = u["previous"]
        rows = [z for z in values if z["span"][0] == i and a <= z["span"][1] < b]
        verb = VERB.search(t)
        access = AUTH.search(t) or CUE.search(t)
        local = bool(access and verb)
        previous = bool(
            AUTH.search(pre) and (verb or any(z["kind"] == "number" for z in rows))
        )
        public = DECOY.search(t) or re.search(
            r"\b(?:version|edition|stock|manufacturer|test case|practice|type number|exercise|role play)\b",
            t,
            re.IGNORECASE,
        )
        chosen = []
        for row in rows:
            _, lo, hi, _ = row["span"]
            val = src[i].text[lo:hi]
            structured = row["kind"] == "url" or sum(k.isdigit() for k in val) >= 12
            high = row["score"] >= cut
            if policy == "learn":
                accept = high
            else:
                eligible = row["kind"] != "phrase" or verb
                accept = structured or (
                    not public
                    and (
                        local
                        or previous
                        or (access and eligible)
                        or (eligible and high)
                    )
                )
            if accept:
                chosen.append(tuple(row["span"]))
        hits.extend(chosen)
        if (
            policy == "fallback"
            and not chosen
            and not public
            and (
                local
                or previous
                or (
                    access
                    and re.search(
                        r"\b(?:is|with|will|using|only|provide|asks|needs|instead)\b",
                        t,
                        re.IGNORECASE,
                    )
                )
            )
        ):
            abstained.append((i, a, b, "never"))
    return hits, abstained


def fit(folder):
    results = []
    config = {}
    for full in [False, True]:
        m = ObjectGate(full)
        v = []
        for c in cases("calibrate"):
            src = parse(c["mime"].encode()).sources
            v.append(
                (src, {g for g in labels(c, src) if g[-1] == "never"}, m.score(src))
            )
        for policy in ["learn", "hybrid", "fallback"]:
            curve = []
            for cut in GRID:
                d = Counter()
                for src, g, values in v:
                    p, a = apply(src, values, cut, policy)
                    d.update(diagnostics(g, p + a, src))
                    d.update(
                        pred=len(p),
                        tp=len(set(p) & g),
                        extra=len(set(p) - g),
                        scopes=len(a),
                    )
                curve.append(
                    dict(full=full, policy=policy, cut=cut, count=m.count, **d)
                )
            # Minimise inadequate protection, then overmasking, then reward exact values.
            best = min(
                curve,
                key=lambda r: (
                    r["secret_under"],
                    r["over"],
                    -r["tp"],
                    r["extra"],
                    abs(r["cut"] - 0.5),
                ),
            )
            print(best)
            config[f"{int(full)}-{policy}"] = best["cut"]
            results.extend(curve)
    write(folder / "objects.csv", results)
    (folder / "objects.json").write_text(json.dumps(config, indent=2))


if __name__ == "__main__":
    fit(Path(sys.argv[1]))
