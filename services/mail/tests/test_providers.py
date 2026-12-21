"""Production connectors exercised against in-process, credential-free providers."""

import base64
import hashlib
import json
import secrets
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from mail.app import create_app
from mail.db import Database
from mail.processing import MAX_MIME
from mail.providers import Change, ProviderError, Providers
from mail.sync import Scheduler
from mail.worker import Worker

MIME = b"Subject: A synthetic message\r\n\r\nExample"
DELTA = "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages/delta"
REDIRECT = "https://dashboard.example.org/admin/mail/callback"


class MockProviders:
    """Generate disposable test material. Never record Authorization or request bodies."""

    def __init__(self, root):
        self.path = root / "apps.json"
        self.directory = root / "credentials"
        self.tenant = str(uuid.uuid4())
        self.secret = secrets.token_urlsafe()
        self.session = secrets.token_urlsafe()
        self.access = secrets.token_urlsafe()
        self.refresh = secrets.token_urlsafe()
        self.expires_in = 3600
        self.refreshes = 0
        self.revoke = False
        self.denied = set()
        self.google = {
            "sub": "owner",
            "email": "owner@example.org",
            "email_verified": True,
        }
        self.microsoft = {
            "id": "owner",
            "mail": "owner@example.org",
            "userType": "Member",
        }
        self.replies = deque()
        self.calls = []
        self.path.write_text(
            json.dumps(
                {
                    "redirect_uri": REDIRECT,
                    "registrations": [
                        {
                            "provider": "gmail",
                            "id": "g",
                            "client_id": "g-client",
                            "client_secret": self.secret,
                        },
                        {
                            "provider": "outlook",
                            "id": "o",
                            "client_id": "o-client",
                            "client_secret": self.secret,
                            "tenant": self.tenant,
                        },
                    ],
                }
            )
        )
        self.restart()

    def restart(self):
        self.providers = Providers(
            self.path,
            self.directory,
            client=httpx.Client(transport=httpx.MockTransport(self.handle)),
        )

    def start(self, app="g", **kwargs):
        url = self.providers.start(self.session, app, **kwargs)
        self.start_url = urlsplit(url)
        self.query = parse_qs(self.start_url.query)
        assert self.secret not in url
        assert self.query["code_challenge_method"] == ["S256"]
        assert self.query["redirect_uri"] == [REDIRECT]
        assert "select_account" in self.query["prompt"][0].split()
        return self.query["state"][0]

    def link(self, app="g", **kwargs):
        return self.providers.finish(
            self.session, self.start(app, **kwargs), secrets.token_urlsafe()
        )

    def handle(self, req):
        self.calls.append(req.url)
        if req.method == "POST":
            form = parse_qs(req.content.decode())
            assert form["client_secret"] == [self.secret]
            if form["client_id"] == ["o-client"]:
                assert (
                    str(req.url)
                    == f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0/token"
                )
            else:
                assert str(req.url) == "https://oauth2.googleapis.com/token"
            if form["grant_type"] == ["refresh_token"]:
                assert form["refresh_token"] == [self.refresh]
                self.refreshes += 1
                if self.revoke:
                    return httpx.Response(
                        400,
                        json={
                            "error": "invalid_grant",
                            "error_description": self.secret,
                        },
                    )
                self.refresh = secrets.token_urlsafe()
                self.access = secrets.token_urlsafe()
            else:
                assert form["grant_type"] == ["authorization_code"]
                verifier = form["code_verifier"][0].encode()
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier).digest())
                assert self.query["code_challenge"] == [challenge.decode().rstrip("=")]
            return httpx.Response(
                200,
                json={
                    "access_token": self.access,
                    "refresh_token": self.refresh,
                    "expires_in": self.expires_in,
                    "scope": self.query["scope"][0],
                },
            )

        assert req.method == "GET"
        if req.headers["Authorization"] in self.denied:
            return httpx.Response(401)
        assert req.headers["Authorization"] == "Bearer " + self.access
        if req.url.host == "graph.microsoft.com":
            assert 'IdType="ImmutableId"' in req.headers["Prefer"]
            if req.url.path == "/v1.0/me":
                return httpx.Response(200, json=self.microsoft)
        elif req.url.host == "openidconnect.googleapis.com":
            assert req.url.path == "/v1/userinfo"
            return httpx.Response(200, json=self.google)
        else:
            assert req.url.host == "gmail.googleapis.com"
        result = self.replies.popleft()
        return (
            result
            if isinstance(result, httpx.Response)
            else httpx.Response(200, json=result)
        )


