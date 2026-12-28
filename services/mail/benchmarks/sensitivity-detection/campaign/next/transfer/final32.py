"""Join unchanged heads with thresholds chosen on C and H."""

import json
import sys
from pathlib import Path

from intake import data
from select30 import spec


def create(root, name, cut):
    ref = next(data(root / "blend" / "pool-trim-10-balanced-75" / "config.jsonl"))
    opt = spec(root, "validated/" + ref["unit"])
    opt["fusion"] = {
        "features": spec(root, "edge-middle/" + ref["edges"]),
        "weight": ref["weight"],
        "cuts": ref["cuts"][cut],
        "rule": cut,
    }
    sec = spec(root, "edge-middle/secret-shapeaug-9-transition", "category", 0.02)
    return {
        name: {"models": {"claim": opt, "secret": sec}, "roles": True, "bridge": True}
    }


if __name__ == "__main__":
    for arm, cut in [("blend", "category"), ("narrow", "f1")]:
        root = Path(sys.argv[1])
        with (root / (arm + ".json")).open("x") as f:
            print(json.dumps(create(root, arm, cut), sort_keys=True, indent=2), file=f)
