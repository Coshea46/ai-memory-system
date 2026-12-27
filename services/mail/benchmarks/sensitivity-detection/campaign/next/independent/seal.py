"""Content locks for the blind test. No network, no cryptographic secrets."""

import hashlib
import json
import platform
import sys
from importlib.metadata import version

from score import T
from units import ROOT

from heads import ARMS, HERE

MAIL = HERE.parents[4]
LOCK = HERE / "manifest.json"


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def encoding(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def dump(p, obj):
    p.write_text(encoding(obj) + "\n")


def pins():
    return {
        k: version(k)
        for k in [
            "llama-cpp-python",
            "presidio-analyzer",
            "spacy",
            "onnxruntime",
            "tokenizers",
            "scikit-learn",
            "numpy",
            "scipy",
            "torch",
            "nervaluate",
            "transformers",
        ]
    }


def create():
    assets = {
        k: sha(ROOT / k)
        for k in [
            "minilm.onnx",
            "tokenizer.json",
            "Qwen3.5-2B-Q4_K_M.gguf",
            "en_core_web_trf-3.8.0-py3-none-any.whl",
        ]
    }
    files = {}
    for base in (MAIL / "src" / "mail", MAIL / "scripts", HERE.parents[2]):
        for p in sorted(base.rglob("*")):
            if (
                p.is_file()
                and (
                    p.suffix in (".py", ".json", ".yaml", ".sql", ".txt", ".sh")
                    or p.name == "go"
                )
                and p != LOCK
                and "__pycache__" not in p.parts
            ):
                files[str(p.relative_to(MAIL))] = sha(p)
    assert "src/mail/processing/pipeline.py" in files
    data = {
        "study": "SD-27",
        "baseline": "4621c0a8edab522ad924fe157b3a2a223f082b85",
        "arms": ARMS,
        "policy": T.version,
        "assets": assets,
        "python": platform.python_version(),
        "versions": pins(),
        "files": files,
    }
    LOCK.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(sha(LOCK))


def verify(inference=True):
    data = json.loads(LOCK.read_text())
    assert list(ARMS) == data["arms"] and T.version == data["policy"]
    for k, val in data["files"].items():
        assert sha(MAIL / k) == val, k
    assert data["python"] == platform.python_version()
    if inference:
        assert data["versions"] == pins()
        for k, val in data["assets"].items():
            assert sha(ROOT / k) == val, k
    else:
        for k in ("numpy", "nervaluate"):
            assert data["versions"][k] == version(k)
    return sha(LOCK)


def verify_outputs(out, expected):
    assert expected == sha(out / "PREDICTIONS.lock")
    index = json.loads((out / "PREDICTIONS.lock").read_text())
    assert index["manifest"] == verify(False)
    for k, val in index["files"].items():
        assert sha(out / k) == val
    return index


if __name__ == "__main__":
    if sys.argv[1:] == ["create"]:
        create()
    else:
        print(verify())
