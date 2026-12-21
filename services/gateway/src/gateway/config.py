"""Private, write-once configuration loaded at Gateway startup."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"
ADMIN_PORT = 8000
MCP_PORT = 8001


@dataclass(frozen=True, repr=False)
class Config:
    owner: str | None
    integrations: dict[str, str]
    mail_secret: str
    db: Path
    origin: str = "https://localhost"
    mail_url: str = "http://mail:8000"
    login: str = ""
    mcp_origin: str = ""
    mode: str = "serve"

    def __post_init__(self):
        if not isinstance(self.integrations, dict) or any(
            not re.fullmatch(ID_PATTERN, key) for key in self.integrations
        ):
            raise ValueError("Invalid integration ID")
        keys = [self.mail_secret, *self.integrations.values()]
        if self.owner is not None:
            keys.append(self.owner)
        if any(
            not isinstance(key, str) or not re.fullmatch(r"[!-~]{32,256}", key)
            for key in keys
        ) or len(set(keys)) != len(keys):
            raise ValueError("Supply separate, strong bearer credentials")
        for base in (self.origin, self.mail_url, self.mcp_origin or self.origin):
            parts = urlsplit(base)
            if (
                not parts.hostname
                or parts.username is not None
                or parts.scheme not in ("http", "https")
                or base != f"{parts.scheme}://{parts.netloc}"
                or not re.fullmatch(r"[!-~]+", base)
                or parts.port == 0
            ):
                raise ValueError("Expected a single origin without a path")
        if not self.origin.startswith("https://"):
            raise ValueError("The private Gateway origin must use HTTPS")
        if self.mode == "serve":
            if not re.fullmatch(r"[!-~]{1,320}", self.login) or "," in self.login:
                raise ValueError("Specify one exact Tailscale login")
            if (
                not self.mcp_origin.startswith("https://")
                or self.mcp_origin == self.origin
            ):
                raise ValueError("Specify an independent HTTPS origin for MCP")
        elif self.mode != "test" or not self.owner:
            raise ValueError("Unknown Gateway authentication mode")

    @classmethod
    def load(cls):
        # The image always starts in Serve mode. The test fixture can only
        # be selected by injecting a Config directly into create_app.
        auth_file = Path(os.getenv("GATEWAY_AUTH_FILE", "/run/secrets/gateway_auth"))
        secret_file = Path(os.getenv("MAIL_SECRET_FILE", "/run/secrets/mail_secret"))
        try:
            auth = json.loads(auth_file.read_text())
            return cls(
                owner=auth.get("owner"),
                integrations=auth["integrations"],
                mail_secret=secret_file.read_text().strip(),
                db=Path(os.getenv("GATEWAY_DB", "/data/gateway.sqlite3")),
                origin=os.environ["GATEWAY_ORIGIN"],
                login=os.environ["GATEWAY_OWNER_LOGIN"],
                mcp_origin=os.environ["GATEWAY_MCP_ORIGIN"],
                mail_url=os.getenv("MAIL_URL", "http://mail:8000"),
            )
        except (AttributeError, ValueError, TypeError, KeyError, OSError):
            raise RuntimeError(
                "Check Gateway secrets, owner login and HTTPS origins"
            ) from None
