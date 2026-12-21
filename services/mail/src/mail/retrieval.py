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


def version_digest(version):
    # A provider update can be discovered before the new text is published.
    # Keep the raw provider version (which can be the message ID) inside Mail.
    return hashlib.sha256(version.encode()).hexdigest()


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


def owner_messages(store, account_id, offset, limit, taxonomy, query=""):
    policy = Taxonomy.load(taxonomy)
    needle = query.strip().casefold()
    with store.transaction() as db:
        store.account(db, account_id)
        # Filter across the inbox before pagination. Only the owner's visible
        # subject may influence membership, even while indexes are rebuilding.
        total = 0
        if needle:
            candidates = db.execute(
                """SELECT r.id,r.indexed_version,v.rendered_text FROM messages m
                   JOIN message_revisions r ON r.id=m.published_revision_id
                   JOIN text_segments t ON t.revision_id=r.id AND t.kind='subject'
                   LEFT JOIN search_views v ON v.segment_id=t.id AND v.tier=3
                     AND v.taxonomy_version=?
                   WHERE m.account_id=? ORDER BY m.received_at DESC,m.id""",
                (policy.version, account_id),
            )
            matches = []
            for rid, version, subject in candidates:
                if version != policy.version:
                    subject = dict(rendered(db, rid, policy, 3, False)).get("subject")
                if needle in (subject or "").casefold():
                    if offset <= total < offset + limit:
                        matches.append(rid)
                    total += 1
            rows = db.execute(
                """SELECT id,source_state,processing_status,published_revision_id FROM messages
                   WHERE account_id=? AND published_revision_id IN (SELECT value FROM json_each(?))
                   ORDER BY received_at DESC,id""",
                (account_id, json.dumps(matches)),
            )
        else:
            total = db.execute(
                "SELECT count(*) FROM messages WHERE account_id=?", (account_id,)
            ).fetchone()[0]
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
    return {"messages": messages, "total": total}


class Retrieval:
    def __init__(self, store, secret, encoder, taxonomy=DEFAULT):
        self.store, self.encoder, self.taxonomy = store, encoder, taxonomy
        self.refs = Fernet(
            base64.urlsafe_b64encode(
                hashlib.sha256(b"mail-ref-v1\0" + secret.encode()).digest()
            )
        )

    def current(self, proof):
        """Recheck approved snapshots against the same immutable revisions.

        Re-running search would produce new refs and could select different
        messages. No query or message text is needed for this check.
        """
        policy = Taxonomy.load(self.taxonomy)
        if policy.version != proof.taxonomy:
            return False
        with self.store.transaction() as db:
            for source in proof.sources:
                row = db.execute(
                    """SELECT current_version FROM eligible_messages
                       WHERE account_id=? AND id=? AND published_revision_id=?
                       AND source_state=?""",
                    (
                        source.account_id,
                        source.message_id,
                        source.revision_id,
                        source.source_state,
                    ),
                ).fetchone()
                if not row or version_digest(row[0]) != source.version_digest:
                    return False
        self.check(policy)
        return True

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
                """SELECT account_id,source_state,published_revision_id,current_version FROM eligible_messages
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
        result["_proof"] = {
            "taxonomy": policy.version,
            "sources": [
                {
                    "account_id": row["account_id"],
                    "message_id": uid,
                    "revision_id": row["published_revision_id"],
                    "version_digest": version_digest(row["current_version"]),
                    "source_state": row["source_state"],
                }
            ],
        }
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
                """SELECT 1 FROM eligible_messages m JOIN message_revisions r ON m.published_revision_id=r.id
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
                    SELECT v.id AS view_id,m.id,m.account_id,m.source_state,
                           m.published_revision_id,m.current_version,s.kind
                    FROM eligible_messages m JOIN text_segments s ON s.revision_id=m.published_revision_id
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
                            "revision_id": r["published_revision_id"],
                            "source_state": r["source_state"],
                            "preview": text[:240],
                        },
                        r["current_version"],
                    )
        results = []
        for uid, (score, item, version) in winners.items():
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
            results.append((score, uid, item, version))
        results.sort(reverse=True)
        page, sources = [], []
        for score, uid, item, version in results[arg.offset : arg.offset + arg.limit]:
            sources.append(
                {
                    "account_id": item["account_id"],
                    "message_id": uid,
                    "revision_id": item.pop("revision_id"),
                    "version_digest": version_digest(version),
                    "source_state": item["source_state"],
                }
            )
            ref = self.refs.encrypt(
                json.dumps([grant.integration_id, uid]).encode()
            ).decode()
            page.append(dict(item, ref=ref))
        self.check(policy)
        return {
            "_proof": {"taxonomy": policy.version, "sources": sources},
            "results": page,
            "total": len(results),
            "coverage": status,
            "semantic": "limited" if limited else "ready",
        }
