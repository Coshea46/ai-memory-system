"""One bounded page of reference discovery per call, no durable raw source."""

import base64
import binascii
import json
import math
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from ..processing import MAX_MIME
from .transport import GMAIL, GRAPH, Change, Page, ProviderError, field, request


def _position(cursor: str | None) -> dict:
    try:
        value = json.loads(cursor) if cursor else {}
        if not isinstance(value, dict):
            raise ProviderError("stale_cursor")
        return value
    except ValueError:
        raise ProviderError("stale_cursor") from None


def _ordered(
    changes: list[Change],
    position: dict,
    more: bool,
    release_since: float | None = None,
) -> Page:
    changes.sort(key=lambda item: item.received_at, reverse=True)
    return Page(
        changes, json.dumps(position) if position else None, more, release_since
    )


def _items(response: dict, key: str) -> list:
    values = response.get(key, [])
    if not isinstance(values, list):
        raise ProviderError("transient")
    return values


class Gmail:
    def __init__(self, client: httpx.Client, token: str):
        self.client, self.token = client, token

    def _read(self, path: str, **options):
        return request(self.client, GMAIL + path, token=self.token, **options)

    def fetch(self, message_id: str) -> bytes:
        response = self._read(
            "/messages/" + quote(message_id, safe=""),
            operation="message",
            params={"format": "raw", "fields": "raw"},
            limit=MAX_MIME * 4 // 3 + 4096,
        )
        try:
            raw = field(response, "raw")
            content = base64.b64decode(
                raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True
            )
            if not content or len(content) > MAX_MIME:
                raise ProviderError("permanent")
            return content
        except (KeyError, ValueError, binascii.Error):
            raise ProviderError("permanent") from None

    def _metadata(self, mid: str) -> Change:
        try:
            # The metadata format doesn't guarantee internalDate. Project
            # precisely these three fields, excluding MIME, snippets and headers.
            row = self._read(
                "/messages/" + quote(mid, safe=""),
                operation="message",
                params={"format": "full", "fields": "id,labelIds,internalDate"},
            )
        except ProviderError as exc:
            if exc.code == "removed":
                return Change(mid, mid, 0, True)
            raise
        if field(row, "id") != mid:
            raise ProviderError("transient")
        # Gmail's message ID is immutable. A changed history ID may only
        # represent a read flag or a label, not a new MIME revision.
        return Change(
            mid,
            mid,
            int(row["internalDate"]) / 1000,
            "INBOX" not in row.get("labelIds", []),
        )

    def _history(self, position: dict) -> tuple[dict[str, bool], dict]:
        params = {
            "startHistoryId": position["history"],
            "maxResults": 10,
            "fields": (
                "historyId,nextPageToken,history(messages(id),messagesAdded(message(id)),"
                "messagesDeleted(message(id)),labelsAdded(labelIds,message(id)),"
                "labelsRemoved(labelIds,message(id)))"
            ),
        }
        if "page" in position:
            params["pageToken"] = position["page"]
        data = self._read("/history", params=params, operation="cursor")
        ids = {}
        for event in _items(data, "history"):
            typed = (
                "messagesAdded",
                "labelsAdded",
                "labelsRemoved",
                "messagesDeleted",
            )
            # Gmail can describe changed messages generically. If it has not
            # provided the specific event type, reconcile the current label set.
            if not any(key in event for key in typed):
                for message in _items(event, "messages"):
                    ids[field(message, "id")] = False
            for key in typed:
                for item in _items(event, key):
                    if key.startswith("labels") and "INBOX" not in item["labelIds"]:
                        continue
                    ids[field(item["message"], "id")] = key in (
                        "labelsRemoved",
                        "messagesDeleted",
                    )
        if "nextPageToken" in data:
            return ids, {
                "history": position["history"],
                "page": field(data, "nextPageToken"),
            }
        return ids, {"history": field(data, "historyId")}

    def _snapshot(self, position: dict, since: float, until: float | None):
        if until is None and "anchor" not in position:
            # Capture the high water mark *before* the list, so arrivals during
            # pagination are delivered (possibly twice) by the next poll.
            profile = self._read("/profile", params={"fields": "historyId"})
            position["anchor"] = field(profile, "historyId")
        query = f"after:{max(0, math.floor(since) - 1)}"
        if until is not None:
            query += f" before:{math.ceil(until)}"
        params = {
            "q": query,
            "labelIds": "INBOX",
            "maxResults": 10,
            "fields": "messages(id),nextPageToken,resultSizeEstimate",
        }
        if "page" in position:
            params["pageToken"] = position["page"]
        response = self._read(
            "/messages",
            params=params,
            operation="cursor" if "page" in position else "read",
        )
        if (
            "messages" not in response
            and response.get("resultSizeEstimate") != 0
            and "nextPageToken" not in response
        ):
            raise ProviderError("transient")
        ids = {field(m, "id"): False for m in _items(response, "messages")}
        if "nextPageToken" in response:
            position["page"] = field(response, "nextPageToken")
        elif until is not None:
            position = {}
        else:
            position = {"history": position["anchor"]}
        return ids, position

    def page(
        self, cursor: str | None, since: float, until: float | None = None
    ) -> Page:
        position = _position(cursor)
        # Gmail IDs and pages need not be ordered by receipt time. Walk
        # backwards in windows and release a window only after its last page.
        # Finish any pre-upgrade page token with its original query bounds.
        floor = since
        if until is not None:
            if "window" in position:
                until, span = position.pop("window")
            else:
                span = until - floor if position else 86400
            since = max(floor, until - span)
        continuation = bool(position)
        if "pending" in position:
            ids = position.pop("pending")
        elif "history" in position:
            ids, position = self._history(position)
        else:
            ids, position = self._snapshot(position, since, until)
        changes = []
        # A single history event can contain many messages despite maxResults.
        # Keep just outstanding refs in the continuation so one claim is bounded.
        for mid in list(ids)[:10]:
            item = Change(mid, mid, 0, True) if ids.pop(mid) else self._metadata(mid)
            if item.removed or (
                since <= item.received_at
                and (until is None or item.received_at < until)
            ):
                changes.append(item)
        if ids:
            position["pending"] = ids
        more = bool(ids) or "page" in position
        if until is not None and (more or since > floor):
            if not more:
                # Sparse inboxes and very old custom dates should only cost
                # logarithmically many empty reference scans.
                span = max(86400, span / 2) if continuation else span * 2
                until = since
            position["window"] = [until, span]
            return _ordered(changes, position, True, release_since=until)
        return _ordered(changes, position, more)


