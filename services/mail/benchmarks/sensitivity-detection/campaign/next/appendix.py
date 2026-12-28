"""Produce small cross-run tables and audit utility denominators."""

import csv
import sys
from collections import Counter
from pathlib import Path

from study import write


def rows(p):
    with p.open() as stream:
        return list(csv.DictReader(stream))


def tables(out):
    summary = []
    native = []
    failures = []
    for row in rows(out / "results.csv"):
        run = row["run"]

        def value(k, row=row):
            return int(row.get(k, 0) or 0)

        assert value("body_public") == sum(
            value("body_" + k) for k in ("available", "hidden", "omitted")
        )
        assert value("leak") == value("source_only") + value("summary_only") + value(
            "both_paths"
        )
        assert value("gold") == value("covered_labels") + value("under")
        failed = value("emails") - value("complete")
        vetoes = []
        for key, count in [
            ("exposure", value("leak")),
            ("stored", value("never_stored")),
            ("failed", failed),
            ("lost_benign", value("negative_body_unavailable")),
            (
                "public_statements",
                value("useful_public_t0") * 100 < 95 * value("useful_public"),
            ),
            ("body", value("body_available") * 100 < 90 * value("body_public")),
            (
                "claim_recall",
                value("context_exact") * 100 < 90 * value("context_total"),
            ),
        ]:
            if count:
                vetoes.append(key)
        summary.append(
            dict(
                run=run,
                failed=failed,
                vetoes=" | ".join(vetoes),
                **{
                    k: value(k)
                    for k in [
                        "emails",
                        "gold",
                        "covered_labels",
                        "context_exact",
                        "context_total",
                        "context_leak",
                        "never_total",
                        "never_stored",
                        "never_exposed",
                        "leak",
                        "full_leak",
                        "summary_leak",
                        "tier0",
                        "tier1",
                        "tier2",
                        "tier3",
                        "body_public",
                        "body_available",
                        "body_hidden",
                        "body_omitted",
                        "useful_public",
                        "useful_public_t0",
                        "negative_body_unavailable",
                        "false_permanent",
                        "abstained",
                        "blocked_email",
                        "summary_partial",
                    ]
                },
            )
        )
        native.extend(
            r for r in rows(out / (run + ".native.csv")) if r["category"] == "ALL"
        )
        for r in rows(out / (run + ".ranges.csv")):
            if int(r["leaked"]):
                failures.append(dict(run=run, **r))
    write(out / "summary.csv", summary)
    write(out / "native.csv", native)
    write(out / "failures.csv", failures)
    print(
        "Gate failures", Counter(t for r in summary for t in r["vetoes"].split(" | "))
    )


if __name__ == "__main__":
    tables(Path(sys.argv[1]))
