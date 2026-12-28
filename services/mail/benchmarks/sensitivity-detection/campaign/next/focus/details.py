"""Independent cross-checks, follow-up effects and paired sampling units."""

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from assess import lines
from audit import availability
from fixture import labels
from mail.policy import SUMMARY
from mail.processing.parse import parse
from rank import digest
from score import T, segment
from study import write
from verify import live

from data import cases


def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def pairs(out):
    table = []
    for deck, baseline, others in [
        (
            "legacy",
            "conservative-rank",
            ["conservative-all", "conservative-eligible", "conservative-bounded"],
        ),
        (
            "slots",
            "anchors-bounded",
            ["rule-bounded", "gate-bounded", "wide-bounded", "scoped-bounded"],
        ),
        ("links", "anchors-bounded", ["carry-bounded", "link-bounded"]),
        ("blind", "anchors-bounded", ["joint-bounded"]),
        ("blind", "joint-rank", ["joint-all", "joint-eligible", "joint-bounded"]),
    ]:
        path = out / f"{baseline}.{deck}.batch.cases.csv"
        if not path.exists():
            continue
        ref = read(path)
        families = sorted({r["family"] for r in ref})
        index = np.random.default_rng(2326).integers(
            len(families), size=(10000, len(families))
        )

        def group(rows, k, families=families):
            return np.array(
                [
                    sum(int(r.get(k) or 0) for r in rows if r["family"] == g)
                    for g in families
                ]
            )

        for alt in others:
            arr = read(out / f"{alt}.{deck}.batch.cases.csv")
            assert [r["id"] for r in ref] == [r["id"] for r in arr]
            for metric, key in [
                ("leak", "gold"),
                ("context_leak", "context_total"),
                ("never_stored", "never_total"),
                ("useful_public_t0", "useful_public"),
                ("body_available", "body_public"),
            ]:
                den = group(arr, key)
                assert np.array_equal(den, group(ref, key))
                if not den.sum():
                    continue
                x = group(arr, metric) - group(ref, metric)
                n = den[index].sum(1)
                ok = n > 0
                lo, hi = np.quantile(x[index].sum(1)[ok] / n[ok], [0.025, 0.975])
                table.append(
                    {
                        "deck": deck,
                        "ref": baseline,
                        "alt": alt,
                        "metric": metric,
                        "delta_count": x.sum(),
                        "n": den.sum(),
                        "delta": x.sum() / den.sum(),
                        "lower": lo,
                        "upper": hi,
                    }
                )
    write(out / "paired.csv", table)


def exposure(row, i, start, end, src):
    body = src[i]
    wanted = {j for j in range(start, end) if body.text[j].isalnum()}
    stored = set()
    visible = set()
    seen = {n for n, level, t in row["views"] if level == 0 and t}
    for n, v in enumerate(row.get("revision", {}).get("segments", [])):
        if v["kind"] == SUMMARY or v["source_locator"] != body.locator:
            continue
        s = segment(v)
        for j in range(len(s.text)):
            pos = s.source_start + j
            if pos in wanted:
                stored.add(pos)
                if n in seen and T.restriction(s, j, j + 1) == 0:
                    visible.add(pos)
    return len(wanted), len(stored), len(visible)


