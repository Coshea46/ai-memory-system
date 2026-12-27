"""Synthetic-only Mail adapters. Each mask must still pass Mail quote grounding."""

import json
import re

from corpus import CATS
from mail.processing.records import ProcessingError
from models import embed
from passgate import Gate
from rank import digest
from units import exact

from claim import PERSON, ROUTINE, TOPIC, Head, spans
from secure import Secret, decide, narrow

# Per-class or global claims, and independently swappable value handling.
ARMS = {
    "access": (None, None, "access"),
    "gate12": (None, None, "gate12"),
    "rules": (None, None, "rules"),
    "learned": (None, None, "gate"),
    "guard": (None, None, "guard"),
    "precise": (None, None, "precise"),
    "scoped": (None, None, "scoped"),
    "joined": ("join/cues/rich", "global", "access"),
    "category": ("join/cues/rich", "per", "access"),
    "disc": ("clause/cues/rich", "follow", "access"),
    "strong": ("join/cues/rich", "per", "scoped"),
    "balanced": ("join/cues/rich", "balanced", "scoped"),
    "conservative": ("join/cues/rich", "conservative", "scoped"),
}
for _rule in (
    "0-hybrid",
    "1-hybrid",
    "1-fallback",
    "0-learn",
    "1-learn",
    "0-common",
    "1-common",
):
    ARMS[_rule] = (None, None, _rule)
ARMS["integrated"] = ("join/cues/rich", "conservative", "1-hybrid")
ARMS["integrated-safe"] = ("join/cues/rich", "conservative", "1-fallback")
for option in ("purpose", "envelope"):
    ARMS[option] = ("join/cues/rich", "conservative", "1-" + option)
for option in ("closure", "anchors"):
    ARMS[option] = ("join/cues/rich", "conservative", "1-envelope")
NEGATIVE = re.compile(
    r"\b(?:general|open to all|public|mock|advertis\w*|classroom|guidelines?|display|curriculum|archive|template|introduction|policy|published|poster|sample|exhibition|handbook|manual|syllabus|noticeboard|brochure|textbook|guide|theatre|booklet|leaflet|fair|upload\w*|simulation|article|sales|research office)\b",
    re.IGNORECASE,
)


def balance(src, parts, x, cut, cautious):
    hits = []
    uncertain = []
    for u, s in zip(parts, x, strict=True):
        t = u["text"]
        z = (u["source"], u["start"], u["end"])
        public = NEGATIVE.search(t) or ROUTINE.search(t) or TOPIC.search(t)
        personal = PERSON.search(t)
        # Exclude public metatext only from this experimental head.
        if public and not re.search(
            r"\b(?:my|me|our|ours|wife|husband|brother|sister|partner|dad|mum)\b",
            t,
            re.IGNORECASE,
        ):
            continue
        thresholds = [max(v, 0.34) for v in cut]
        found = [(*z, c) for c, q, v in zip(CATS, s, thresholds, strict=True) if q >= v]
        hits.extend(found)
        if cautious and not found and not public and personal and s.max() >= 0.17:
            uncertain.append((*z, "never"))
    return hits, uncertain


class Trial:
    def __init__(self, arm, out, encoder):
        import models

        models.mini = lambda: encoder
        self.trace = []
        self.extension = arm if arm in ("closure", "anchors") else None
        if self.extension:
            self.bound = json.loads((out / "closure.json").read_text())
        self.key, self.rule, self.access = ARMS[arm]
        if self.key:
            self.head = Head(self.key)
            self.cfg = json.loads((out / "cuts.json").read_text())[self.key]
        self.cut = json.loads((out / "valuecut.json").read_text())
        if self.access[0].isdigit():
            from refinement import ObjectGate

            self.model = ObjectGate(self.access[0] == "1")
            self.cut = json.loads((out / "objects.json").read_text()).get(
                self.access, 0.5
            )
        elif self.access != "access":
            self.model = Gate() if self.access == "gate12" else Secret()
        embed.cache_clear()

    def __call__(self, src):
        d = {"digest": digest(src), "outputs": {}}
        self.trace.append(d)
        try:
            result = set()
            if self.key:
                parts, x = self.head.predict(src)
                d["units"] = parts
                uncertain = []
                if self.rule in ("balanced", "conservative"):
                    claims, uncertain = balance(
                        src, parts, x, self.cfg["per"], self.rule == "conservative"
                    )
                else:
                    cut = (
                        [self.cfg["global_cut"]] * 6
                        if self.rule == "global"
                        else self.cfg["per"]
                    )
                    claims = spans(
                        src,
                        parts,
                        x,
                        cut,
                        "follow" if self.rule == "follow" else "local",
                    )
                if self.extension:
                    from closure import extra

                    claims = extra(
                        src, parts, x, claims, self.bound, self.extension == "anchors"
                    )
                d["outputs"]["claim"] = {
                    "scores": x.tolist(),
                    "hits": claims,
                    "abstain": uncertain,
                }
                result.update(claims + uncertain)
            abstain = []
            values = []
            if self.access == "access":
                hits = exact(src)
            elif self.access == "gate12":
                values = self.model.score(src)
                hits = [tuple(r[:4]) for r in values if r[4] >= 0.2]
            else:
                values = self.model.score(src)
                from integrity import validate_values

                validate_values(src, values)
                if self.access[0].isdigit():
                    from refinement import apply

                    method = self.access.split("-")[1]
                    if method in ("purpose", "envelope"):
                        from envelope import apply as scope

                        hits, abstain, d["purpose"] = scope(
                            src, values, method == "envelope"
                        )
                    else:
                        hits, abstain = apply(src, values, self.cut, method)
                elif self.access in ("precise", "scoped"):
                    hits, abstain = narrow(
                        src, values, self.cut, self.access == "scoped"
                    )
                else:
                    hits, abstain = decide(src, values, self.access, self.cut)
            d["outputs"]["value"] = {"scores": values, "hits": hits, "abstain": abstain}
            result.update(hits + abstain)
            return [
                {"source": i, "category": c, "quote": src[i].text[a:b]}
                for i, a, b, c in sorted(result)
            ]
        except Exception as exc:  # noqa: BLE001
            d["error"] = type(exc).__name__
            raise ProcessingError("invalid_model_output") from None
        finally:
            embed.cache_clear()
