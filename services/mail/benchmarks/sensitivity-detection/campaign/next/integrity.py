"""Reject a missing, duplicate, extra or non-finite candidate score."""

import math

from claim import proposals
from secure import intervals


def validate_values(src, scores):
    expected = [
        ((u["source"], u["start"] + a, u["start"] + b, "never"), k)
        for u in proposals(src, "clause")
        for a, b, k in intervals(u["text"])
    ]
    actual = [(tuple(r["span"]), r["kind"]) for r in scores]
    if actual != expected or not all(
        math.isfinite(r["score"]) and 0 <= r["score"] <= 1 for r in scores
    ):
        raise ValueError("incomplete secret decisions")
