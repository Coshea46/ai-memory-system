"""Run explicitly online before experiments. Store only verified public checkpoints."""

import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve

REVISIONS = {
    "small": "b5d42bf7dc7d01c40304ae4ed43c2f13c325a75b",
    "base": "07d99c0ba5d15cb3b24e0a236fa99bdd4ef87a5c",
}
HASHES = {
    "gliner2.5-small-v1/README.md": "49de8b61fe489aea51f3f84642be37495d1a29cff673a7b5b2db1c55784afc4a",
    "gliner2.5-small-v1/config.json": "1b4e63ac964dc4204165bd1420735cd4c2e4bce97394d0b69fa3f7ea192a8e97",
    "gliner2.5-small-v1/encoder_config/config.json": "db837d0dc587f5858687ef860c1f400de10f3c3e44f88daef8cbda80d74e4c9c",
    "gliner2.5-small-v1/model.safetensors": "4ee982787ace270d4bf15dbcb28ced38e0aa201372347114ceedd6336055de2b",
    "gliner2.5-small-v1/tokenizer.json": "cbc8ae6037812709c9c26f2a160f8dc48b0440bcb79c8141804259ae2d6adac3",
    "gliner2.5-small-v1/tokenizer_config.json": "0bf3ea0873234bd9bfdd3853c440395009ac6365a925b91654daed5396d655e1",
    "gliner2.5-base-v1/README.md": "906a32df0f0e1b252c46c564e2befcf597280f589b7404d480b4ce9dff251034",
    "gliner2.5-base-v1/config.json": "d6b515c21ae2100c12267fb42a3f02c1e99ad87580366aebedb161efd74441c7",
    "gliner2.5-base-v1/encoder_config/config.json": "d36a845b9f25dcaf1ec45a1c4bdf65ea4ac20596537e14530ec9f660a63aeca4",
    "gliner2.5-base-v1/model.safetensors": "7274094de2e0c2a37a386f55fc4e23061a954da5bd7a335e7dfe56f2743c277a",
    "gliner2.5-base-v1/tokenizer.json": "cbc8ae6037812709c9c26f2a160f8dc48b0440bcb79c8141804259ae2d6adac3",
    "gliner2.5-base-v1/tokenizer_config.json": "0bf3ea0873234bd9bfdd3853c440395009ac6365a925b91654daed5396d655e1",
}


def verify(path, digest):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("wrong asset digest")


def checkpoint(models, size, install=False):
    name = f"gliner2.5-{size}-v1"
    for rel, digest in HASHES.items():
        if not rel.startswith(name + "/"):
            continue
        path = models / rel
        if install and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=path.parent) as tmp:
                part = Path(tmp) / "download"
                urlretrieve(
                    f"https://huggingface.co/fastino/{name}/resolve/{REVISIONS[size]}/{rel.split('/', 1)[1]}",
                    part,
                )
                verify(part, digest)
                part.replace(path)
        verify(path, digest)
    return models / name


if __name__ == "__main__":
    for size in REVISIONS:
        checkpoint(Path(sys.argv[1]), size, True)