@pytest.fixture
def mock(tmp_path):
    fixture = MockProviders(tmp_path)
    yield fixture
    fixture.providers.close()


def test_no_registrations_no_io(tmp_path):
    empty = Providers(tmp_path / "absent", tmp_path / "data")
    assert empty.registrations == []
    with pytest.raises(ProviderError, match="unknown_registration"):
        empty.start(secrets.token_urlsafe(), "unregistered")


@pytest.mark.parametrize("registration", ["g", "o"])
@pytest.mark.anyio
async def test_oauth_verifies_identity_only_and_pending_setup_resumes(
    mock, tmp_path, registration
):
    now = 20
    secret = secrets.token_urlsafe()
    headers = {"Authorization": "Bearer " + secret, "X-Owner-Session": mock.session}
    store = Database(tmp_path / "state.db", clock=lambda: now)

    def api():
        app = create_app(
            store=store, secret=secret, providers=mock.providers, background=False
        )
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://mail",
            headers=headers,
        )

    async with api() as client:
        url = (
            await client.post(
                "/admin/mail/connect", json={"registration": registration}
            )
        ).json()
        mock.query = parse_qs(urlsplit(url["authorization_url"]).query)
        identity = (
            await client.post(
                "/admin/mail/callback",
                json={"state": mock.query["state"][0], "code": secrets.token_urlsafe()},
            )
        ).json()
        account = identity["account_id"]
        path = "/admin/mail/accounts/" + account
        assert (await client.post(path + "/sync")).status_code == 409
        assert len(mock.calls) == 2
        assert mock.calls[-1].path in ("/v1/userinfo", "/v1.0/me")
    now += 900
    mock.restart()
    store = Database(store.path, clock=lambda: now)
    scheduler = Scheduler(store, mock.providers)
    async with api() as client:
        (inbox,) = (await client.get("/admin/mail/accounts")).json()["accounts"]
        assert inbox["id"] == account and inbox["address"] == "owner@example.org"
        assert not inbox["activated_at"] and inbox["import_state"] == "unselected"
        for invalid in (
            {},
            {"since": None},
            {"mode": "custom"},
            {"mode": "new", "since": 0},
        ):
            assert (await client.put(path + "/import", json=invalid)).status_code == 422
        assert not scheduler.step() and len(mock.calls) == 2
        with store.transaction() as db:
            assert not db.execute("SELECT 1 FROM processing_jobs").fetchone()
        state = (await client.put(path + "/import", json={"mode": "new"})).json()
        assert state["sync_phase"] == "checking"
        assert state["activated_at"] == "1970-01-01T00:15:20Z"
        assert scheduler.claim()["id"] == account


def test_owner_binding_account_binding_and_grant_isolation(mock, caplog):
    p = mock.providers
    state = mock.start(display_name="Alias")
    assert mock.start_url.hostname == "accounts.google.com"
    assert set(mock.query["scope"][0].split()) == {
        "openid",
        "email",
        "https://www.googleapis.com/auth/gmail.readonly",
    }
    assert mock.query["access_type"] == ["offline"]
    with pytest.raises(ProviderError, match="invalid_state"):
        p.finish(secrets.token_urlsafe(), state, secrets.token_urlsafe())
    assert not mock.calls
    grant = p.finish(mock.session, state, secrets.token_urlsafe())
    assert (grant.identity, grant.display_name, grant.address) == (
        "owner",
        "Alias",
        "owner@example.org",
    )
    assert mock.directory.stat().st_mode & 0o777 == 0o700
    saved = next(mock.directory.glob("*.grant"))
    assert saved.stat().st_mode & 0o777 == 0o600
    original = saved.read_bytes()
    with pytest.raises(ProviderError, match="invalid_state"):
        p.finish(mock.session, state, secrets.token_urlsafe())
    mock.google.update(sub="another", email="other@example.org")
    with pytest.raises(ProviderError, match="identity_mismatch"):
        mock.link(account_id="account", expected_identity=grant.identity)
    assert saved.read_bytes() == original
    assert list(mock.directory.glob("*.grant")) == [saved]
    second = mock.link()
    assert second.credential_ref != grant.credential_ref
    mock.google.update(sub="owner", email="new-address@example.org")
    replacement = mock.link(account_id="account", expected_identity=grant.identity)
    assert replacement.account_id == "account"
    assert replacement.address != grant.address
    p.discard(grant.credential_ref)
    assert not saved.exists()
    with pytest.raises(ProviderError, match="reconnect_required"):
        p.fetch(grant.credential_ref, "ignored")
    for payload in (caplog.text, repr(p.registrations), repr(grant)):
        assert all(
            value not in payload
            for value in (mock.access, mock.refresh, mock.secret, mock.session)
        )


