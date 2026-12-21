"""Private provider transport. No provider diagnostics escape this boundary."""

import json
import re
from dataclasses import dataclass
from functools import wraps
from typing import NoReturn

import httpx

GRAPH = "https://graph.microsoft.com/v1.0/me"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"


@dataclass(frozen=True)
class Change:
    message_id: str
    revision: str
    received_at: float
    removed: bool = False


@dataclass(frozen=True)
class Page:
    changes: list[Change]
    cursor: str | None
    more: bool
    # Historical work older than this time still awaits discovery of newer
    # references in the same unordered provider window.
    release_since: float | None = None


class ProviderError(Exception):
    def __init__(self, code: str, retry_after: int = 0):
        self.code = code
        self.retry_after = retry_after
        super().__init__(code)


def checked_response(operation):
    """Unexpected, incomplete or malformed responses must not advance the cursor."""

    @wraps(operation)
    def checked(*args, **kwargs):
        try:
            return operation(*args, **kwargs)
        except (
            httpx.HTTPError,
            httpx.InvalidURL,
            OSError,
            OverflowError,
            RecursionError,
            KeyError,
            TypeError,
            AttributeError,
            ValueError,
        ):
            raise ProviderError("transient") from None

    return checked


def field(obj: dict, key: str) -> str:
    value = obj[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value


def tenant_denied(description: str) -> bool:
    return bool(
        re.search(r"\bAADSTS(?:50020|50034|50059|50194|90072|90002)\b", description)
    )


def _failure(response: httpx.Response, body: bytes, operation: str) -> NoReturn:
    status = response.status_code
    if status == 429 or (
        status == 403
        and (b"ratelimitexceeded" in body.lower() or b"quotaExceeded" in body)
    ):
        delay = response.headers.get("Retry-After", "")
        raise ProviderError(
            "rate_limited", int(delay) if delay.isdecimal() and len(delay) < 10 else 60
        )
    if status >= 500 or status in (408, 425):
        raise ProviderError("transient")
    if operation == "authorize":
        if tenant_denied(body.decode(errors="ignore")):
            raise ProviderError("unsupported_tenant")
        raise ProviderError("authorization_failed")
    if status in (401, 403) or operation == "refresh":
        raise ProviderError("reconnect_required")
    if (operation == "cursor" and status in (400, 404, 410)) or (
        operation == "read" and status == 410
    ):
        raise ProviderError("stale_cursor")
    if operation == "message" and status == 404:
        raise ProviderError("removed")
    raise ProviderError("permanent")


def request(
    client: httpx.Client,
    url: str,
    *,
    operation: str = "read",
    token: str | None = None,
    form: dict | None = None,
    params: dict | None = None,
    limit: int = 2 << 20,
    binary: bool = False,
) -> dict | bytes:
    headers = {"Accept-Encoding": "identity"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if url.startswith("https://graph.microsoft.com/"):
        headers["Prefer"] = 'IdType="ImmutableId", odata.maxpagesize=100'
    with client.stream(
        "POST" if form else "GET",
        url,
        headers=headers,
        params=params,
        data=form,
        follow_redirects=False,
        timeout=10,
    ) as response:
        body = bytearray()
        for chunk in response.iter_bytes(chunk_size=65536):
            if not response.is_success and len(body) >= 65536:
                break
            if len(body) + len(chunk) > limit:
                raise ProviderError("permanent")
            body.extend(chunk)
        if not response.is_success:
            _failure(response, bytes(body), operation)
        if response.status_code != 200 or not body:
            raise ProviderError("transient")
        if binary:
            return bytes(body)
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ProviderError("transient")
        return data
