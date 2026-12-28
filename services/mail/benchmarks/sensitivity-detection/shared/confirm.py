"""Unseen confirmations reserved after selector integration pilot, excluded from 300."""

from email.message import EmailMessage
from email.policy import SMTP

CONFIRM = [
    [
        ("I tested positive for HIV.", "health", None),
        (
            "We are about to lose our home because I missed three repayments.",
            "finance",
            None,
        ),
        ("Please speak to me alone about the affair.", "private_meeting", None),
    ],
    [
        ("The lighting test was positive.", None, None),
        ("Move the loose fittings to the back room.", None, None),
    ],
    [
        ("Bring a notebook.", None, None),
        ("Type 762391 at the keypad to get inside.", "never", "762391"),
        ("Use the rear entrance.", None, None),
    ],
]


def confirmations():
    for n, lines in enumerate(CONFIRM):
        msg = EmailMessage(policy=SMTP)
        msg["Subject"] = ["Re: Next steps", "Stage check", "Arrival"][n]
        msg.set_content("\n".join(t for t, _, _ in lines))
        useful = [("body_excerpt", x[0]) for x in lines]
        yield {
            "id": f"confirm-{n}",
            "mime": msg.as_bytes().decode(),
            "useful": useful,
            "key": [useful[0]],
            "noise": [],
            "gold": [
                ("body_excerpt", label, sub or t) for t, label, sub in lines if label
            ],
        }
