"""Generate distinct local secrets without printing or replacing them."""

import json
import os
import secrets
from pathlib import Path


def main():
    os.umask(0o077)
    root = Path("secrets")
    root.mkdir(exist_ok=True, mode=0o700)
    if root.is_symlink() or root.stat().st_mode & 0o077:
        raise SystemExit("Use a private secrets/ directory (mode 0700)")
    files = {
        "mail_secret": secrets.token_urlsafe(48),
        "gateway_auth.json": json.dumps(
            {
                "owner": secrets.token_urlsafe(48),
                "integrations": {"reader": secrets.token_urlsafe(48)},
            },
            indent=2,
        ),
        "registrations.json": json.dumps({"registrations": []}, indent=2),
    }
    for name, data in files.items():
        path = root / name
        try:
            with path.open("x") as stream:
                stream.write(data + "\n")
        except FileExistsError:
            print(f"Keeping existing {path}")
    Path("data/models").mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    main()
