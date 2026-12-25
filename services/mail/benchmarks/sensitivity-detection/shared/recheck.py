"""Re-publish a saved synthetic revision to validate missing retrieval probes.

Does not re-run detectors, change historical timings or overwrite input records.
"""

import json
import sys
import tempfile
from pathlib import Path

from mail.embedding import MiniLM
from mail.processing import Attachment, Revision
from mail.processing.smoke import TimedProcessor, _offline

from run import one
from score import ALL, quantify, segment


class Replay(TimedProcessor):
    def __init__(self, row):
        super().__init__(None, None)
        self.doc = None
        self.scans = row["scans"]
        rev = row["revision"]
        self.revision = Revision(
            tuple(map(segment, rev["segments"])),
            tuple(Attachment(**a) for a in rev["attachments"]),
            rev["partial"],
            rev["summary_partial"],
        )

    def process(self, raw):
        return self.revision


def recover(row, encoder):
    levels = {str(t) for _, t, _ in row["views"]}
    if not levels.difference(row.get("opened", {})):
        return row
    with tempfile.TemporaryDirectory() as tmp:
        fresh = one(ALL[row["id"]], Replay(row), encoder, Path(tmp))
    assert fresh["views"] == row["views"]
    assert fresh["status"] == row["status"] == "complete"
    assert json.loads(json.dumps(fresh["revision"])) == row["revision"]
    checked = {str(t): v for t, v in fresh["opened"].items()}
    assert all(checked[k] == v for k, v in row["opened"].items())
    return {
        **row,
        "rechecked_tiers": sorted(levels.difference(row["opened"])),
        "opened": checked,
    }


if __name__ == "__main__":
    sys.addaudithook(_offline)
    encoder = MiniLM(Path(sys.argv[1]))
    with Path(sys.argv[2]).open() as f:
        print(next(f), end="")
        for line in f:
            row = recover(json.loads(line), encoder)
            quantify(row)
            print(json.dumps(row))
