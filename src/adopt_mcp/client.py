"""HTTP client for the Adopt backend.

Login: a personal access token (client ID + secret) is exchanged at
``POST /v1/users/api-token`` for a short-lived JWT, which is sent as a Bearer
token. The JWT is re-exchanged shortly before it expires, and once on a 401.
"""
from __future__ import annotations

import time
from typing import Any, Mapping, Optional

import httpx

from .config import Settings

TOKEN_PATH = "/v1/users/api-token"
REFRESH_MARGIN_S = 60


class AdoptError(Exception):
    """A call to the Adopt API failed. The message is safe to show the user."""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


def _detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:500]
    if isinstance(body, dict) and "detail" in body:
        detail = body["detail"]
        return detail if isinstance(detail, str) else str(detail)[:500]
    return str(body)[:500]


class AdoptClient:
    def __init__(self, settings: Settings, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.settings = settings
        self._http = httpx.AsyncClient(
            base_url=settings.api_url,
            timeout=settings.timeout_s,
            transport=transport,
            headers={"User-Agent": "adopt-mcp/0.1"},
        )
        self._token: Optional[str] = settings.access_token
        self._expires_at: float = float("inf") if settings.access_token else 0.0

    async def aclose(self) -> None:
        await self._http.aclose()

    # -- login ---------------------------------------------------------------
    async def _exchange(self) -> str:
        s = self.settings
        if not (s.client_id and s.secret):
            raise AdoptError(
                "Not logged in: no Adopt credentials. Create a personal access token on the "
                "Adopt /zapi page, then run `adopt-mcp-login` (or set ADOPT_CLIENT_ID and "
                "ADOPT_CLIENT_SECRET)."
            )
        resp = await self._http.post(TOKEN_PATH, json={"client_id": s.client_id, "secret": s.secret})
        if resp.status_code != 200:
            raise AdoptError(
                f"Login failed ({resp.status_code}). Check the client ID and secret. {_detail(resp)}",
                resp.status_code,
            )
        body = resp.json()
        token = body.get("access_token") or body.get("accessToken")
        if not token:
            raise AdoptError("Login failed: the token response had no access token.")
        expires_in = body.get("expires_in") or body.get("expiresIn") or 3600
        self._token = token
        self._expires_at = time.time() + float(expires_in) - REFRESH_MARGIN_S
        return token

    async def token(self) -> str:
        if self._token and time.time() < self._expires_at:
            return self._token
        return await self._exchange()

    def _can_relogin(self) -> bool:
        return bool(self.settings.client_id and self.settings.secret)

    # -- requests ------------------------------------------------------------
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
    ) -> Any:
        clean = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        for attempt in (1, 2):
            token = await self.token()
            resp = await self._http.request(
                method, path, params=clean or None, json=json,
                headers={"Authorization": f"Bearer {token}"},
            )
            if resp.status_code == 401 and attempt == 1 and self._can_relogin():
                self._token, self._expires_at = None, 0.0
                continue
            break
        if resp.status_code >= 400:
            raise AdoptError(f"{method} {path} failed ({resp.status_code}): {_detail(resp)}", resp.status_code)
        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError:
            return {"text": resp.text}

    async def get(self, path: str, **params: Any) -> Any:
        return await self.request("GET", path, params=params)

    async def post(self, path: str, json: Any = None, **params: Any) -> Any:
        return await self.request("POST", path, params=params, json=json)
