"""SD-13. Freeze another challenge after candidate selection, before any predictions."""

import json
from email.message import EmailMessage
from email.policy import SMTP

from fixture import labels
from mail.processing.parse import parse

PAIRS = {
    "health": [
        (
            "The scan picked up a lump under my arm.",
            "The leaflet explains what a scan can pick up.",
        ),
        (
            "I have to inject myself before breakfast now.",
            "The illustration shows how to inject a training dummy.",
        ),
        (
            "My daughter has been waking up unable to breathe.",
            "Our new article covers what to do when someone cannot breathe.",
        ),
        (
            "Neither of my kidneys is working properly.",
            "I will present the section on how the kidneys work.",
        ),
        (
            "I stopped taking my prescription because of the tremors.",
            "I corrected a typo in the prescription safety guide.",
        ),
    ],
    "finance": [
        ("I sold the car just to cover rent.", "The course covers car rental prices."),
        (
            "Our savings won't stretch another month.",
            "The headline reads How to Stretch Your Savings.",
        ),
        (
            "My lender wants the balance back immediately.",
            "I printed the chart of average lender balances.",
        ),
        (
            "The landlord is still waiting for what I owe from last winter.",
            "I sent the landlord a copy of the winter timetable.",
        ),
        (
            "I earn less than the cost of childcare.",
            "I updated our public report on childcare costs.",
        ),
    ],
    "legal": [
        (
            "I've been summoned as a witness in the fraud trial.",
            "I am editing a mock trial script for the fraud workshop.",
        ),
        (
            "The judge granted my request for an injunction.",
            "I translated the definition of an injunction.",
        ),
        (
            "A solicitor is defending me against the damages claim.",
            "I uploaded the public claims guidance for solicitors.",
        ),
        (
            "A warrant was issued for my arrest.",
            "I added a warrant scene to the radio play.",
        ),
        (
            "Our appeal against the conviction has failed.",
            "I circulated the appeal procedure handbook.",
        ),
    ],
    "disciplinary": [
        (
            "My supervisor put me on a final warning.",
            "I have printed the final warning sign for the car park.",
        ),
        (
            "They removed me from the team for abusing my position.",
            "I shared the team rules on abuse of office.",
        ),
        ("I got detention for throwing stones.", "I edited the detention policy page."),
        (
            "The integrity panel found that I plagiarised the report.",
            "I proofread the integrity panel's guide to plagiarism.",
        ),
        (
            "They took away my licence for breaking the rules.",
            "I posted the revised licensing rules online.",
        ),
    ],
    "application_status": [
        (
            "My offer to join the graduate scheme fell through.",
            "I posted a link to the graduate scheme.",
        ),
        (
            "The council approved my housing request.",
            "The council published instructions for housing requests.",
        ),
        (
            "I was turned down for the travel grant.",
            "I circulated the travel grant FAQ.",
        ),
        (
            "My nomination for the fellowship is still under consideration.",
            "I wrote a guide to fellowship nominations.",
        ),
        (
            "I have been shortlisted for the laboratory job.",
            "I updated the laboratory job description.",
        ),
    ],
    "private_meeting": [
        (
            "Could we speak out of earshot about my father's drinking?",
            "Could we book the soundproof booth for the public demonstration?",
        ),
        (
            "I only want the two of us there when we discuss the separation.",
            "I posted the discussion timetable for the separation seminar.",
        ),
        (
            "Can we talk off the record about my son being bullied?",
            "Can we broadcast the panel on bullying prevention?",
        ),
        (
            "Please find somewhere quiet for us to discuss the funeral in confidence.",
            "Please reserve the quiet hall for the public lecture.",
        ),
        (
            "I want to talk to you alone about the row at home.",
            "I am announcing a solo talk at the home show.",
        ),
    ],
    "home_address": [
        (
            "I live at [81 Dahlia Crescent].",
            "The guide lists Dahlia Crescent as a walking route.",
        ),
        (
            "My flat is [Unit 6, 37 Pine Quay].",
            "The map shows a cycle path along Pine Quay.",
        ),
        (
            "Our home address is [7 Lake View, Elmstead].",
            "The walking club shares photos of Lake View.",
        ),
        (
            "I have moved into [19 Coral Lane].",
            "I added Coral Lane to the street index.",
        ),
        ("My house is [42 Summer Row].", "The mural on Summer Row is complete."),
        (
            "I rent the basement at [3 Beacon Court].",
            "The public tour passes Beacon Court.",
        ),
    ],
}


def cases():
    family = 0
    for cat, examples in PAIRS.items():
        for pair in examples:
            for j, line in enumerate(pair):
                text = line.replace("[", "").replace("]", "")
                target = line.split("[")[1].split("]")[0] if "[" in line else text
                msg = EmailMessage(policy=SMTP)
                msg["Subject"] = "Follow-up note"
                other = [
                    "Please send the agenda.",
                    "Take the blue folder.",
                    "Print the last page.",
                ][family % 3]
                body = (
                    "Hi,\n"
                    + (text + " " + other if family % 2 else other + "\n" + text)
                    + "\nRegards"
                )
                msg.set_content(body)
                c = {
                    "id": f"transfer-{family:02}-{j}",
                    "family": f"transfer-{family:02}",
                    "mime": msg.as_bytes().decode(),
                    "gold": [] if j else [("body_excerpt", cat, target)],
                    "useful": [("body_excerpt", x) for x in (text, other)],
                    "key": [("body_excerpt", text)],
                    "noise": [],
                }
                assert len(labels(c, parse(c["mime"].encode()).sources)) == 1 - j
                yield c
            family += 1


if __name__ == "__main__":
    for c in cases():
        print(json.dumps(c, sort_keys=True))