def test_expiry_registration_and_address_verification(mock, monkeypatch):
    state = mock.start()
    original = mock.path.read_text()
    mock.path.write_text(original.replace("g-client", "replacement"))
    mock.restart()
    with pytest.raises(ProviderError, match="invalid_state"):
        mock.providers.finish(mock.session, state, secrets.token_urlsafe())
    assert not mock.calls
    state = mock.start()
    mock.query["scope"] = ["openid email"]
    with pytest.raises(ProviderError, match="authorization_failed"):
        mock.providers.finish(mock.session, state, secrets.token_urlsafe())
    mock.google["email_verified"] = False
    with pytest.raises(ProviderError, match="authorization_failed"):
        mock.link()
    state = mock.start()
    monkeypatch.setattr("mail.providers.auth.time.time", lambda: 10**11)
    with pytest.raises(ProviderError, match="invalid_state"):
        mock.providers.finish(mock.session, state, secrets.token_urlsafe())


def test_outlook_tenant_and_read_only_scopes(mock):
    state = mock.start("o")
    assert mock.start_url.path == f"/{mock.tenant}/oauth2/v2.0/authorize"
    assert set(mock.query["scope"][0].split()) == {
        "offline_access",
        "https://graph.microsoft.com/User.Read",
        "https://graph.microsoft.com/Mail.Read",
    }
    with pytest.raises(ProviderError, match="unsupported_tenant"):
        mock.providers.finish(
            mock.session,
            state,
            error="access_denied",
            error_description="AADSTS50020: synthetic",
        )
    assert not mock.calls
    mock.microsoft["userType"] = "Guest"
    with pytest.raises(ProviderError, match="unsupported_tenant"):
        mock.link("o")
    mock.microsoft["userType"] = "Member"
    assert mock.link("o").identity == mock.tenant + ":owner"
    mock.path.write_text(mock.path.read_text().replace(mock.tenant, "common"))
    with pytest.raises(ValueError, match="configuration"):
        mock.restart()


def test_refresh_rotation_survives_restart_and_serializes_per_grant(mock):
    mock.expires_in = 1
    ref = mock.link("o").credential_ref
    mock.restart()
    other_process = mock.providers
    mock.restart()
    mock.expires_in = 3600
    mock.replies.extend([httpx.Response(200, content=MIME) for _ in range(2)])
    with ThreadPoolExecutor(2) as pool:
        reads = [
            pool.submit(p.fetch, ref, "mail") for p in (other_process, mock.providers)
        ]
    assert [read.result() for read in reads] == [MIME, MIME]
    assert mock.refreshes == 1
    assert mock.refresh in next(mock.directory.glob("*.grant")).read_text()


def test_rejected_refresh_is_sanitised(mock, caplog):
    mock.expires_in = 1
    ref = mock.link().credential_ref
    mock.restart()
    mock.revoke = True
    with pytest.raises(ProviderError, match="reconnect_required") as failure:
        mock.providers.poll(ref, None, 0)
    assert mock.secret not in repr(failure.value) + caplog.text


