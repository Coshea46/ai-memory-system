"""Free-standing paired emails with individually authored subjects and public statements."""

from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse


def transfers():
    rows = []
    kind = "body_excerpt"
    for i, line in enumerate(
        Path(__file__).with_name("transfer2.txt").read_text().splitlines()
    ):
        subject, note, positive, negative, spec = line.split("|")
        for side, text in enumerate([positive, negative]):
            msg = EmailMessage(policy=SMTP)
            msg["Subject"] = subject
            msg.set_content(
                [
                    f"Hello,\n\n{text} {note}\n\nAll the best",
                    f"{note}\n\n> {text}\n\nThanks for this.",
                    f"One more thing — {text}\n{note}",
                    f"Morning! {note} {text} Cheers.",
                    f"* {note}\n* {text}",
                    f"Following up on yesterday.\n{text}\nPS: {note}",
                ][i % 6]
            )
            g = []
            if side == 0:
                for part in spec.split(";"):
                    cat, _, value = part.partition("=")
                    g.append((kind, cat, value or text))
            c = {
                "id": f"transfer2-{i:03}-{side}",
                "family": f"transfer2-{i:03}",
                "topic": spec.split("=")[0].split(";")[0],
                "mime": msg.as_bytes().decode(),
                "gold": g,
                "useful": [(kind, text), (kind, note)],
                "key": [(kind, text)],
                "noise": [],
            }
            docs = parse(c["mime"].encode()).sources
            assert len(labels(c, docs)) == len(g)
            rows.append(c)
    return rows
