"""Create the shareable comparison table from verified source and publication scores."""

import csv
import sys
from pathlib import Path

from study import write

from heads import ARMS


def table(root):
    def rows(name):
        with (root / (name + ".csv")).open() as f:
            return list(csv.DictReader(f))

    def get(name, **keys):
        v = [r for r in rows(name) if all(r[k] == v for k, v in keys.items())]
        assert len(v) == 1
        return v[0]

    out = []
    for arm in ARMS:
        row = {"arm": arm}
        for scope in ("all", "context"):
            for comp in ("arm", "union"):
                src = get(
                    "details/source-scores",
                    arm=arm,
                    component=comp,
                    scope=scope,
                    category="ALL",
                )
                for metric in (
                    "strict_precision",
                    "strict_recall",
                    "strict_f1",
                    "exact_f1",
                    "partial_f1",
                    "ent_type_f1",
                    "first_strict_f1",
                    "first_overlap_f1",
                ):
                    row[f"{scope}_{comp}_{metric}"] = src[metric]
            tar = get(
                "details/disclosure",
                arm=arm,
                category="context" if scope == "context" else "ALL",
            )
            for k in (
                "support",
                "messages",
                "exact",
                "boundary",
                "adequate",
                "undertier",
                "covered_wrong_tier",
                "leak",
                "leaking_messages",
                "summary_leak",
                "summary_only",
                "tier0",
                "tier1",
                "tier2",
                "tier3",
                "suppressed_by_omission",
            ):
                row[f"{scope}_{k}"] = tar[k]
        u = get("details/utility", arm=arm)
        row.update(u)
        a = get("details/disclosure", arm=arm, category="uncertain")
        for k in (
            "support",
            "adequate",
            "leak",
            "leaking_messages",
            "summary_leak",
            "tier0",
            "tier1",
            "tier2",
            "tier3",
            "suppressed_by_omission",
        ):
            row["uncertain_" + k] = a[k]
        h = get("frozen/summary", arm=arm)
        for k in (
            "complete",
            "partial",
            "summary_partial",
            "no_summary",
            "blocked_sources",
            "unscanned",
            "missing_response",
            "veto",
        ):
            row[k] = h[k]
        row["never_support"] = h["never_total"]
        row["never_stored_rate"] = "untested"
        row["failed"] = int(h["emails"]) - int(h["complete"])
        out.append(row)
    write(root / "comparison.csv", out)


if __name__ == "__main__":
    table(Path(sys.argv[1]))