def gmail_meta(mid, ms):
    return {"id": mid, "internalDate": str(ms), "labelIds": ["INBOX"]}


def test_gmail_snapshot_history_paging_deletion_and_raw(mock):
    p = mock.providers
    ref = mock.link().credential_ref
    mock.replies.extend(
        [
            {"historyId": "100"},
            {"messages": [{"id": "m"}], "nextPageToken": "more"},
            gmail_meta("m", 11000),
            {"resultSizeEstimate": 0},
            {
                "historyId": "110",
                "nextPageToken": "next",
                "history": [{"messagesAdded": [{"message": {"id": "n"}}]}],
            },
            gmail_meta("n", 12000),
            {
                "historyId": "111",
                "history": [{"messagesDeleted": [{"message": {"id": "m"}}]}],
            },
            {"raw": base64.urlsafe_b64encode(MIME).decode().rstrip("=")},
            httpx.Response(404),
        ]
    )
    page = p.poll(ref, None, 10)
    assert page.more and page.changes == [Change("m", "m", 11)]
    assert mock.calls[-1].params["fields"] == "id,labelIds,internalDate"
    page = p.poll(ref, page.cursor, 10)
    assert not page.more and mock.calls[-1].params["pageToken"] == "more"
    page = p.poll(ref, page.cursor, 10)
    assert page.more and page.changes == [Change("n", "n", 12)]
    page = p.poll(ref, page.cursor, 10)
    assert mock.calls[-1].params["startHistoryId"] == "100"
    assert mock.calls[-1].params["pageToken"] == "next"
    assert not page.more and page.changes[0].removed
    assert p.fetch(ref, "n") == MIME
    assert mock.calls[-1].params["format"] == "raw"
    with pytest.raises(ProviderError, match="stale_cursor"):
        p.poll(ref, page.cursor, 10)
    assert mock.calls[-1].params["startHistoryId"] == "111"


def test_gmail_backfill_boundaries_are_checked_again_locally(mock):
    ref = mock.link().credential_ref
    mock.replies.extend(
        [
            {"messages": [{"id": mid} for mid in "abcd"]},
            gmail_meta("a", 10499),
            gmail_meta("b", 10500),
            gmail_meta("c", 20249),
            gmail_meta("d", 20250),
        ]
    )
    page = mock.providers.backfill(ref, None, 10.5, 20.25)
    assert mock.calls[-5].params["q"] == "after:9 before:21"
    assert [change.message_id for change in page.changes] == ["c", "b"]
    assert not page.cursor and not page.more


def test_gmail_newest_first_even_with_reversed_pages_and_restart(mock, tmp_path):
    now = 1_800_000_000
    store = Database(tmp_path / "mail.db", clock=lambda: now)
    grant = mock.link()
    store.link(grant)
    account = store.account_id(grant)
    store.choose(account, "last_30_days")
    mock.replies.extend(
        [
            {"historyId": "100"},
            {"messages": [{"id": "arrival"}, {"id": "older"}]},
            gmail_meta("arrival", now * 1000 + 1),
            gmail_meta("older", now * 1000 - 1000),
            {"messages": [{"id": "older"}], "nextPageToken": "reverse"},
            gmail_meta("older", now * 1000 - 1000),
            {"messages": [{"id": "newer"}, {"id": "outside"}]},
            gmail_meta("newer", now * 1000 - 1),
            gmail_meta("outside", (now - 31 * 86400) * 1000),
        ]
    )
    sync = Scheduler(store, mock.providers)
    assert sync.step() and sync.step()
    assert mock.calls[-2].params["q"] == f"after:{now - 86401} before:{now}"
    assert (
        mock.calls[-2].params["fields"]
        == "messages(id),nextPageToken,resultSizeEstimate"
    )
    reopened = Database(store.path, clock=lambda: now)
    worker = Worker(reopened, mock.providers, None, None)
    assert worker.claim()["provider_message_id"] == "arrival"
    assert worker.claim() is None
    sync = Scheduler(reopened, mock.providers)
    assert sync.step() and mock.calls[-3].params["pageToken"] == "reverse"
    assert worker.claim()["provider_message_id"] == "newer"
    assert worker.claim()["provider_message_id"] == "older"
    assert worker.claim() is None
    assert all(url.params.get("format") != "raw" for url in mock.calls)


