"""Explicit asset installation. Imported code never initiates a download."""

import hashlib
import os
from pathlib import Path

from .records import SetupError

QWEN = "Qwen3.5-2B-Q4_K_M.gguf"
SPACY_PACKAGE = "en_core_web_trf"
SPACY = SPACY_PACKAGE + "-3.8.0"
WHEEL = SPACY + "-py3-none-any.whl"
ASSETS = {
    QWEN: (
        "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/"
        "f6d5376be1edb4d416d56da11e5397a961aca8ae/" + QWEN,
        1280835840,
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ),
    WHEEL: (
        "https://github.com/explosion/spacy-models/releases/download/"
        + SPACY
        + "/"
        + WHEEL,
        457421864,
        "272a31e9d8530d1e075351d30a462d7e80e31da23574f1b274e200f3fff35bf5",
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
