"""Explicit asset installation. Imported code never initiates a download."""

import hashlib
import os
from pathlib import Path

from .records import SetupError

QWEN = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
SPACY = "en_core_web_sm-3.8.0"
WHEEL = SPACY + ".whl"
ASSETS = {
    QWEN: (
        "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/"
        "91cad51170dc346986eccefdc2dd33a9da36ead9/" + QWEN,
        1117320736,
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    WHEEL: (
        "https://github.com/explosion/spacy-models/releases/download/"
        + SPACY
        + "/"
        + SPACY
        + "-py3-none-any.whl",
        12806118,
        "1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85",
    ),
}


def cpu_threads() -> int:
    """Shared CPU budget for each of the two local inference runtimes."""
    try:
        value = int(os.getenv("MAIL_CPU_THREADS", "2"))
        if 1 <= value <= 16:
            return value
    except ValueError:
        pass
    raise SetupError("MAIL_CPU_THREADS must be an integer between 1 and 16")


def check_assets(directory: Path, verify: bool = False) -> None:
    for name, (_, size, digest) in ASSETS.items():
        try:
            asset = directory / name
            if asset.stat().st_size != size:
                raise SetupError(f"Wrong size for {name}")
            if verify:
                with asset.open("rb") as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                        raise SetupError(f"Invalid checksum for {name}")
        except OSError:
            raise SetupError(
                f"Missing or unreadable {name}. Run mail.processing.setup"
            ) from None
