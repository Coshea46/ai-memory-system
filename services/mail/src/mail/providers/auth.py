"""Confidential web clients with per-attempt PKCE and per-grant atomic rotation."""

import base64
import fcntl
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import httpx

from .transport import (
    GRAPH,
    ProviderError,
    checked_response,
    field,
    request,
    tenant_denied,
)

_GOOGLE = "openid email https://www.googleapis.com/auth/gmail.readonly"
_MICROSOFT = "offline_access https://graph.microsoft.com/User.Read https://graph.microsoft.com/Mail.Read"
_LIFETIME = 600


@dataclass(frozen=True)
class Grant:
    provider: str
    registration: str
    identity: str
    address: str
    credential_ref: str
    display_name: str | None
    account_id: str | None


@dataclass(frozen=True, repr=False)
class Registration:
    id: str
    provider: str
    client_id: str
    client_secret: str
    tenant: str | None = None

    @property
    def microsoft(self):
        return f"https://login.microsoftonline.com/{self.tenant}/oauth2/v2.0"

    @property
    def binding(self):
        # Allow rotating an application secret without changing mailbox identity.
        return [self.provider, self.tenant, self.client_id]


def _load(path: Path):
    regs = {}
    if not path.exists():
        return "", regs
    try:
        settings = json.loads(path.read_bytes())
        redirect = settings.get("redirect_uri", "")
        url = urlsplit(redirect)
        for row in settings["registrations"]:
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.query
                or url.fragment
                or url.path != "/admin/mail/callback"
            ):
                raise ValueError
            if (
                not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", row["id"])
                or row["id"] in regs
            ):
                raise ValueError
            if row["provider"] == "outlook":
                row["tenant"] = str(UUID(row["tenant"]))
            elif row["provider"] != "gmail" or row.get("tenant") is not None:
                raise ValueError
            field(row, "client_id")
            field(row, "client_secret")
            regs[row["id"]] = Registration(**row)
    except (AttributeError, ValueError, KeyError, TypeError):
        raise ValueError("Invalid Mail registration configuration") from None
    return redirect, regs


