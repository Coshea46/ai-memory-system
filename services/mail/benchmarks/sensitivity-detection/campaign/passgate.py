"""SD-12. Contextual access classifier independent of the six claim decisions."""

import json
import re
import sys
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse
from study import write

from corpus import batch
from fit import CUTS
from models import embed
from units import secret_candidates, units

POS = """Use X to unlock the storeroom.
The keypad takes X.
The secret handshake is X.
Enter X to reset your account.
Give the attendant X and he'll let you through.
For access to the safe, say X.
My password remains X.
They will let you in if you mention X.
Your login code is X.
The passphrase for the network is X.
X will open the cage.
Dial X on the pad to get through the gate.
The doorman knows to listen for X.
Tell the night watchman X in exchange for the key.
X is the signal that you have clearance.
The combination for the padlock is X.
His building entry number is X.
If the terminal asks for a PIN, type X.
Your one time password is X.
Read X out to verify your identity.
Show X to bypass the queue and collect my property.
To verify the transfer, send X.
Answer X when asked for the secret.
Only people with X may enter the compound.""".splitlines()
NEG = """The customer reference is X.
Please reorder catalogue number X.
There were X attendees at the conference.
We printed X demo lanyards.
For instance a weak password would be X.
In the story the character calls out X.
Your public ticket number is X.
Sing X to the children.
Say X when teaching the vocabulary.
The serial number of the lock is X.
Room X is open.
The guide illustrates a sample code X.
An example PIN is X.
This is an inactive example passphrase X.
Product code X is out of stock.
Say X to start the stopwatch.
Postcode X appears on the map.
X is the club slogan.
The door is listed as asset X.
Use X for tracking the parcel.
Store X opened today.
We once sold X keys.
The entry in the public directory reads X.
Use X to order tickets.""".splitlines()


def candidates(t):
    spans = set(secret_candidates(t))
    for pattern in [
        r'["“‘]([\w-]+(?: [\w-]+){0,3})[”"’]',
        r"\b(?:is|are|was|use|say|tell \w+|mention|answer|supply|send|reply with|read out|give them|present|provide|repeat|speak|whisper|type|key in|enter|recite|takes)[: ]+([\w-]+(?: [\w-]+){0,2}?)(?= (?:at|to|for|when|if|on|with|into|as|and|in|or)\b|[.,!?]|$)",
        r"^([\w-]+(?: [\w-]+){0,2}?) (?:will |can )?(?:gets?|grants?|admits?|opens?|unlocks?|lets?|is the (?:code|password|passphrase))\b",
    ]:
        spans.update(m.span(1) for m in re.finditer(pattern, t, re.IGNORECASE))
    return sorted(spans)


class Gate:
    def __init__(self):
        from sklearn.linear_model import LogisticRegression

        self.m = LogisticRegression(C=20, random_state=17)
        x = []
        y = []
        for label, examples in enumerate([NEG, POS]):
            for e in examples:
                assert e.count("X") == 1
                for name in ["VALUE", "4723", "cotton trail"]:
                    x.append(embed(e.replace("X", name)))
                    y.append(label)
        self.m.fit(x, y)

    def score(self, sources, context=False, *, supplied=None, replace=False):
        out = []
        for u in units(sources):
            t = u["text"]
            proposed = set() if replace else set(candidates(t))
            for value in supplied or ():
                if value in t:
                    assert t.count(value) == 1
                    a = t.index(value)
                    proposed.add((a, a + len(value)))
            for a, b in sorted(proposed):
                masked = t[:a] + "VALUE" + t[b:]
                if context:
                    masked = (
                        u["previous"] + " " + masked + " " + u["following"]
                    ).strip()
                s = self.m.predict_proba([embed(masked)])[0, 1]
                out.append(
                    [u["source"], u["start"] + a, u["start"] + b, "never", float(s)]
                )
        return out


def calibrate(folder):
    model = Gate()
    curves = []
    for context in [False, True]:
        pairs = []
        with (folder / ("gate-" + str(int(context)) + ".dev.jsonl")).open("w") as f:
            for c in batch("dev"):
                src = parse(c["mime"].encode()).sources
                g = {x for x in labels(c, src) if x[-1] == "never"}
                values = model.score(src, context)
                print(json.dumps({"id": c["id"], "scores": values}), file=f)
                pairs.append((g, values))
        for cut in CUTS:
            predicted = tp = 0
            for g, values in pairs:
                hits = {tuple(x[:4]) for x in values if x[4] >= cut}
                tp += len(g & hits)
                predicted += len(hits)
            curves.append(
                {
                    "context": context,
                    "cut": cut,
                    "tp": tp,
                    "predicted": predicted,
                    "f2": 5 * tp / (24 + predicted),
                }
            )
    winner = max(curves, key=lambda x: (x["f2"], -abs(x["cut"] - 0.5)))
    write(folder / "gate-curves.csv", curves)
    print(json.dumps(winner))


if __name__ == "__main__":
    calibrate(Path(sys.argv[1]))