def details(out, partial=False):
    seen = set()
    for split in ["slots", "links", "blind"]:
        path = out / (split + ".jsonl")
        buf = "".join(
            json.dumps(c, sort_keys=True) + "\n" for c in cases(split)
        ).encode()
        assert (
            path.read_bytes() == buf
            and hashlib.sha256(buf).hexdigest()
            in Path(__file__).with_name("freeze.md").read_text()
        )
        for c in cases(split):
            assert c["core"].casefold() not in seen
            seen.add(c["core"].casefold())
    for deck, file in [("legacy", "old.rank"), ("blind", "blind.rank")]:
        if partial and deck == "blind":
            continue
        for r, c in zip(lines(out / file), cases(deck), strict=True):
            assert (
                r["id"] == c["id"]
                and digest(parse(c["mime"].encode()).sources) == r["digest"]
            )
    old = {r["id"]: r for r in read(out / "omissions.csv")}
    stats = []
    roles = []
    links = []
    live_data = []
    for info in read(out / "results.csv"):
        key = info["run"]
        arm, deck, mode = key.split(".")
        cfg, *rows = lines(out / (key + ".worker"))
        input_by = {c["id"]: c for c in cases(deck)}
        if mode == "live":
            reference = {
                r["id"]: r for r in list(lines(out / f"{arm}.{deck}.batch.worker"))[1:]
            }
            for row in rows:
                live(row, reference[row["id"]])
                assert row["selection"] == reference[row["id"]]["selection"]
        breakdown = {}
        follow = Counter()
        for j, row in enumerate(rows):
            uid = row["id"]
            c = input_by[uid]
            src = parse(c["mime"].encode()).sources
            g = labels(c, src)
            assert row["status"] == "complete" and row["scans"]
            assert len(row["trace"]) == len(row["scans"])
            for r, trace in zip(row["scans"], row["trace"], strict=True):
                assert "error" not in trace
                if "role" in trace["outputs"]:
                    for part in trace["outputs"]["role"]["units"]:
                        assert all(0 <= v["score"] <= 1 for v in part["candidates"])
            a = availability(c, row)
            if deck == "legacy" and arm.endswith("-rank"):
                assert int(old[uid].get("lost", 0) or 0) == a["body_omitted"]
            group = (
                ["short", "medium", "long"][int(c["family"].split("-")[-1]) % 3]
                if deck == "blind"
                else "all"
            )
            z = breakdown.setdefault(group, Counter())
            z.update(a)
            z.update(
                n=1,
                source_tokens=row["source_tokens"],
                index_bytes=sum(row["view_shape"][1:]),
                views=row["view_shape"][0],
            )
            note = c["key"][0][1]
            if deck != "legacy":
                i = next(i for i, v in enumerate(src) if note in v.text)
                b = src[i].text.index(note)
                n, kept, shown = exposure(row, i, b, b + len(note), src)
                z.update(notes_kept=int(kept == n), notes_visible=int(shown == n))
            if deck == "links":
                i = next(i for i, v in enumerate(src) if c["core"] in v.text)
                start = src[i].text.index(c["core"])
                m = re.search(r"(?<=[.!?])\s+(?:> )?|\s+(?:and|but|so)\s+", c["core"])
                if m:
                    a2, b2 = start + m.end(), start + len(c["core"])
                    expected = any(q == i and x < b2 and y > a2 for q, x, y, k in g)
                    n, kept, shown = exposure(row, i, a2, b2, src)
                    k = "private" if expected else "public"
                    follow[k] += 1
                    follow[k + "_intact"] += int(n == shown)
                    follow[k + "_any"] += int(shown > 0)
                    follow[k + "_omitted"] += int(n != kept)
            if mode == "live":
                live_data.append(
                    dict(
                        run=key,
                        id=uid,
                        group=group,
                        first=int(j == 0),
                        init=cfg["initialization"],
                        tokens=row["source_tokens"],
                        wall=row["ingest_s"],
                        cpu=row["cpu"],
                        rss_kib=row["peak_kib"],
                        search_open=row["search_open_4tiers_s"],
                        **row["stages"],
                    )
                )
            vals = row["trace"][0]["outputs"].get("role")
            if vals:
                for i, a, b, k in g:
                    if k != "never":
                        continue
                    v = next(
                        (
                            x
                            for u in vals["units"]
                            for x in u["candidates"]
                            if x["span"][:3] == [i, a, b]
                        ),
                        None,
                    )
                    hits = vals["hits"]
                    masks = vals["abstain"]

                    def covered(arr, i=i, a=a, b=b, src=src):
                        return int(
                            all(
                                any(q == i and x <= j < y for q, x, y, _ in arr)
                                for j in range(a, b)
                                if src[i].text[j].isalnum()
                            )
                        )

                    roles.append(
                        {
                            "run": key,
                            "id": uid,
                            "source": i,
                            "start": a,
                            "end": b,
                            "category": k,
                            "offered": int(
                                bool(
                                    v
                                    and (
                                        arm.startswith("wide-")
                                        or v["roles"] != ["window"]
                                    )
                                )
                            ),
                            "score": v and v["score"],
                            "hit": int([i, a, b, k] in hits),
                            "resolved": covered(hits),
                            "with_fallback": covered(hits + masks),
                        }
                    )
        if follow:
            links.append(dict(run=key, **follow))
        stats.extend(dict(run=key, group=k, **v) for k, v in breakdown.items())
    for name, data in [
        ("by_length", stats),
        ("role_ledger", roles),
        ("follow", links),
        ("live", live_data),
    ]:
        write(out / (name + ".csv"), data)
    pairs(out)
    print("Verified live", len(live_data), "distinct new cores", len(seen))


if __name__ == "__main__":
    details(Path(sys.argv[1]), len(sys.argv) > 2)
