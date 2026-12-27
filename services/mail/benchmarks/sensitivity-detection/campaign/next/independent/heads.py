"""Freeze existing fitted heads as plain JSON. Loading predictions never calls fit."""

import json
from pathlib import Path

import models
import numpy as np
from approach import Trial
from claim import Head
from improved import Improved
from refinement import ObjectGate
from secure import Secret
from sklearn.linear_model import LogisticRegression
from units import ROOT
from worker_testbed import Scan

HERE = Path(__file__).resolve().parent
ARMS = (
    "fixed",
    "mini+access",
    "joined",
    "category",
    "conservative",
    "anchors",
    "joint",
    "main",
)


def archive(key, estimators):
    data = [
        {
            "coef": m.coef_.tolist(),
            "intercept": m.intercept_.tolist(),
            "classes": m.classes_.tolist(),
        }
        for m in estimators
    ]
    (HERE / (key + ".json")).write_text(
        json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n"
    )


def load(key):
    result = []
    for item in json.loads((HERE / (key + ".json")).read_text()):
        m = LogisticRegression()
        m.coef_ = np.asarray(item["coef"])
        m.intercept_ = np.asarray(item["intercept"])
        m.classes_ = np.asarray(item["classes"])
        m.n_features_in_ = m.coef_.shape[1]
        result.append(m)
    return result


def scanner(arm, encoder):
    from unittest.mock import patch

    assert arm in ARMS
    models.mini = lambda: encoder
    if arm == "main":
        return None
    if arm == "fixed":
        return Scan("fixed", encoder)
    if arm == "mini+access":
        m = models.Linear.__new__(models.Linear)
        m.clf = load("linear")
        with patch("worker_testbed.load", return_value=m):
            return Scan(arm, encoder)
    h = Head.__new__(Head)
    h.method = "join"
    h.mode = "cues"
    h.models = load("cue")
    secret = Secret.__new__(Secret)
    secret.model = load("secret")[0]
    ob = ObjectGate.__new__(ObjectGate)
    ob.full = True
    ob.model = load("object")[0]
    with (
        patch("approach.Head", return_value=h),
        patch("approach.Secret", return_value=secret),
        patch("refinement.ObjectGate", return_value=ob),
    ):
        if arm == "joint":
            return Improved("joint", encoder)
        return Trial(arm, HERE.parent, encoder)


if __name__ == "__main__":
    from deck import cases
    from mail.embedding import MiniLM
    from mail.processing.parse import parse

    encoder = MiniLM(ROOT)
    models.mini = lambda: encoder
    archive("linear", models.Linear().clf)
    archive("cue", Head("join/cues/rich").models)
    archive("secret", [Secret().model])
    archive("object", [ObjectGate(True).model])
    checks = cases("calibrate")[::7]
    for arm in ARMS[:-1]:
        a = scanner(arm, encoder)
        if arm in ("fixed", "mini+access"):
            b = Scan(arm, encoder)
        elif arm == "joint":
            b = Improved(arm, encoder)
        else:
            b = Trial(arm, HERE.parent, encoder)
        for c in checks:
            s = parse(c["mime"].encode()).sources
            assert a(s) == b(s)
        assert a.trace == b.trace
        print(arm, len(checks), "identical", flush=True)
