"""Only the Gateway-to-Mail credential travels on this hop."""

import httpx
from fastapi import HTTPException

from gateway.config import Config

CALLBACK_RESULTS = {
    "connected",
    "invalid_state",
    "unknown_registration",
    "authorization_failed",
    "identity_mismatch",
    "unsupported_tenant",
    "already_connected",
}
ERROR_CODES = CALLBACK_RESULTS - {"connected"} | {
    "invalid_request",
    "invalid_range",
    "invalid_import",
    "import_already_set",
    "already_selected",
    "reconnect_required",
    "not_found",
    "forbidden",
    "setup_required",
    "unavailable",
    "invalid_account",
    "unknown_account",
    "unknown_message",
}


class MailClient:
    def __init__(self, config: Config, transport: httpx.AsyncBaseTransport | None):
        self.config = config
        self.transport = transport

    async def call(
        self,
        method: str,
        path: str,
        *,
        session: str | None = None,
        params: dict | None = None,
        body: dict | None = None,
    ) -> dict:
        headers = {"Authorization": f"Bearer {self.config.mail_secret}"}
        if session:
            headers["X-Owner-Session"] = session
        try:
            async with httpx.AsyncClient(
                base_url=self.config.mail_url,
                headers=headers,
                trust_env=False,
                timeout=30,
                transport=self.transport,
            ) as client:
                response = await client.request(method, path, params=params, json=body)
            data = response.json()
            if isinstance(data, dict):
                if response.status_code == 200 or (
                    response.status_code == 202 and path.endswith("/sync")
                ):
                    return data
                if response.status_code in (400, 403, 404, 409, 422):
                    code = data.get("error")
                    if not isinstance(code, str) or code not in ERROR_CODES:
                        code = "invalid_request"
                    raise HTTPException(response.status_code, code)
        except (httpx.HTTPError, ValueError):
            pass
        # Internal auth failure and provider outages must never look like a
        # successful search with no results, nor disclose a response body.
        raise HTTPException(503, "unavailable")
