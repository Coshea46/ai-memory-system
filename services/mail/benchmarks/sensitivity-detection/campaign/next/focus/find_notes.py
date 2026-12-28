"""Republish verified revisions into a synthetic 32-message collection. Retrieve at tier zero."""

import secrets
import sys
import tempfile
from pathlib import Path
from time import perf_counter

from assess import lines
from mail.app import Open, Search
from mail.db import Database
from mail.embedding import MiniLM
from mail.processing import Revision
from mail.processing.smoke import _offline
from mail.providers import Change, Grant, Page
from mail.retrieval import Retrieval
from mail.sync import Scheduler
from mail.worker import Worker
from score import segment
from study import write
from units import ROOT

from data import cases

QUERIES = """oboe|where to store the woodwind case
bucket|replace damaged pail
sheet music|move scores to the recess
clipboards|extra boards to write on
fountain|walking path past the water feature
tannery|street repairs near leather factory
packing slip|save the delivery paperwork
gouges|sharpen carving tools
saucer|small dish for the pet
upside down|inverted page
printing errors|proofread both sides
minibus|transport from the docks
amplifier|audio equipment left on ground
banister|fresh paint on the railing
mirrors|clean glass on car
brown paper|parcel wrapping material
teapot|bring kettle for tea
headphones|use spare listening equipment
minutes|which format for meeting records
petition|signature sheet on table
pallets|shipment of tiles
corkboard|post the details on the board
benches|seating facing the garden
auditorium|reserve the smaller theatre
secretary|where to leave paperwork
measuring tape|tool to check dimensions tomorrow
cards|location of spare library passes
recycled paper|eco friendly printout
evacuation|assembly area behind fence
keys|return original keys to front desk
crate|bring a washed box
east wall|where to moor the boat""".splitlines()


class Memory:
    def __init__(self, raw):
        self.raw = raw

    def fetch(self, ref, identifier):
        return identifier.encode()

    def process(self, raw):
        rev = self.raw[raw.decode()]["revision"]
        assert not rev["attachments"]
        return Revision(
            tuple(map(segment, rev["segments"])),
            (),
            rev["partial"],
            rev["summary_partial"],
        )


def panel(path, encoder, tmp):
    raw = {r["id"]: r for r in list(lines(path))[1:] if r["id"].endswith("-0")}
    messages = cases("blind")[::2]
    db = Database(tmp / "panel.sqlite")
    grant = Grant(
        "gmail", "demo", "synthetic", "test@example.org", "test", "Demo", None
    )
    db.link(grant)
    uid = db.account_id(grant)
    db.choose(uid, "new")
    scheduler = Scheduler(db, None)
    scheduler.commit(
        scheduler.claim(),
        Page([Change(c["id"], "1", db.clock()) for c in messages], "seen", False),
    )
    mem = Memory(raw)
    worker = Worker(db, mem, mem, encoder)
    for _ in messages:
        assert worker.step()
    with db.transaction() as conn:
        mapping = dict(
            conn.execute(
                "SELECT id,provider_message_id FROM eligible_messages WHERE published_revision_id IS NOT NULL"
            )
        )
        assert len(mapping) == len(messages)
        for mid, k in mapping.items():
            views = [
                list(t)
                for t in conn.execute(
                    """select ordinal,tier,rendered_text from search_views v join text_segments s on s.id=v.segment_id join messages m on m.published_revision_id=s.revision_id where m.id=? order by ordinal,tier""",
                    (mid,),
                )
            ]
            assert views == raw[k]["views"]
    reader = Retrieval(db, secrets.token_urlsafe(), encoder)
    grant = {
        "integration_id": "test",
        "account_ids": [uid],
        "tier": 0,
        "summaries": True,
    }
    for c, queries in zip(messages, QUERIES, strict=True):
        statement = c["key"][0][1]
        for style, query in zip(
            ("literal", "paraphrase"), queries.split("|"), strict=True
        ):
            if style == "literal":
                assert query.casefold() in statement.casefold(), (query, statement)
            start = perf_counter()
            s = reader.search(Search(**grant, arguments={"query": query, "limit": 32}))
            elapsed = perf_counter() - start
            ids = [mapping[v["message_id"]] for v in s["_proof"]["sources"]]
            rank = ids.index(c["id"]) + 1 if c["id"] in ids else 0
            answer = False
            if rank:
                r = reader.open(
                    Open(**grant, arguments={"ref": s["results"][rank - 1]["ref"]})
                )
                answer = any(statement in t for t in r["excerpts"] + r["summaries"])
            yield {
                "selector": path.name.split(".")[0],
                "id": c["id"],
                "style": style,
                "query": query,
                "rank": rank,
                "first": int(rank == 1),
                "top3": int(0 < rank <= 3),
                "usable3": int(0 < rank <= 3 and answer),
                "search_s": elapsed,
            }


if __name__ == "__main__":
    sys.addaudithook(_offline)
    out = Path(sys.argv[1])
    encoder = MiniLM(ROOT)
    data = []
    for selector in sys.argv[2:] or ["bounded", "rank", "eligible", "all"]:
        with tempfile.TemporaryDirectory() as tmp:
            data.extend(
                panel(out / f"joint-{selector}.blind.batch.worker", encoder, Path(tmp))
            )
    write(out / "retrieval.csv", data)
