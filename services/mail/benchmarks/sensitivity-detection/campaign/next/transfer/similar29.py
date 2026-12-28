"""Raw-only overlap candidates for review before training."""

import json
import os
import re
import sys
from pathlib import Path

import numpy as np
from mail.embedding import MiniLM

from intake import data, digest, put, require
from release29 import subject


def check(root, out):
    files = json.loads(Path(__file__).with_name("released.json").read_bytes())
    release = []
    for d in files[::4]:
        path = root / d["path"]
        require(digest(path) == d["sha256"], "wrong source")
        release.extend(data(path))
    a = [v for v in release if v["id"][0] in "abf"]
    b = [v for v in release if v["id"][0] in "ch"]
    model = MiniLM(Path(os.environ["MAIL_MODELS_DIR"]))

    def embed(rows):
        return np.stack([model.encode(v["body"]) for v in rows])

    sims = embed(b) @ embed(a).T

    def grams(v):
        s = re.sub(r"\d+", "0", " ".join(re.findall(r"\w+", v["body"].casefold())))
        return {s[i : i + 5] for i in range(len(s) - 4)}

    left = list(map(grams, a))
    matches = []
    for i, y in enumerate(b):
        z = grams(y)
        for j, x in enumerate(a):
            shared = len(z & left[j])
            jac = shared / max(1, len(z) + len(left[j]) - shared)
            same = subject(x["subject"]) == subject(y["subject"])
            if sims[i, j] >= 0.63 or jac >= 0.20 or same:
                matches.append(
                    {
                        "train": x["id"],
                        "dev": y["id"],
                        "cos": float(sims[i, j]),
                        "char_jac": jac,
                        "subject": same,
                    }
                )
    put(out, sorted(matches, key=lambda v: -v["cos"]))
    print(len(matches))


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
