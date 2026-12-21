"""Disclosure at character boundaries. Stored labels remain independent of policy."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import yaml

from .db import Problem
from .embedding import MODEL
from .processing import Evidence, Revision, Segment, Span

DEFAULT = Path(__file__).with_name("config") / "taxonomy.yaml"
CATEGORIES = {
    "deadline",
    "meeting_time",
    "course_code",
    "public_venue",
    "name",
    "email",
    "phone",
    "private_meeting",
    "application_status",
    "student_id",
    "employee_id",
    "health",
    "finance",
    "home_address",
    "birth_date",
    "government_id",
    "legal",
    "disciplinary",
    "never",
}
SUMMARY = "summary_statement"
HIDDEN = "[hidden]"


@dataclass(frozen=True)
class Taxonomy:
    levels: dict
    version: str

    @classmethod
    def load(cls, path=DEFAULT):
        try:
            raw = path.read_bytes()
            tree = yaml.compose(raw, Loader=yaml.SafeLoader)
            levels = yaml.safe_load(raw)
            if (
                not isinstance(levels, dict)
                or set(levels) != CATEGORIES
                or len(tree.value) != len(levels)
                or levels["never"] != "never"
                or any(
                    type(v) is not int or not 1 <= v <= 3
                    for k, v in levels.items()
                    if k != "never"
                )
            ):
                raise ValueError
        except (ValueError, TypeError, OSError, yaml.YAMLError):
            raise Problem(503, "invalid_taxonomy") from None
        levels["never"] = 4
        return cls(levels, sha256(raw + MODEL.encode() + b"views-2").hexdigest())

    def restriction(self, seg, start, end):
        if not 0 <= start < end <= len(seg.text):
            return 4
        level = 0
        for s in seg.spans:
            if s.category not in self.levels or not 0 <= s.start < s.end <= len(
                seg.text
            ):
                return 4
            if s.start < end and start < s.end:
                level = max(level, self.levels[s.category])
        return level

    def render(self, segments, seg, tier):
        if not seg.text or tier not in range(4):
            return None
        if seg.kind == SUMMARY:
            if not seg.evidence or self.restriction(seg, 0, len(seg.text)) > tier:
                return None
            for e in seg.evidence:
                if e.segment not in range(len(segments)):
                    return None
                other = segments[e.segment]
                if (
                    other.kind == SUMMARY
                    or self.restriction(other, e.start, e.end) > tier
                ):
                    return None
            return seg.text
        if any(
            s.category not in self.levels or not 0 <= s.start < s.end <= len(seg.text)
            for s in seg.spans
        ):
            return None
        ranges = sorted(
            (s.start, s.end) for s in seg.spans if self.levels[s.category] > tier
        )
        if ranges and seg.kind in ("sender", "sent_at"):
            return None
        result, cursor = [], 0
        for start, end in ranges:
            if start > cursor:
                result.append(seg.text[cursor:start])
            if start > cursor or not result:
                result.append(HIDDEN)
            cursor = max(cursor, end)
        result.append(seg.text[cursor:])
        visible = "".join(result)
        return visible if visible.replace(HIDDEN, "").strip() else None


def prepare(revision, taxonomy, encoder):
    """CPU work happens before taking the publication lock."""
    views, vectors = [], {}
    for i, seg in enumerate(revision.segments):
        for tier in range(4):
            text = taxonomy.render(revision.segments, seg, tier)
            if not text:
                continue
            permitted = text.replace(HIDDEN, " ").strip()
            if permitted not in vectors:
                vectors[permitted] = encoder.encode(permitted).astype("<f4").tobytes()
            views.append((i, tier, taxonomy.version, text, vectors[permitted]))
    return views


def retained(db, revision_id):
    rows = db.execute(
        "SELECT * FROM text_segments WHERE revision_id=? ORDER BY ordinal",
        (revision_id,),
    ).fetchall()
    segments = []
    for row in rows:
        spans = tuple(
            Span(*r)
            for r in db.execute(
                """SELECT start_offset,end_offset,category,detector
                    FROM sensitivity_spans WHERE segment_id=?""",
                (row["id"],),
            )
        )
        links = tuple(
            Evidence(*r)
            for r in db.execute(
                """SELECT s.ordinal,e.source_start,e.source_end
            FROM summary_sources e JOIN text_segments s ON s.id=e.source_segment_id
            WHERE e.summary_segment_id=? AND s.revision_id=?""",
                (row["id"], revision_id),
            )
        )
        segments.append(
            Segment(kind=row["kind"], text=row["text"], spans=spans, evidence=links)
        )
    return [r["id"] for r in rows], Revision(tuple(segments))


def index(db, revision_id, ids, views, version):
    db.execute(
        "DELETE FROM search_views WHERE segment_id IN (SELECT id FROM text_segments WHERE revision_id=?)",
        (revision_id,),
    )
    db.executemany(
        """INSERT INTO search_views(segment_id,tier,taxonomy_version,rendered_text,embedding)
                      VALUES (?,?,?,?,?)""",
        ((ids[i], *values) for i, *values in views),
    )
    db.execute(
        "UPDATE message_revisions SET indexed_version=? WHERE id=?",
        (version, revision_id),
    )


def rebuild_one(store, taxonomy, encoder):
    with store.transaction() as db:
        row = db.execute(
            """SELECT r.id FROM message_revisions r JOIN eligible_messages m ON m.published_revision_id=r.id
            WHERE indexed_version IS NOT ? LIMIT 1""",
            (taxonomy.version,),
        ).fetchone()
        if not row:
            return False
        ids, revision = retained(db, row[0])
    views = prepare(revision, taxonomy, encoder)
    with store.transaction(True) as db:
        if db.execute(
            "SELECT 1 FROM eligible_messages WHERE published_revision_id=?", (row[0],)
        ).fetchone():
            index(db, row[0], ids, views, taxonomy.version)
    return True
