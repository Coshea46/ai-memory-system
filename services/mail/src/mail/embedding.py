"""Explicit installation and strictly local, bounded MiniLM encoding."""

import hashlib
import os
import sys
import threading
import urllib.request
from pathlib import Path

import numpy as np

from .processing import SetupError
from .processing.assets import cpu_threads

MODEL = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FILES = {
    "minilm.onnx": (
        "onnx/model.onnx",
        "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
}


def verify(path, digest):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise SetupError("Invalid MiniLM asset")


def install(directory):
    directory.mkdir(exist_ok=True, parents=True)
    for name, (remote, digest) in FILES.items():
        temp = directory / (name + ".part")
        url = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{MODEL}/{remote}"
        urllib.request.urlretrieve(url, temp)
        verify(temp, digest)
        os.replace(temp, directory / name)


class MiniLM:
    def __init__(self, directory: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, (_, digest) in FILES.items():
            verify(directory / name, digest)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = cpu_threads()
        opts.inter_op_num_threads = 1
        self.model = ort.InferenceSession(
            str(directory / "minilm.onnx"), opts, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.lock = threading.Lock()

    def encode(self, text):
        with self.lock:
            # Encode each visible passage independently of other documents.
            tokens = self.tokenizer.encode(text)
            # Pool across all windows so a useful sentence near the end
            # of a long passage also contributes to its vector.
            total = self._pool(tokens)
            for window in tokens.overflowing:
                total += self._pool(window)
            return (total / max(np.linalg.norm(total), 1e-9)).astype("<f4")

    def _pool(self, tokens):
        ids = np.array([tokens.ids], dtype=np.int64)
        mask = np.array([tokens.attention_mask], dtype=np.int64)
        vectors = self.model.run(
            None,
            {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            },
        )[0]
        return (vectors * mask[:, :, None]).sum(axis=1)[0]


if __name__ == "__main__":
    install(Path(sys.argv[1]))
