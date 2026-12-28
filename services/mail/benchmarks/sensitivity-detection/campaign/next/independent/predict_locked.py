"""Phase one. Only raw synthetic inputs. This program has no gold parameter."""

import json
import os
import sys
import tempfile
from dataclasses import asdict
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

from choose import Route
from mail.embedding import MiniLM
from mail.processing.parse import parse
from mail.processing.smoke import _offline
from run import one
from units import ROOT

from export_views import Recorder, documents
from heads import ARMS, scanner
from seal import dump, encoding, sha, verify


def load_input(raw):
    data = []
    seen = set()
    for line in raw.read_text().splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        assert type(d) == dict and type(d["id"]) in (str, int)
        uid = str(d["id"])
        assert uid and uid not in seen
        seen.add(uid)
        if "mime" in d:
            assert set(d) == {"id", "mime"}
            text = d["mime"]
        else:
            assert "body" in d and set(d) <= {
                "id",
                "subject",
                "body",
                "from",
                "date",
                "to",
            }
            msg = EmailMessage(policy=SMTP)
            for k in ("subject", "from", "date", "to"):
                if d.get(k):
                    msg[k] = d[k]
            msg.set_content(d["body"])
            text = msg.as_bytes().decode()
        src = parse(text.encode()).sources
        assert src and len({s.locator for s in src}) == len(src)
        data.append({"id": uid, "mime": text, "sources": [asdict(s) for s in src]})
    assert data
    return data


def complete_scan(c, r):
    # Preserve dropped sources explicitly, with no score credit for detector silence.
    if not r["scans"]:
        return
    scan = r["scans"][0]
    if scan["sources"] == c["sources"]:
        return
    lookup = {s["locator"]: i for i, s in enumerate(scan["sources"])}
    blocked = []
    absent = []
    spans = []
    for i, s in enumerate(c["sources"]):
        j = lookup.get(s["locator"])
        if j is None:
            absent.append(i)
            spans.append([])
        else:
            assert s == scan["sources"][j]
            spans.append(scan["spans"][j])
            if j in scan["blocked"]:
                blocked.append(i)
    assert len(c["sources"]) == len(lookup) + len(absent)
    r["omitted_sources"] = absent
    r["scans"][0] = {"sources": c["sources"], "spans": spans, "blocked": blocked}


def arm_file(out, arm, inputs, processor, q, encoder, lock):
    dst = out / f"{arm}.jsonl"
    temp = dst.with_suffix(".pending")
    if dst.exists():
        assert (out / f"{arm}.sha256").read_text().strip() == sha(dst)
        return
    scan = scanner(arm, encoder)
    processor.qwen = q if scan is None else Route(q, "bounded", scan, None)
    n = 0
    if temp.exists():
        for n, line in enumerate(temp.read_text().splitlines(), 1):
            r = json.loads(line)
            assert (
                r["id"] == inputs[n - 1]["id"]
                and r["manifest"] == lock
                and r["arm"] == arm
            )
    with temp.open("a") as f:
        for c in inputs[n:]:
            if scan is not None:
                scan.trace = []
                processor.qwen.chosen = None
            # The existing worker test harness expects annotation fields. They remain empty until scoring.
            blank = {**c, "useful": [], "key": [], "gold": [], "noise": []}
            with tempfile.TemporaryDirectory() as tmp:
                r = json.loads(encoding(one(blank, processor, encoder, Path(tmp))))
            complete_scan(c, r)
            r.pop("gold", None)
            r.update(
                arm=arm,
                manifest=lock,
                answers=processor.answers,
                trace=scan.trace if scan is not None else [],
                selection=processor.qwen.chosen if scan is not None else None,
            )
            r["documents"] = [
                dict(
                    sample_id=c["id"],
                    arm=arm,
                    manifest=lock,
                    job_status=r["status"],
                    **x,
                )
                for x in documents(r, c)
            ]
            print(encoding(r), file=f, flush=True)
            os.fsync(f.fileno())
    temp.rename(dst)
    (out / f"{arm}.sha256").write_text(sha(dst) + "\n")
    print(arm, len(inputs), sha(dst), flush=True)


def predict(raw, out):
    sys.addaudithook(_offline)
    manifest = verify()
    inputs = load_input(raw)
    out.mkdir(exist_ok=True)
    assert not (out / "PREDICTIONS.lock").exists()
    identity = {"raw": sha(raw), "manifest": manifest, "n": len(inputs)}
    if (out / "inputs.json").exists():
        assert identity == json.loads((out / "inputs.json").read_text())
    else:
        assert not any(out.iterdir())
        dump(out / "inputs.json", identity)
    sources = out / "sources.jsonl"
    buf = "".join(encoding(c) + "\n" for c in inputs)
    if sources.exists():
        assert sources.read_text() == buf
    else:
        sources.write_text(buf)
    encoder = MiniLM(ROOT)
    p = Recorder.load(ROOT)
    q = p.qwen
    for arm in ARMS:
        arm_file(out, arm, inputs, p, q, encoder, manifest)
    files = {p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()}
    dump(out / "PREDICTIONS.lock", {**identity, "files": files})
    print("prediction SHA256", sha(out / "PREDICTIONS.lock"))


if __name__ == "__main__":
    predict(Path(sys.argv[1]), Path(sys.argv[2]))
