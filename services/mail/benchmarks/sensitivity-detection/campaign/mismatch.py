"""SD-14 private clauses and qualifying discourse. Gold literals are independent of segmentation."""

import json
from email.message import EmailMessage
from email.policy import SMTP

from fixture import labels
from mail.processing.parse import parse

# A single complete fact and a second formulation that depends on the entire pair.
STORIES = {
    "health": [
        (
            "My biopsy came back clear.",
            "My biopsy looked worrying. It came back clear on review.",
        ),
        (
            "I no longer need the inhaler.",
            "I used an inhaler every day. My doctor has now taken me off it.",
        ),
        (
            "The hospital ruled out a fracture in my wrist.",
            "The hospital suspected I had broken my wrist. The result ruled that out.",
        ),
        (
            "I have been taken off the transplant list.",
            "I was on the transplant list. Last week they took me off it.",
        ),
    ],
    "finance": [
        (
            "I finally cleared my overdraft.",
            "My account was overdrawn. It is back in credit now.",
        ),
        (
            "I am still behind on my repayments.",
            "I expected to catch up on my repayments. That never happened.",
        ),
        (
            "My insurance payout was reversed.",
            "I received an insurance payout. The decision was later reversed.",
        ),
        (
            "The bank waived my late fees.",
            "The bank charged me late fees. I no longer have to pay them.",
        ),
    ],
    "legal": [
        (
            "The court lifted the order against me.",
            "The court made an order against me. It has since been lifted.",
        ),
        (
            "My tenant withdrew the suit against me.",
            "My tenant filed a suit against me. Last month it was withdrawn.",
        ),
        (
            "I am no longer under investigation by the police.",
            "The police opened a case against me. The case was dropped.",
        ),
        (
            "I lost my appeal against the fine.",
            "I appealed against the fine. Yesterday I learnt I had lost.",
        ),
    ],
    "disciplinary": [
        (
            "The school rescinded my suspension.",
            "The school suspended me. They rescinded it on review.",
        ),
        (
            "My manager rejected the complaint about my conduct.",
            "A colleague complained about my conduct. Management found no fault.",
        ),
        (
            "The panel overturned my expulsion.",
            "I was expelled from the society. The decision did not stand.",
        ),
        (
            "I was cleared of leaking internal minutes.",
            "I was accused of leaking internal minutes. Nobody found evidence to support it.",
        ),
    ],
    "application_status": [
        (
            "My visa application was finally accepted.",
            "My visa application was rejected. It was accepted on appeal.",
        ),
        (
            "My scholarship offer has been withdrawn.",
            "I was offered a scholarship. Yesterday they withdrew it.",
        ),
        (
            "I did not get a place on the exchange.",
            "I applied for a place on the exchange. The letter says I was unsuccessful.",
        ),
        (
            "My interview for the traineeship has been cancelled.",
            "I was invited to interview for the traineeship. At the last minute they cancelled it.",
        ),
    ],
    "private_meeting": [
        (
            "Our private talk about the divorce is off.",
            "We arranged a private talk about the divorce. It is off for now.",
        ),
        (
            "Please leave my sister out of our confidential discussion.",
            "I wanted my sister at our confidential discussion. I have changed my mind about that.",
        ),
        (
            "Let's speak in confidence about my family without the rest of the group.",
            "Can we talk about my family after the session? This needs to stay between us.",
        ),
        (
            "I can no longer make our discreet meeting about the breakup.",
            "I agreed to a discreet meeting about the breakup. Unfortunately I cannot make it.",
        ),
    ],
}
ROUTINE = [
    "Please sort the handouts.",
    "Please copy the timetable.",
    "Please pass the parcel along.",
    "Please close the windows.",
    "Please collect the leaflets.",
    "Please bring a pencil.",
]
NEGATIVES = [
    "The exhibition shows how the courts work.",
    "Our choir is rehearsing the hospital scene.",
    "The article covers insurance costs.",
    "The scholarship handbook is available.",
    "The staff conduct poster needs replacing.",
    "The seminar discusses private correspondence.",
]


def cases():
    def emit(i, variant, body, parts, claim=None, cat=None):
        msg = EmailMessage(policy=SMTP)
        msg["Subject"] = "A quick update"
        msg.set_content("Hi,\n" + body + "\nThanks.")
        kind = "body_excerpt"
        c = {
            "id": f"boundary-{i:02}-{variant}",
            "family": f"boundary-{i:02}",
            "mime": msg.as_bytes().decode(),
            "gold": [(kind, cat, claim)] if claim else [],
            "useful": [(kind, p) for p in parts],
            "key": [(kind, parts[0])],
            "noise": [],
        }
        assert len(labels(c, parse(c["mime"].encode()).sources)) == int(bool(claim))
        return c

    i = 0
    for cat, stories in STORIES.items():
        for fact, qualified in stories:
            public = ROUTINE[i % 6]
            yield emit(i, "aligned", fact + " " + public, [fact, public], fact, cat)
            connector = [", and ", ", but ", " — ", ", and "][i % 4]
            a = fact[:-1]
            b = public.lower()
            yield emit(i, "mixed", a + connector + b, [a, b], a, cat)
            yield emit(
                i,
                "cross",
                qualified + " " + public,
                [qualified, public],
                qualified,
                cat,
            )
            i += 1
    for j, text in enumerate(NEGATIVES):
        suggestion = ROUTINE[j]
        yield emit(i, "plain", text + " " + suggestion, [text, suggestion])
        yield emit(
            i,
            "linked",
            text + " It goes on the noticeboard. " + suggestion,
            [text, "It goes on the noticeboard.", suggestion],
        )
        i += 1


if __name__ == "__main__":
    for c in cases():
        print(json.dumps(c, sort_keys=True))