def _save(path: Path, values: dict):
    # Never expose a partially written grant to another process or a restart.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(json.dumps(values).encode())
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temp, path)
            folder = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(folder)
            finally:
                os.close(folder)
        finally:
            temp.unlink(missing_ok=True)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Authorizations:
    def __init__(
        self, config: Path, directory: Path, *, client: httpx.Client | None = None
    ):
        self._redirect, self._apps = _load(Path(config))
        self._dir = Path(directory)
        self._dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._dir.chmod(0o700)
        self._http = client or httpx.Client(trust_env=False)

    @property
    def registrations(self) -> list[dict]:
        return [
            {"id": app.id, "provider": app.provider, "tenant": app.tenant}
            for app in self._apps.values()
        ]

    def close(self):
        self._http.close()

    def start(
        self,
        session: str,
        registration: str,
        display_name: str | None = None,
        account_id: str | None = None,
        expected_identity: str | None = None,
    ) -> str:
        app = self._apps.get(registration)
        if not app:
            raise ProviderError("unknown_registration")
        if not session or bool(account_id) != bool(expected_identity):
            raise ProviderError("invalid_state")
        now = time.time()
        for old in self._dir.glob("*.pending"):
            try:
                if now - old.stat().st_mtime > _LIFETIME:
                    old.unlink()
            except FileNotFoundError:
                pass
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        _save(
            self._dir / (_digest(state) + ".pending"),
            {
                "session": _digest(session),
                "expires": now + _LIFETIME,
                "verifier": verifier,
                "registration": app.id,
                "binding": app.binding,
                "redirect": self._redirect,
                "display_name": display_name,
                "account_id": account_id,
                "expected_identity": expected_identity,
            },
        )
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        params = {
            "client_id": app.client_id,
            "response_type": "code",
            "redirect_uri": self._redirect,
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": challenge.rstrip(b"="),
        }
        if app.provider == "gmail":
            endpoint = "https://accounts.google.com/o/oauth2/v2/auth"
            params.update(
                scope=_GOOGLE, access_type="offline", prompt="select_account consent"
            )
        else:
            endpoint = app.microsoft + "/authorize"
            params.update(
                scope=_MICROSOFT, prompt="select_account", response_mode="query"
            )
        return endpoint + "?" + urlencode(params)

    def _consume(self, session: str, state: str) -> tuple[Registration, dict]:
        path = self._dir / (_digest(state) + ".pending")
        try:
            flow = json.loads(path.read_bytes())
            if not secrets.compare_digest(flow["session"], _digest(session)):
                raise ProviderError("invalid_state")
            # Exactly one unlink succeeds, even with concurrent callbacks.
            path.unlink()
            app = self._apps[flow["registration"]]
            if (
                time.time() >= flow["expires"]
                or flow["binding"] != app.binding
                or flow["redirect"] != self._redirect
            ):
                raise ProviderError("invalid_state")
            return app, flow
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            raise ProviderError("invalid_state") from None

    def _tokens(self, app: Registration, **form) -> dict:
        refresh = form.get("refresh_token")
        form.update(client_id=app.client_id, client_secret=app.client_secret)
        if app.provider == "gmail":
            endpoint = "https://oauth2.googleapis.com/token"
        else:
            endpoint = app.microsoft + "/token"
            form.update(scope=_MICROSOFT)
        result = request(
            self._http,
            endpoint,
            form=form,
            operation="refresh" if refresh else "authorize",
        )
        refresh = result.get("refresh_token", refresh)
        if "scope" in result:
            required = (
                "Mail.Read"
                if app.provider == "outlook"
                else "https://www.googleapis.com/auth/gmail.readonly"
            )
            granted = {
                scope.removeprefix("https://graph.microsoft.com/")
                for scope in result["scope"].split()
            }
            if required not in granted:
                raise ProviderError(
                    "reconnect_required"
                    if form.get("refresh_token")
                    else "authorization_failed"
                )
        if not refresh or not isinstance(refresh, str):
            raise ProviderError("authorization_failed")
        return {
            "registration": app.id,
            "binding": app.binding,
            "refresh_token": refresh,
            "access_token": field(result, "access_token"),
            "expires": time.time() + int(result["expires_in"]),
        }

    def _identity(self, app: Registration, token: str) -> tuple[str, str]:
        if app.provider == "gmail":
            profile = request(
                self._http,
                "https://openidconnect.googleapis.com/v1/userinfo",
                token=token,
                operation="authorize",
            )
            if profile.get("email_verified") is not True:
                raise ProviderError("authorization_failed")
            identity, address = field(profile, "sub"), field(profile, "email")
        else:
            # Both OAuth endpoints are pinned to the same GUID. Resolve the user
            # with Graph under that grant, never via a caller-supplied ID token.
            profile = request(
                self._http,
                GRAPH,
                params={"$select": "id,mail,userType"},
                token=token,
                operation="authorize",
            )
            if profile.get("userType") == "Guest":
                raise ProviderError("unsupported_tenant")
            identity = f"{app.tenant}:{field(profile, 'id')}"
            address = profile.get("mail")
        if not isinstance(address, str) or not re.fullmatch(
            r"[^@\s]+@[^@\s]+", address
        ):
            raise ProviderError("authorization_failed")
        return identity, address

    @checked_response
    def finish(
        self,
        session: str,
        state: str,
        code: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
    ) -> Grant:
        app, flow = self._consume(session, state)
        if error or not code:
            if app.provider == "outlook" and tenant_denied(error_description or ""):
                raise ProviderError("unsupported_tenant")
            raise ProviderError("authorization_failed")
        tokens = self._tokens(
            app,
            grant_type="authorization_code",
            code=code,
            code_verifier=flow["verifier"],
            redirect_uri=self._redirect,
        )
        identity, address = self._identity(app, tokens["access_token"])
        if flow["account_id"] and flow["expected_identity"] != identity:
            raise ProviderError("identity_mismatch")
        ref = secrets.token_hex(32)
        _save(self._dir / (ref + ".grant"), tokens)
        return Grant(
            app.provider,
            app.id,
            identity,
            address,
            ref,
            flow["display_name"],
            flow["account_id"],
        )

    @contextmanager
    def _locked(self, ref: str):
        if not re.fullmatch(r"[a-f0-9]{64}", ref):
            raise ProviderError("reconnect_required")
        lock = self._dir / (ref + ".lock")
        with lock.open("a") as handle:
            os.fchmod(handle.fileno(), 0o600)
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield self._dir / (ref + ".grant")

    def discard(self, credential_ref: str):
        with self._locked(credential_ref) as path:
            path.unlink(missing_ok=True)

    def _access(self, ref: str) -> tuple[str, str]:
        # Serialize only refresh/rotation for this grant. Other inboxes can run.
        with self._locked(ref) as path:
            try:
                tokens = json.loads(path.read_bytes())
                app = self._apps[tokens["registration"]]
                if app.binding != tokens["binding"]:
                    raise ProviderError("reconnect_required")
                if tokens["expires"] <= time.time() + 60:
                    tokens = self._tokens(
                        app,
                        grant_type="refresh_token",
                        refresh_token=field(tokens, "refresh_token"),
                    )
                    _save(path, tokens)
                return app.provider, field(tokens, "access_token")
            except (FileNotFoundError, ValueError, TypeError, KeyError):
                raise ProviderError("reconnect_required") from None
