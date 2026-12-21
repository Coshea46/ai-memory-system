"""Private, write-once configuration loaded at Gateway startup."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"


@dataclass(frozen=True, repr=False)
class Config:
    owner: str
    integrations: dict[str, str]
    mail_secret: str
    db: Path
    origin: str = "https://localhost"
    mail_url: str = "http://mail:8000"

    def __post_init__(self):
        if not isinstance(self.integrations, dict) or any(
            not re.fullmatch(ID_PATTERN, key) for key in self.integrations
        ):
            raise ValueError("Invalid integration ID")
        keys = [self.owner, self.mail_secret, *self.integrations.values()]
        if any(
            not isinstance(key, str) or not re.fullmatch(r"[!-~]{32,256}", key)
            for key in keys
        ) or len(set(keys)) != len(keys):
            raise ValueError("Supply separate, strong bearer credentials")
        for base in (self.origin, self.mail_url):
            parts = urlsplit(base)
            if (
                not parts.hostname
                or parts.username is not None
                or parts.scheme not in ("http", "https")
                or base != f"{parts.scheme}://{parts.netloc}"
            ):
                raise ValueError("Expected a single origin without a path")
        if not self.origin.startswith("https://"):
            raise ValueError("The private Gateway origin must use HTTPS")

    @classmethod
    def load(cls):
        auth_file = Path(os.getenv("GATEWAY_AUTH_FILE", "/run/secrets/gateway_auth"))
        secret_file = Path(os.getenv("MAIL_SECRET_FILE", "/run/secrets/mail_secret"))
        try:
            auth = json.loads(auth_file.read_text())
            return cls(
                owner=auth["owner"],
                integrations=auth["integrations"],
                mail_secret=secret_file.read_text().strip(),
                db=Path(os.getenv("GATEWAY_DB", "/data/gateway.sqlite3")),
                origin=os.getenv("GATEWAY_ORIGIN", "https://localhost"),
                mail_url=os.getenv("MAIL_URL", "http://mail:8000"),
            )
        except (ValueError, TypeError, KeyError, OSError):
            raise RuntimeError("Check Gateway secret files and origins") from None
