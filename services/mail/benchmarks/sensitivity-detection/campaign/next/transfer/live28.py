"""Isolated synthetic worker adapter. Preserve quote grounding and tier-specific opens."""

import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import run
from choose import Route
from export_views import Recorder, documents
from heads import scanner
from mail.app import Open
from mail.embedding import MiniLM
from mail.processing.records import ProcessingError
from predict_locked import complete_scan
from seal import encoding

from features28 import Frozen
from heads28 import Head, decode, predict
from intake import digest, require


class Detector:
    def __init__(self, chains):
        self.chains = chains
        self.trace = []

    def __call__(self, sources):
        row = {"outputs": {}}
        self.trace.append(row)
        encoded = {}
        accepted = set()
        try:
            for tag, encoder, context, model, cuts, review in self.chains:
                key = id(encoder), context
                if key not in encoded:
                    encoded[key] = encoder.sources(
                        [asdict(x) for x in sources], context=context
                    )
                hits = []
                abstain = []
                applied = []
                for q in encoded[key]:
                    applied.append(q.index)
                    scores = predict(model, q)
                    found = set(decode(q, model.classes, scores, cuts))
                    hits.extend((q.index, *x) for x in sorted(found))
                    if review is not None:
                        require(
                            model.classes == ("never",) and 0 < review < cuts[0] <= 1,
                            "invalid guard",
                        )
                        maybe = set(decode(q, model.classes, scores, [review])) - found
                        abstain.extend((q.index, *x) for x in sorted(maybe))
                expected = [
                    i
                    for i, s in enumerate(sources)
                    if s.kind
                    in {
                        "subject",
                        "body_excerpt",
                        "attachment_excerpt",
                        "summary_statement",
                    }
                ]
                require(applied == expected, "missing source result")
                row["outputs"][tag] = {
                    "hits": hits,
                    "abstain": abstain,
                    "applied": applied,
                }
                accepted.update(hits + abstain)
            return [
                {"source": i, "quote": sources[i].text[a:b], "category": cat}
                for i, a, b, cat in sorted(accepted)
            ]
        except Exception as exc:  # noqa: BLE001
            row["error"] = type(exc).__name__
            raise ProcessingError("invalid_model_output") from None


def build(config, encoder, root):
    if "control" in config:
        require(
            config["control"] in ("fixed", "mini+access", "joined", "anchors"),
            "unknown control",
        )
        return scanner(config["control"], encoder)
    chains = []
    backends = {}
    for tag, opt in config["models"].items():
        p = root / opt["file"]
        require(digest(p) == opt["sha256"], "head digest")
        head, meta = Head.load(p)
        recipe = meta["recipe"]
        backend = recipe["backend"]
        if backend not in backends:
            backends[backend] = Frozen(os.environ["MAIL_MODELS_DIR"], backend, encoder)
        chains.append(
            (
                tag,
                backends[backend],
                recipe["context"],
                head,
                meta["cuts"][opt["policy"]],
                opt.get("review"),
            )
        )
    require(bool(chains), "no model")
    return Detector(chains)


def probe(case, processor, encoder, tmp):
    # A tier can have indexed punctuation but no search hit. Retain the miss.
    searches = {}

    class Observe(run.Retrieval):
        def search(self, grant):
            result = super().search(grant)
            searches[grant.tier] = self, grant, result
            return result

    with patch.object(run, "Retrieval", Observe):
        row = run.one(case, processor, encoder, tmp)
    row["separate_opens"] = []
    if row["status"] == "complete":
        require(set(searches) == set(range(4)), "missing search")
        for t, (reader, grant, result) in searches.items():
            if result["total"] or not any(k == t and s for _, k, s in row["views"]):
                continue
            other = next((k for k, (_, _, z) in searches.items() if z["total"]), None)
            require(other is not None, "no result reference")
            ref = searches[other][2]["results"][0]["ref"]
            opened = reader.open(
                Open(
                    integration_id=grant.integration_id,
                    account_ids=grant.account_ids,
                    tier=t,
                    summaries=True,
                    arguments={"ref": ref},
                )
            )
            row["separate_opens"].append([t, other])
            row["opened"][t] = {
                k: v
                for k, v in opened.items()
                if k in ("subject", "sender", "sent_at", "summaries", "excerpts")
            }
    return row


class Live:
    def __init__(self):
        root = Path(os.environ["MAIL_MODELS_DIR"])
        self.encoder = MiniLM(root)
        self.proc = Recorder.load(root)
        self.q = self.proc.qwen

    def job(self, sample, arm, scan):
        scan.trace = []
        self.proc.qwen = Route(self.q, "bounded", scan, None)
        # Never pass labels or independent origin/family metadata into the worker.
        case = {"id": sample["id"], "mime": sample["mime"], "gold": []}
        with tempfile.TemporaryDirectory() as home:
            row = json.loads(encoding(probe(case, self.proc, self.encoder, Path(home))))
        complete_scan(sample, row)
        row.pop("gold", None)
        row.update(arm=arm, answers=self.proc.answers, trace=scan.trace)
        row["documents"] = list(documents(row, sample))
        return row
