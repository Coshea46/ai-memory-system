"""SD-14 frozen boundary control. Scoring never uses these rules to derive gold."""

import re

from units import units

JOIN = re.compile(
    r"^(?:It|They|This|That|These|Those|He|She|We|The (?:decision|offer|result|case|report|complaint|order|warning|claim|letter))\b",
    re.IGNORECASE,
)
BREAK = re.compile(r",\s+(?:and|but|so|yet)\s+|\s+—\s+")


def regroup(sources):
    out = []
    for u in units(sources):
        i = u["source"]
        t = sources[i].text
        if (
            out
            and out[-1]["source"] == i
            and JOIN.match(u["text"])
            and t[out[-1]["end"] : u["start"]] == " "
        ):
            v = out[-1]
            v.update(end=u["end"], text=t[v["start"] : u["end"]])
            continue
        a = u["start"]
        for m in BREAK.finditer(t, u["start"], u["end"]):
            if m.start() > a:
                out.append(dict(u, start=a, end=m.start(), text=t[a : m.start()]))
            a = m.end()
        if u["end"] > a:
            out.append(dict(u, start=a, text=t[a : u["end"]]))
    return out