def _graph_url(link: str) -> str:
    # Graph requires following absolute next/delta links exactly. Never send a
    # bearer token to another origin, including via a redirect.
    url = httpx.URL(link)
    if (
        url.scheme != "https"
        or url.host != "graph.microsoft.com"
        or url.port is not None
        or url.userinfo
        or url.fragment
        or not url.path.startswith("/v1.0/")
    ):
        raise ProviderError("permanent")
    return link


def _utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat().replace("+00:00", "Z")


class Outlook:
    def __init__(self, client: httpx.Client, token: str):
        self.client, self.token = client, token

    def fetch(self, message_id: str) -> bytes:
        return request(
            self.client,
            GRAPH + "/messages/" + quote(message_id, safe="") + "/$value",
            operation="message",
            token=self.token,
            limit=MAX_MIME,
            binary=True,
        )

    def page(
        self, cursor: str | None, since: float, until: float | None = None
    ) -> Page:
        position = _position(cursor)
        delta = until is None
        if "url" in position:
            data = request(
                self.client,
                _graph_url(position["url"]),
                token=self.token,
                operation="cursor",
            )
        else:
            url = GRAPH + "/mailFolders/inbox/messages" + ("/delta" if delta else "")
            params = {
                "$select": "id,changeKey,receivedDateTime",
                "$orderby": "receivedDateTime desc",
            }
            if not position.get("unfiltered"):
                params["$filter"] = "receivedDateTime ge " + _utc(since)
                if not delta:
                    params["$filter"] += " and receivedDateTime lt " + _utc(until)
            data = request(self.client, url, params=params, token=self.token)
        if not isinstance(data.get("value"), list):
            raise ProviderError("transient")
        changes = {}
        for row in data["value"]:
            mid = field(row, "id")
            if "@removed" in row:
                changes[mid] = Change(mid, mid, 0, True)
                continue
            received = datetime.fromisoformat(field(row, "receivedDateTime"))
            if received.tzinfo is None:
                raise ProviderError("transient")
            when = received.timestamp()
            # Even filtered deltas can include older read/unread changes.
            if since <= when and (delta or when < until):
                changes[mid] = Change(mid, field(row, "changeKey"), when)
        more = "@odata.nextLink" in data
        if more and "@odata.deltaLink" in data:
            raise ProviderError("transient")
        if more or delta:
            position["url"] = _graph_url(
                field(data, "@odata.nextLink" if more else "@odata.deltaLink")
            )
        else:
            position = {}
        if delta and not position.get("unfiltered"):
            # Filtered Graph deltas cap at 5,000. At saturation restart the
            # ID/time scan without a filter, retaining the same local boundary.
            count = position.get("count", 0) + len(data["value"])
            if count >= 5000:
                position = {"unfiltered": True}
                more = True
            else:
                position["count"] = count
        return _ordered(list(changes.values()), position, more)
