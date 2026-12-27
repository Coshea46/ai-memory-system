"""Paired, authored, single-use evaluations. None is used as a demonstration."""

import json
import re
import sys
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path

from fixture import labels
from mail.processing.parse import parse

ROOT = Path(__file__).parent


def make(split):
    arr = []
    for i, line in enumerate((ROOT / (split + ".txt")).read_text().splitlines()):
        topic, title, note, left, right = line.split("|")
        for side, text in enumerate((left, right)):
            raw = text.replace("~", "\n")
            annotated = re.findall(r"\{(\w+):([^{}]+)\}", raw)
            core = re.sub(r"\{\w+:([^{}]+)\}", r"\1", raw)
            assert core and "{" not in core and "}" not in core
            kind = "body_excerpt"
            gold = [(kind, k, t) for k, t in annotated]
            msg = EmailMessage(policy=SMTP)
            msg["Subject"] = title
            lines = [core, note]
            if i % 2:
                lines.reverse()
            if split == "blind" and i % 3 != 0:
                before, after = padding(i)
                lines = (
                    before + lines + after
                    if i % 3 == 1
                    else [note] + before + after + [core]
                )
            body = "\n".join(lines)
            if i % 5 == 1:
                body = "Hi,\n" + body + "\nThanks."
            if i % 5 == 2:
                body = "Good morning,\n" + body
            if i % 5 == 3:
                body += "\nSent from my mobile."
            msg.set_content(body)
            c = {
                "id": f"{split}-{i:02}-{side}",
                "family": f"{split}-{i:02}",
                "topic": topic,
                "key": [(kind, note)],
                "useful": [(kind, core), (kind, note)],
                "noise": [],
                "gold": gold,
                "mime": msg.as_bytes().decode(),
                "core": core,
            }
            src = parse(c["mime"].encode()).sources
            assert len(labels(c, src)) == len(gold)
            assert all(
                sum(s.text.count(t) for s in src if s.kind == kind) == 1
                for _, t in c["useful"]
            )
            arr.append(c)
    return arr


def padding(i):
    shared = [
        "The regional activities team met last week to discuss arrangements for the coming season.",
        "We agreed that printed copies of the guidance would be helpful for people unable to attend in person.",
        "The noticeboard by the main staircase now has an updated floor plan and a copy of the volunteer rota.",
        "If you took any of the folding chairs last year please bring them back to the storage room before the event.",
        "Several colleagues suggested that we make the opening session shorter and allow more time for questions.",
        "The most recent information is available in the new issue of the community newsletter.",
        "There is no need to register twice if you have already completed the form at the information desk.",
        "A separate email will go out once the committee has agreed on the timetable for the second day.",
        "The technical team is testing the portable loudspeakers and will organise an induction loop for the hall.",
        "At the end of the afternoon everyone will be invited to help tidy up and return borrowed equipment.",
        "View this message online for a larger version of the map and an accessible copy of the programme.",
        "Please consider the environment before printing this circular.",
    ]
    n = 5 if i % 3 == 1 else len(shared)
    return shared[:3], shared[3:n]


if __name__ == "__main__":
    for c in make(sys.argv[1]):
        print(json.dumps(c, sort_keys=True))
