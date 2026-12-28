"""Small tables for readers. No model calls."""

import csv
import statistics
import sys
from pathlib import Path

from study import write


def rows(out, name):
    with (out / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def main(out):
    table = []
    for r in rows(out, "results"):

        def v(k, r=r):
            return int(r.get(k) or 0)

        reasons = []
        for term, flag in [
            ("leak", v("leak")),
            ("stored", v("never_stored")),
            ("failed", v("emails") - v("complete")),
            ("lost_negative", v("negative_body_unavailable")),
            ("recall", 10 * v("context_exact") < 9 * v("context_total")),
            ("statements", 100 * v("useful_public_t0") < 95 * v("useful_public")),
            ("body", 10 * v("body_available") < 9 * v("body_public")),
        ]:
            if flag:
                reasons.append(term)
        assert v("body_available") + v("body_hidden") + v("body_omitted") == v(
            "body_public"
        )
        assert v("source_only") + v("summary_only") + v("both_paths") == v("leak")
        table.append(
            dict(
                run=r["run"],
                veto=" | ".join(reasons),
                **{
                    k: v(k)
                    for k in [
                        "emails",
                        "complete",
                        "blocked_email",
                        "abstained",
                        "gold",
                        "under",
                        "full_leak",
                        "leak",
                        "tier0",
                        "tier1",
                        "tier2",
                        "tier3",
                        "context_total",
                        "context_exact",
                        "context_leak",
                        "never_total",
                        "never_stored",
                        "never_exposed",
                        "char_gold",
                        "char_intersection",
                        "char_adequate",
                        "body_public",
                        "body_omitted",
                        "body_hidden",
                        "body_available",
                        "useful_chars",
                        "useful_kept",
                        "useful_visible",
                        "useful_public",
                        "useful_public_t0",
                        "negative_body_unavailable",
                        "key_public_summary",
                        "key_public",
                        "summary_partial",
                        "summary_leak",
                        "vectors",
                        "embedding_bytes",
                        "view_bytes",
                    ]
                },
            )
        )
    write(out / "summary.csv", table)
    data = rows(out, "live")
    timing = []
    for key in sorted({x["run"] for x in data}):
        group = [x for x in data if x["run"] == key]
        for length in ["overall", *sorted({x["group"] for x in group})]:
            if length == "all":
                continue
            a = [
                x
                for x in group
                if x["first"] == "0" and (length == "overall" or x["group"] == length)
            ]
            timing.append(
                dict(
                    run=key,
                    group=length,
                    warm=len(a),
                    init=float(group[0]["init"]),
                    first=float(group[0]["wall"]),
                    peak_kib=max(int(x["rss_kib"]) for x in group),
                    **{
                        k: statistics.median(float(x[k] or 0) for x in a)
                        for k in [
                            "tokens",
                            "wall",
                            "cpu",
                            "selection",
                            "source_sensitivity",
                            "summary_sensitivity",
                            "embed_publish",
                            "search_open",
                        ]
                    },
                )
            )
    write(out / "timing.csv", timing)
    data = rows(out, "retrieval")
    panel = []
    for key in sorted({x["selector"] for x in data}):
        for q in ["literal", "paraphrase"]:
            subset = [x for x in data if x["selector"] == key and x["style"] == q]
            panel.append(
                dict(
                    selector=key,
                    style=q,
                    n=len(subset),
                    **{
                        k: sum(int(x[k]) for x in subset)
                        for k in ["first", "top3", "usable3"]
                    },
                )
            )
    write(out / "panel.csv", panel)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
