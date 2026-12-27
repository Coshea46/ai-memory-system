"""Benchmark-only sensitivity slot. Everything still goes through Mail's quote validation."""

import itertools
import json
import re
from pathlib import Path

from approach import Trial
from claim import proposals
from corpus import CATS
from mail.processing.records import ProcessingError

from roles import apply, continuity, infer

ROOT = Path(__file__).resolve().parent
RELATED = {
    "health": r"pain|symptom|swelling|numb|dizzy|breathe|sleep|sight|vision|see|hearing|eat|walk|stand|feel|blood|head|test|scan|cough|hospital|ache|swallow|hurts?|medication|exhausted|tired|breath|nausea|faint|weak|rash|dose|stitches",
    "finance": r"pay|afford|owe|money|account|rent|balance|debt|repay\w*|overdrawn|interest|bill|instalment|costs?|wages?|food|savings|funds|bank|cash",
    "legal": r"case|judge|charges?|hearing|bail|trial|sentence|appeal|custody|testify|police|court|settle|witness|verdict|jury",
    "disciplinary": r"look\w* into|investigat\w*|review|allegation|panel|cleared|den\w*|hearing|case|evidence|guilty|appeal|report|charge|sanction|enquiry|inquiry|misconduct|interview|finding|suspend\w*|warning",
    "application_status": r"list|wait\w*|place|offer|review|appeal|accepted|acceptance|turned down|refused|role|declined|interview|decision|reject\w*|funding|selected|position",
    "private_meeting": r"alone|between us|privat\w*|anyone|confiden\w*|nobody|tell|others|secret|discreet|hear|earshot",
}
REFERENCE = re.compile(
    r"^(?:(?:and|but|so|yet|now|apparently|however)[, ]+)?(?:it|that|this|they|these|she|he|i|we|my|the|still|no|nothing|since|only|nobody|there)\b",
    re.IGNORECASE,
)
SHIFT = re.compile(
    r"^(?:[\w ]{1,14}: |separately|on another|on a different|instead please|also,? please|anyway|meanwhile|please (?:bring|print|take|move|return|check|pass|leave|write|send|repeat)|thanks|regards|best wishes)|\b(?:poster|public|workshop|handout|fictional|brochure|rehearsal|lesson|lecture|demonstration|example|session for|programme)\b",
    re.IGNORECASE,
)
ANAPHORA = re.compile(
    r"\b(?:it|this|that|them|those)\b.{0,30}\b(?:again|worse|over|back|true|false|better|resolved|changed|wrong|withdrawn|denied|finished|dropped|reversed|cleared|confirmed|permanent|gone|negative|delayed|returned|investigated)\b",
    re.IGNORECASE,
)


def bridge(src, claims, unconditional=False):
    parts = proposals(src, "clause")
    spans = set()
    for x, y in itertools.pairwise(parts):
        i = x["source"]
        if i != y["source"]:
            continue
        s = src[i].text
        if not continuity(s, x, y):
            continue
        a = x["start"]
        b = x["end"]
        c = y["start"]
        d = y["end"]
        before = {
            cat
            for j, l, h, cat in claims
            if j == i and l <= a and b <= h < c + 1 and cat in CATS
        }
        after = {
            cat
            for j, l, h, cat in claims
            if j == i and l <= c and d <= h and cat in CATS
        }
        t = y["text"]
        for k in before:
            related = re.search(r"\b(?:" + RELATED[k] + r")\b", t, re.IGNORECASE)
            if unconditional or (
                not SHIFT.search(t)
                and (not after or k in after)
                and REFERENCE.search(t)
                and (related or ANAPHORA.search(t))
            ):
                spans.add((i, a, d, k))
    return sorted(spans)


class Improved(Trial):
    def __init__(self, mode, encoder):
        super().__init__("anchors", ROOT.parent, encoder)
        self.mode = mode
        self.weights = json.loads((ROOT / "model.json").read_text())

    def __call__(self, src):
        super().__call__(src)
        log = self.trace[-1]
        try:
            outputs = log["outputs"]
            if self.mode in ("link", "carry", "joint"):
                claims = outputs["claim"]["hits"]
                outputs["link"] = {
                    "hits": bridge(src, claims, self.mode == "carry"),
                    "abstain": [],
                }
            if self.mode not in ("link", "carry"):
                role = "scoped" if self.mode == "joint" else self.mode
                rows = infer(src, self.weights)
                found, guard = apply(rows, role, self.weights["cut"])
                log["replaced"] = outputs.pop("value")
                outputs["role"] = {"hits": found, "abstain": guard, "units": rows}
            spans = {
                tuple(x)
                for v in outputs.values()
                for k in ("hits", "abstain")
                for x in v[k]
            }
            return [
                {"source": i, "category": cat, "quote": src[i].text[a:b]}
                for i, a, b, cat in sorted(spans)
            ]
        except Exception as e:  # noqa: BLE001
            log["error"] = type(e).__name__
            raise ProcessingError("invalid_model_output") from None
