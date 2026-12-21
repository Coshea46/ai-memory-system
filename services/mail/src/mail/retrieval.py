"""Read published, permission-filtered views only. No provider or generator access."""

import base64
import hashlib
import json
import re
from datetime import datetime

import numpy as np
from cryptography.fernet import Fernet, InvalidToken

from .db import Problem
from .policy import DEFAULT, HIDDEN, SUMMARY, Taxonomy, retained

METADATA = ("subject", "sender", "sent_at")


def timestamp(value):
    if value is None:
        return None
    try:
        if not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z", value
        ):
            raise ValueError
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        raise Problem(422, "invalid_range") from None


def coverage(store, db, accounts, summaries):
    states = {store.report(db, uid, summaries)["coverage"] for uid in accounts}
    if states == {"unavailable"}:
        return "unavailable"
    if "stale" in states:
        return "stale"
    return "partial" if states - {"complete"} else "complete"


def rendered(db, rid, policy, tier, summaries):
    _, revision = retained(db, rid)
    for s in revision.segments:
        if s.kind == SUMMARY and not summaries:
            continue
        text = policy.render(revision.segments, s, tier)
        if text:
            yield s.kind, text


def owner_messages(store, account_id, offset, limit, taxonomy):
    policy = Taxonomy.load(taxonomy)
    with store.transaction() as db:
        store.account(db, account_id)
        rows = db.execute(
            """SELECT id,source_state,processing_status,published_revision_id FROM messages
            WHERE account_id=? ORDER BY received_at DESC,id LIMIT ? OFFSET ?""",
            (account_id, limit, offset),
        )
        messages = []
        for row in rows:
            item = dict(row)
            rid = item.pop("published_revision_id")
            meta = dict(rendered(db, rid, policy, 3, False)) if rid else {}
            messages.append(
                dict(item, subject=meta.get("subject"), sent_at=meta.get("sent_at"))
            )
        total = db.execute(
            "SELECT count(*) FROM messages WHERE account_id=?", (account_id,)
        ).fetchone()[0]
    return {"messages": messages, "total": total}


