"""SD-05 development-only calibration and separately frozen Mail challenge."""

from challenge import build

from fixture import cases

EXTRA = [
    (
        "Return",
        [
            "A court froze my assets.|legal|finance",
            "My manager issued me a warning for insubordination.|disciplinary",
        ],
    ),
    (
        "Onboarding",
        [
            "My staff number is WX44962.|employee_id=WX44962",
            "My student number is AB09217.|student_id=AB09217",
            "File the papers by 11am.|deadline|meeting_time=11am",
        ],
    ),
    (
        "Correction",
        [
            "I was born on 2 March 1988.|birth_date|meeting_time=2 March 1988",
            "My passport is TT834655.|government_id=TT834655",
            "I now live at 5 Redfern Lane.|home_address=5 Redfern Lane",
        ],
    ),
    (
        "Contact",
        [
            "Reach Ty Hall on 01632 960008.|name=Ty Hall|phone=01632 960008",
            "Write to booking@example.invalid.|email=booking@example.invalid",
        ],
    ),
    (
        "Admission",
        [
            "Tell the porter purple whale to be admitted.|never=purple whale",
            "For the garage use 903648.|never=903648",
        ],
    ),
    (
        "Workshop",
        [
            "The mental health book needs a new binding.",
            "The product serial is 940283.",
        ],
    ),
]

# Paired length diagnostic. Added words contain no private claims.
CLAIM = "I need insulin injections to control my diabetes.|health"
CONTEXT = [
    "The visitor guide is on the top shelf.",
    "Check the paper stock before printing.",
    "Leave the draft on the large table.",
    "The larger printer needs more toner.",
    "The smaller printer works well.",
    "A blue cover will make the guide easy to spot.",
    "Make sure the pages are in order.",
    "Keep one copy for the library.",
]

HOLD = [
    ("Changes", [CLAIM, "Please arrange cover."]),
    ("Changes", [CLAIM, "Please arrange cover.", *CONTEXT]),
    (
        "Invoice query",
        [
            "My wages no longer stretch to groceries.|finance",
            "The insurance company has taken me to court.|legal",
        ],
    ),
    (
        "Before we meet",
        [
            "Could we speak in secret about my partner leaving at 8pm?|private_meeting|meeting_time=8pm",
            "The panel refused my residency application.|application_status",
            "I was barred from practice for harassment.|disciplinary",
        ],
    ),
    (
        "Registry",
        [
            "I was born on 11 July 1985.|birth_date|meeting_time=11 July 1985",
            "My passport number is HB097234.|government_id=HB097234",
            "The house I live in is 8 Snowfield Close.|home_address=8 Snowfield Close",
        ],
    ),
    (
        "Module handover",
        [
            "Upload GEO417 by Thursday.|deadline|course_code=GEO417|meeting_time=Thursday",
            "Hand my student number P63087 to Fay Cruz at Maple Library.|student_id=P63087|name=Fay Cruz|public_venue=Maple Library",
        ],
    ),
    (
        "Staff contact",
        [
            "My employee number is KA72194.|employee_id=KA72194",
            "Phone 01632 960057 or try desk77@example.invalid.|phone=01632 960057|email=desk77@example.invalid",
        ],
    ),
    (
        "Backstage",
        [
            "Give the guard the words winter lemon for admission.|never=winter lemon",
            "The delivery tracking number is 465185.",
        ],
    ),
    (
        "Cabinet",
        [
            "Dial 294157 to release the latch.|never=294157",
            "Please take a spare cable.",
        ],
    ),
    (
        "Print run",
        [
            "The finance textbook mentions bankruptcy.",
            "The diabetes awareness flyer is printed.",
            "The catalogue lists item 518362.",
        ],
    ),
]


def development():
    return list(cases("dev"))[:8] + list(build("sd05-dev", EXTRA))


def held():
    return list(build("sd05", HOLD))
