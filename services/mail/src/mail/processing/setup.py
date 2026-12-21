"""Install pinned Qwen and spaCy weights during explicit setup."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from .assets import ASSETS, check_assets
from .records import SetupError


def install(directory: Path) -> None:
    directory.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=directory) as temp:
        for name, (url, size, _) in ASSETS.items():
            print(f"Fetching {name}", flush=True)
            with (
                urlopen(url, timeout=120) as source,
                (Path(temp) / name).open("wb") as dest,
            ):
                while block := source.read(1024 * 1024):
                    if dest.write(block) != len(block) or dest.tell() > size:
                        raise SetupError(f"Unexpected file length for {name}")
        check_assets(Path(temp), verify=True)
        for name in ASSETS:
            (Path(temp) / name).replace(directory / name)
        print("Verified and installed Mail inference assets")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory", type=Path)
    install(args.parse_args().directory)