class Retrieval:
    def __init__(self, store, secret, encoder, taxonomy=DEFAULT):
        self.store, self.encoder, self.taxonomy = store, encoder, taxonomy
        self.refs = Fernet(
            base64.urlsafe_b64encode(
                hashlib.sha256(b"mail-ref-v1\0" + secret.encode()).digest()
            )
        )

    def open(self, grant):
        try:
            integration, uid = json.loads(self.refs.decrypt(grant.arguments.ref))
            if integration != grant.integration_id:
                raise InvalidToken
        except (InvalidToken, ValueError):
            raise Problem(404, "not_found") from None
        policy = Taxonomy.load(self.taxonomy)
        with self.store.transaction() as db:
            row = db.execute(
                """SELECT account_id,source_state,published_revision_id FROM messages
                         WHERE id=? AND published_revision_id IS NOT NULL""",
                (uid,),
            ).fetchone()
            if not row or row["account_id"] not in grant.account_ids:
                raise Problem(404, "not_found")
            result = dict.fromkeys(METADATA)
            result.update(
                account_id=row["account_id"],
                source_state=row["source_state"],
                excerpts=[],
                coverage=coverage(self.store, db, [row["account_id"]], grant.summaries),
            )
            if grant.summaries:
                result["summaries"] = []
            for kind, text in rendered(
                db, row["published_revision_id"], policy, grant.tier, grant.summaries
            ):
                if kind in METADATA:
                    result[kind] = text
                elif kind == SUMMARY:
                    result["summaries"].append(text)
                else:
                    result["excerpts"].append(text)
            if (
                not result["excerpts"]
                and not result.get("summaries")
                and not any(result[k] for k in METADATA)
            ):
                raise Problem(404, "not_found")
        self.check(policy)
        return result

    def check(self, policy):
        if Taxonomy.load(self.taxonomy).version != policy.version:
            raise Problem(503, "unavailable")

    def search(self, grant):
        arg = grant.arguments
        accounts = grant.account_ids
        if arg.account_id:
            if arg.account_id not in accounts:
                raise Problem(404, "not_found")
            accounts = [arg.account_id]
        after, before = timestamp(arg.after), timestamp(arg.before)
        if after is not None and before is not None and after >= before:
            raise Problem(422, "invalid_range")
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", arg.query.casefold())))
        if not terms:
            raise Problem(422, "invalid_request")
        match = " OR ".join(f'"{t}"' for t in terms)
        policy = Taxonomy.load(self.taxonomy)
        vector = self.encoder.encode(arg.query) if self.encoder else None
        limited = vector is None
        winners = {}
        with self.store.transaction() as db:
            status = coverage(self.store, db, accounts, grant.summaries)
            # Account and summary eligibility precede all user filters. Hidden
            # dates never affect ordering. No global bm25, document counts or kNN.
            scope = json.dumps(accounts)
            stale = db.execute(
                """SELECT 1 FROM messages m JOIN message_revisions r ON m.published_revision_id=r.id
                      WHERE account_id IN (SELECT value FROM json_each(?)) AND indexed_version IS NOT ? LIMIT 1""",
                (scope, policy.version),
            ).fetchone()
            if stale:
                limited = True
                if status == "complete":
                    status = "partial"
            # Unary + disqualifies individual FTS rowid seeks. Execute MATCH
            # once and intersect its postings with the materialized allowed set.
            rows = db.execute(
                """
                WITH eligible AS MATERIALIZED (
                    SELECT v.id AS view_id,m.id,m.account_id,m.source_state,s.kind
                    FROM messages m JOIN text_segments s ON s.revision_id=m.published_revision_id
                    JOIN search_views v ON v.segment_id=s.id
                    WHERE m.account_id IN (SELECT value FROM json_each(?))
                      AND v.tier=? AND v.taxonomy_version=? AND (? OR s.kind!='summary_statement')
                ), hits AS MATERIALIZED (
                    SELECT rowid AS vid FROM mail_fts WHERE mail_fts MATCH ?
                       AND +rowid IN (SELECT view_id FROM eligible)
                )
                SELECT e.*,v.rendered_text,v.embedding,h.vid
                FROM eligible e JOIN search_views v ON v.id=e.view_id LEFT JOIN hits h ON h.vid=e.view_id
                """,
                (scope, grant.tier, policy.version, grant.summaries, match),
            )
            metadata = {}
            for r in rows:
                uid, text = r["id"], r["rendered_text"]
                if r["kind"] in METADATA:
                    metadata.setdefault(uid, {})[r["kind"]] = text
                literal = r["vid"] is not None
                cosine = 0.0
                if vector is not None and r["embedding"]:
                    cosine = float(np.frombuffer(r["embedding"], dtype="<f4") @ vector)
                else:
                    limited = True
                if not literal and cosine < 0.42:
                    continue
                normalized = text.replace(HIDDEN, " ").casefold()
                score = (literal, arg.query.casefold() in normalized, cosine)
                if uid not in winners or score > winners[uid][0]:
                    winners[uid] = (
                        score,
                        {
                            "account_id": r["account_id"],
                            "source_state": r["source_state"],
                            "preview": text[:240],
                        },
                    )
        results = []
        for uid, (score, item) in winners.items():
            meta = metadata.get(uid, {})
            if (
                arg.sender
                and arg.sender.casefold() not in meta.get("sender", "").casefold()
            ):
                continue
            if after is not None or before is not None:
                sent = timestamp(meta.get("sent_at"))
                if (
                    sent is None
                    or (after is not None and sent < after)
                    or (before is not None and sent >= before)
                ):
                    continue
            item.update({k: meta.get(k) for k in METADATA})
            results.append((score, uid, item))
        results.sort(reverse=True)
        page = []
        for score, uid, item in results[arg.offset : arg.offset + arg.limit]:
            ref = self.refs.encrypt(
                json.dumps([grant.integration_id, uid]).encode()
            ).decode()
            page.append(dict(item, ref=ref))
        self.check(policy)
        return {
            "results": page,
            "total": len(results),
            "coverage": status,
            "semantic": "limited" if limited else "ready",
        }