def test_gmail_sparse_windows_are_bounded(mock):
    grant = mock.link()
    cursor = None
    for _ in range(16):
        mock.replies.append({"resultSizeEstimate": 0})
        page = mock.providers.backfill(grant.credential_ref, cursor, 0, 1_800_000_000)
        cursor = page.cursor
        if not page.more:
            break
    assert not page.more and cursor is None
    assert mock.calls[-1].params["q"].startswith("after:0 before:")


def test_large_gmail_event_continues_without_dropping_changes(mock):
    ref = mock.link().credential_ref
    event = {"messages": [{"id": str(i)} for i in range(12)]}
    mock.replies.append({"historyId": "101", "history": [event]})
    mock.replies.extend(gmail_meta(str(i), 11000) for i in range(12))
    page = mock.providers.poll(ref, json.dumps({"history": "100"}), 1)
    assert page.more and len(page.changes) == 10
    page = mock.providers.poll(ref, page.cursor, 1)
    assert [item.message_id for item in page.changes] == ["10", "11"]
    assert not page.more and json.loads(page.cursor) == {"history": "101"}


def graph(mid, seconds):
    return {
        "id": mid,
        "changeKey": "rev",
        "receivedDateTime": f"1970-01-01T00:00:{seconds:02d}Z",
    }


def test_graph_delta_immutable_ids_source_removal_mime_and_stale_cursor(mock):
    ref = mock.link("o").credential_ref
    p = mock.providers
    more = DELTA + "?$skiptoken=abcdef%2B123"
    checkpoint = DELTA + "?$deltatoken=xyz"
    mock.replies.extend(
        [
            {"value": [graph("m", 10), graph("old", 9)], "@odata.nextLink": more},
            {
                "value": [{"id": "m", "@removed": {"reason": "deleted"}}],
                "@odata.deltaLink": checkpoint,
            },
            httpx.Response(200, content=MIME),
            httpx.Response(410),
        ]
    )
    page = p.poll(ref, None, 10)
    assert page.more and page.changes == [Change("m", "rev", 10)]
    assert (
        mock.calls[-1].params["$filter"] == "receivedDateTime ge 1970-01-01T00:00:10Z"
    )
    page = p.poll(ref, page.cursor, 10)
    assert str(mock.calls[-1]) == more and page.changes[0].removed
    assert p.fetch(ref, "item") == MIME
    assert mock.calls[-1].path == "/v1.0/me/messages/item/$value"
    with pytest.raises(ProviderError, match="stale_cursor"):
        p.poll(ref, page.cursor, 10)
    assert str(mock.calls[-1]) == checkpoint


def test_graph_backfill_and_delta_saturation_never_widen_window(mock):
    ref = mock.link("o").credential_ref
    checkpoint = DELTA + "?$deltatoken=xyz"
    mock.replies.extend(
        [
            {"value": [graph("a", 10), graph("b", 20), graph("c", 9)]},
            {"value": [graph("b", 20)], "@odata.deltaLink": checkpoint},
            {"value": [graph("c", 9), graph("d", 21)], "@odata.deltaLink": checkpoint},
        ]
    )
    history = mock.providers.backfill(ref, None, 10, 20)
    assert history.changes == [Change("a", "rev", 10)]
    assert mock.calls[-1].params["$filter"].endswith("lt 1970-01-01T00:00:20Z")
    page = mock.providers.poll(ref, json.dumps({"url": checkpoint, "count": 4999}), 10)
    assert page.more
    page = mock.providers.poll(ref, page.cursor, 10)
    assert "$filter" not in mock.calls[-1].params
    assert not page.more and page.changes == [Change("d", "rev", 21)]


