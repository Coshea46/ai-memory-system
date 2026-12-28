"""Online setup for public Apache-2.0 classifier assets only."""

import hashlib
import sys
import time
from pathlib import Path
from urllib.request import urlretrieve

PINS = {
    "edge": (
        "knowledgator/gliclass-instruct-edge-v1.0",
        "727be8a417f6a7718e591b025e07054c146d8139",
    ),
    "base": (
        "knowledgator/gliclass-instruct-base-v1.0",
        "4f6a108b08a5537f395521d19b5073e197923dd3",
    ),
    "xsmall": (
        "cross-encoder/nli-deberta-v3-xsmall",
        "a150876415327c80daeff35ca6f68f5ed8cf5c24",
    ),
    "small": (
        "cross-encoder/nli-deberta-v3-small",
        "fa2804872c3b4bd748f38c0185cc85775361e735",
    ),
}
FILES = [
    "README.md",
    "config.json",
    "added_tokens.json",
    "special_tokens_map.json",
    "spm.model",
    "tokenizer.json",
    "tokenizer_config.json",
    "model.safetensors",
]


def fetch(item):
    name, f = item
    remote, sha = PINS[name]
    dest = Path(sys.argv[1]) / name / f
    dest.parent.mkdir(parents=True, exist_ok=True)
    for i in range(3):
        try:
            if not dest.exists():
                tmp = dest.with_suffix(dest.suffix + ".part")
                urlretrieve(f"https://huggingface.co/{remote}/resolve/{sha}/{f}", tmp)
                tmp.replace(dest)
            with dest.open("rb") as data:
                return (
                    hashlib.file_digest(data, "sha256").hexdigest()
                    + "  "
                    + name
                    + "/"
                    + f
                )
        except OSError:
            if i == 2:
                raise
            time.sleep(2)


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(4) as pool:
        for row in pool.map(fetch, [(n, f) for n in PINS for f in FILES]):
            print(row, flush=True)
