"""Mail-only synchronous provider clients. Call outside database transactions."""

from .auth import Authorizations, Grant
from .sync import Gmail, Outlook
from .transport import Change, Page, ProviderError, checked_response

__all__ = ["Change", "Grant", "Page", "ProviderError", "Providers"]


class Providers(Authorizations):
    def _connector(self, ref: str) -> Gmail | Outlook:
        provider, token = self._access(ref)
        return (Gmail if provider == "gmail" else Outlook)(self._http, token)

    @checked_response
    def poll(self, credential_ref: str, cursor: str | None, since: float) -> Page:
        return self._connector(credential_ref).page(cursor, since)

    @checked_response
    def backfill(
        self, credential_ref: str, cursor: str | None, since: float, until: float
    ) -> Page:
        return self._connector(credential_ref).page(cursor, since, until)

    @checked_response
    def fetch(self, credential_ref: str, provider_message_id: str) -> bytes:
        return self._connector(credential_ref).fetch(provider_message_id)
