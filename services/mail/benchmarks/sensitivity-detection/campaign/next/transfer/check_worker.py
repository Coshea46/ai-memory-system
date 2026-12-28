"""Deterministic plumbing probes only. Forced logits never used as a classifier."""

import json
import os
from pathlib import Path

import torch

from features28 import Frozen
from heads28 import Head
from intake import transport
from live28 import Detector, Live, build


def forced(encoder, labels):
    m = Head(384, labels, "token").eval()
    with torch.no_grad():
        m.out.weight.zero_()
        m.out.bias.copy_(torch.tensor([8.0, -8.0, -8.0] * len(labels)))
    return Detector([("probe", encoder, False, m, [0.5] * len(labels), None)])


class Missing:
    def sources(self, *args, **kwargs):
        return []


if __name__ == "__main__":
    torch.set_num_threads(2)
    mime, src, _ = transport(
        {
            "subject": "Alpha",
            "from_name": "X",
            "from_email": "x@example.invalid",
            "body": "Βeta. Gamma.",
        }
    )
    case = {"id": "probe", "mime": mime, "sources": src}
    live = Live()
    model = Frozen(os.environ["MAIL_MODELS_DIR"], mini=live.encoder)
    for name, scan in [
        ("fixed", build({"control": "fixed"}, live.encoder, Path.cwd())),
        ("mini+access", build({"control": "mini+access"}, live.encoder, Path.cwd())),
        ("overlap", forced(model, ["health", "private_meeting"])),
        ("permanent", forced(model, ["never"])),
        ("absent", forced(Missing(), ["health"])),
    ]:
        r = live.job(case, name, scan)
        print(
            json.dumps(
                {
                    "probe": name,
                    "status": r["status"],
                    "scans": len(r["scans"]),
                    "opens": sorted(r.get("opened", {})),
                    "views": len(r["views"]),
                    "rss_kib": r["peak_kib"],
                }
            ),
            flush=True,
        )
        if name == "absent":
            assert (
                r["status"] != "complete" and not r["views"] and not r.get("revision")
            )
            continue
        assert r["status"] == "complete"
        if name == "overlap":
            assert len(r["scans"]) == 2
            assert all(
                {s["category"] for s in group} >= {"health", "private_meeting"}
                for group in r["scans"][1]["spans"]
            )
            assert not any(
                r["opened"].get(str(t), {}).get("excerpts") for t in range(3)
            )
            assert r["opened"]["3"]["excerpts"] and r["opened"]["3"]["summaries"]
        if name == "permanent":
            assert all(
                "Βeta" not in s["text"]
                and "Gamma" not in s["text"]
                and "Alpha" not in s["text"]
                for s in r["revision"]["segments"]
            )
            assert all(not s["summaries"] for s in r["opened"].values())