def test_graph_history_orders_descending_and_preserves_paging_scope(mock):
    grant = mock.link("o")
    link = DELTA.removesuffix("/delta") + "?$skiptoken=next%2Bpage"
    mock.replies.extend(
        [
            {"value": [graph("a", 18), graph("b", 19)], "@odata.nextLink": link},
            {"value": [graph("c", 10), graph("d", 9), graph("e", 21)]},
        ]
    )
    page = mock.providers.backfill(grant.credential_ref, None, 10, 20)
    assert page.more and [item.message_id for item in page.changes] == ["b", "a"]
    assert mock.calls[-1].params["$orderby"] == "receivedDateTime desc"
    assert mock.calls[-1].params["$select"] == "id,changeKey,receivedDateTime"
    page = mock.providers.backfill(grant.credential_ref, page.cursor, 10, 20)
    assert str(mock.calls[-1]) == link and not page.more
    assert page.changes == [Change("c", "rev", 10)]


def test_untrusted_links_corrupt_responses_size_and_rate_limits(mock):
    ref = mock.link("o").credential_ref
    mock.replies.extend(
        [
            {"value": [], "@odata.deltaLink": "https://example.org/steal"},
            {"value": [{"id": "m"}], "@odata.deltaLink": DELTA},
            httpx.Response(429, headers={"Retry-After": "90"}),
            httpx.Response(200, content=b"X" * (MAX_MIME + 1)),
            httpx.Response(404),
        ]
    )
    with pytest.raises(ProviderError, match="permanent"):
        mock.providers.poll(ref, None, 0)
    with pytest.raises(ProviderError, match="transient"):
        mock.providers.poll(ref, None, 0)
    with pytest.raises(ProviderError, match="rate_limited") as failure:
        mock.providers.poll(ref, None, 0)
    assert failure.value.retry_after == 90
    with pytest.raises(ProviderError, match="permanent"):
        mock.providers.fetch(ref, "m")
    with pytest.raises(ProviderError, match="removed"):
        mock.providers.fetch(ref, "gone")


def test_graph_accounts_isolate_revocation_and_rescan_only_chosen_window(
    mock, tmp_path
):
    now = 30 * 86400 + 10
    store = Database(tmp_path / "mail.db", clock=lambda: now)
    primary = mock.link("o")
    store.link(primary)
    store.choose(store.account_id(primary), "new")
    mock.denied.add("Bearer " + mock.access)
    mock.microsoft.update(id="another", mail="another@example.org")
    mock.access, mock.refresh = secrets.token_urlsafe(), secrets.token_urlsafe()
    second = mock.link("o")
    store.link(second)
    store.choose(store.account_id(second), "last_30_days")
    mock.restart()
    scheduler = Scheduler(store, mock.providers)
    checkpoint = DELTA + "?$deltatoken=xyz"
    mock.replies.extend(
        [
            {
                "value": [
                    graph("m", 21) | {"receivedDateTime": "1970-01-31T00:00:11Z"},
                    graph("history", 10),
                ],
                "@odata.deltaLink": checkpoint,
            },
            {"value": [graph("history", 10), graph("excluded", 9)]},
            httpx.Response(410),
            {
                "value": [
                    graph("history", 10),
                    graph("excluded", 9),
                    graph("arrival", 22) | {"receivedDateTime": "1970-01-31T00:00:12Z"},
                ],
                "@odata.deltaLink": checkpoint,
            },
        ]
    )
    now += 2
    assert scheduler.step() and scheduler.step()
    with store.transaction() as db:
        statuses = dict(db.execute("SELECT status,account_id FROM mail_sync_state"))
        assert set(statuses) == {"reconnect_required", "ready"}
        account = statuses["ready"]
        assert store.report(db, account)["counts"]["discovered"] == 1
    assert scheduler.step()
    assert store.trigger(account)["accepted"] and scheduler.step()
    with store.transaction() as db:
        assert store.account(db, account)["status"] == "resync_required"
    now += 60
    assert scheduler.step()
    assert (
        mock.calls[-1].params["$filter"] == "receivedDateTime ge 1970-01-01T00:00:10Z"
    )
    with store.transaction() as db:
        assert dict(
            db.execute("SELECT provider_message_id, source_state FROM messages")
        ) == {"m": "unconfirmed", "history": "available", "arrival": "available"}
        assert db.execute("SELECT count(*) FROM processing_jobs").fetchone()[0] == 3
        assert store.report(db, account)["coverage"] == "partial"
