"""JSON-RPC client for the ipTIME beta web UI (`POST /cgi/service.cgi`).

Its only job is the session: log in when needed, send a call, and log in once more when the
router says the session is gone. It knows nothing about what the calls mean.

The approach (cookie `efm_session_id`, `session/login` with `{"id", "pw"}`) follows ipTIME Manager;
see NOTICE.md.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .errors import RouterApiError, RouterAuthError, RouterConnectionError

SERVICE_PATH = "/cgi/service.cgi"
COOKIE_NAME = "efm_session_id"
_TIMEOUT = aiohttp.ClientTimeout(total=10)
_SESSION_ERROR_WORDS = ("session", "login", "auth")


class RouterClient:
    def __init__(
        self, base_url: str, username: str, password: str, session: aiohttp.ClientSession
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._http = session
        self._session_id: str | None = None
        self._login_lock = asyncio.Lock()

    async def call(self, method: str, params: Any = None) -> Any:
        """Send one call and return its `result`.

        Logs in first, and once more if the router says the session expired.
        """
        await self._ensure_login()
        sent_with = self._session_id
        reply = await self._post(method, params, sent_with)
        if _is_session_error(reply):
            await self._ensure_login(expired=sent_with)
            reply = await self._post(method, params, self._session_id)
            if _is_session_error(reply):
                raise RouterAuthError("The router keeps rejecting the session")
        return _result_of(reply)

    async def _ensure_login(self, expired: str | None = None) -> None:
        async with self._login_lock:
            if self._session_id and self._session_id != expired:
                return  # another call already renewed it
            self._session_id = None
            reply, cookie = await self._send(
                "session/login", {"id": self._username, "pw": self._password}, None
            )
            if reply.get("error") is not None or reply.get("result") != "done":
                raise RouterAuthError("The router rejected the administrator credentials")
            if not cookie:
                raise RouterConnectionError("The router did not hand out a session")
            self._session_id = cookie

    async def _post(self, method: str, params: Any, session_id: str | None) -> dict[str, Any]:
        reply, _cookie = await self._send(method, params, session_id)
        return reply

    async def _send(
        self, method: str, params: Any, session_id: str | None
    ) -> tuple[dict[str, Any], str | None]:
        payload: dict[str, Any] = {"method": method}
        if params is not None:
            payload["params"] = params
        headers = {"Referer": f"{self._base_url}/", "Origin": self._base_url}
        if session_id:
            headers["Cookie"] = f"{COOKIE_NAME}={session_id}"
        try:
            async with self._http.post(
                self._base_url + SERVICE_PATH, json=payload, headers=headers, timeout=_TIMEOUT
            ) as response:
                if response.status in (401, 403):
                    return {"error": {"code": response.status, "message": "session rejected"}}, None
                response.raise_for_status()
                cookie = response.cookies.get(COOKIE_NAME)
                reply = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise RouterConnectionError(f"Could not talk to the router: {err}") from err
        if not isinstance(reply, dict) or not reply:
            raise RouterConnectionError("The router returned an empty or unusable reply")
        return reply, (cookie.value if cookie else None)


def _is_session_error(reply: dict[str, Any]) -> bool:
    error = reply.get("error")
    if not isinstance(error, dict):
        return False
    message = str(error.get("message", "")).lower()
    return any(word in message for word in _SESSION_ERROR_WORDS)


def _result_of(reply: dict[str, Any]) -> Any:
    error = reply.get("error")
    if isinstance(error, dict):
        raise RouterApiError(str(error.get("message", "unknown error")), error.get("code"))
    if "result" not in reply:
        raise RouterApiError("The router reply has no result")
    return reply["result"]
