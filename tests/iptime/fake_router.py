"""A fake ipTIME router that speaks the beta web UI's JSON-RPC (`POST /cgi/service.cgi`).

It mirrors only what the real router was seen doing in captured traffic: `session/login` hands out
an `efm_session_id` cookie, other calls need that cookie, `network/dns/redirect/get` returns
`{"config": {...}, "router_dns": ...}` and `network/dns/redirect/set` replaces the whole config.
Switches let a scenario break it on purpose (expired session, failing read, ignored write).
"""

from __future__ import annotations

import asyncio
import copy
import secrets
import threading
from typing import Any

from aiohttp import web

SERVICE_PATH = "/cgi/service.cgi"
COOKIE = "efm_session_id"

DEFAULT_CONFIG: dict[str, Any] = {
    "enable": False,
    "target": "custom",
    "ip": "192.168.0.51",
    "scope": "list",
    "devices": [],
    # A field this project does not know about: it must survive every write unchanged.
    "future_field": 7,
}


class FakeRouter:
    def __init__(self, user: str = "admin", password: str = "secret") -> None:
        self.user = user
        self.password = password
        self.config: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.stations: list[dict[str, Any]] = []
        self.calls: list[tuple[str, Any]] = []
        self.login_attempts = 0
        self.fail_get = False
        self.ignore_set = False
        self.fail_set = False  # every write is answered with an error
        self.omit_router_dns = False  # the read leaves out the router's own upstream DNS
        self.no_redirect_api = False  # an older router that does not know the DNS redirect calls
        self.delay_set = 0.0  # seconds a write takes before the router applies it
        self.lose_set_response = False  # a write is applied, but its answer comes far too late
        self.fail_get_after_set = False  # the first write is followed by one failing read
        self.raw_stations: Any = None  # when set, returned verbatim instead of `stations`
        self.expire_next = False
        self.base_url = ""
        self._token: str | None = None
        self._fail_next_get = False
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._runner: web.AppRunner | None = None
        self._started = threading.Event()

    # ---- scenario helpers -------------------------------------------------------------------

    def set_calls(self) -> list[dict[str, Any]]:
        return [params for method, params in self.calls if method == "network/dns/redirect/set"]

    def set_stations(self, rows: list[dict[str, str]]) -> None:
        self.stations = []
        self.add_stations(rows)

    def add_stations(self, rows: list[dict[str, str]]) -> None:
        self.stations += [
            {
                "mac": row["mac"],
                "info": {"ip": row["ip"], "type": "dhcp", "name": row["name"]},
                "connection": {"type": "wireless"},
            }
            for row in rows
        ]

    # ---- server lifecycle -------------------------------------------------------------------

    def start(self) -> None:
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        self._started.wait(timeout=10)

    def stop(self) -> None:
        if self._loop is None:
            return
        asyncio.run_coroutine_threadsafe(self._runner.cleanup(), self._loop).result(timeout=10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=10)

    def _serve(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        app = web.Application()
        app.router.add_post(SERVICE_PATH, self._handle)
        self._runner = web.AppRunner(app)
        self._loop.run_until_complete(self._runner.setup())
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        self._loop.run_until_complete(site.start())
        port = site._server.sockets[0].getsockname()[1]
        self.base_url = f"http://127.0.0.1:{port}"
        self._started.set()
        self._loop.run_forever()

    # ---- request handling -------------------------------------------------------------------

    async def _handle(self, request: web.Request) -> web.Response:
        body = await request.json()
        method, params = body.get("method"), body.get("params")
        self.calls.append((method, params))

        if method == "session/login":
            return self._login(params)
        if request.cookies.get(COOKIE) != self._token or self._token is None:
            return web.json_response({"error": {"code": -32002, "message": "session expired"}})
        if self.expire_next:
            self.expire_next = False
            self._token = None
            return web.json_response({"error": {"code": -32002, "message": "session expired"}})

        if method == "network/dns/redirect/set" and self.lose_set_response:
            self._redirect_set(params)  # applied...
            await asyncio.sleep(2.0)  # ...but the answer does not arrive in time
            return web.json_response({"result": "done"})
        if method == "network/dns/redirect/set" and self.delay_set:
            await asyncio.sleep(self.delay_set)

        handlers = {
            "network/dns/redirect/get": lambda _params: self._redirect_get(),
            "network/dns/redirect/set": self._redirect_set,
            "network/interface/lan/stations": lambda _params: self._stations(),
        }
        handler = handlers.get(method)
        if self.no_redirect_api and method.startswith("network/dns/redirect/"):
            handler = None
        if handler is None:
            return web.json_response({"error": {"code": -32601, "message": "method not found"}})
        return web.json_response(handler(params))

    def _stations(self) -> dict[str, Any]:
        if self.raw_stations is not None:
            return {"result": self.raw_stations}
        return {"result": copy.deepcopy(self.stations)}

    def _redirect_get(self) -> dict[str, Any]:
        if self.fail_get or self._fail_next_get:
            self._fail_next_get = False
            return {"error": {"code": -32000, "message": "internal failure"}}
        result: dict[str, Any] = {"config": copy.deepcopy(self.config)}
        if not self.omit_router_dns:
            result["router_dns"] = "210.220.163.82"
        return {"result": result}

    def _redirect_set(self, params: Any) -> dict[str, Any]:
        if self.fail_set:
            return {"error": {"code": -32000, "message": "internal failure"}}
        if not self.ignore_set:
            self.config = copy.deepcopy(params)
        if self.fail_get_after_set:
            self.fail_get_after_set = False
            self._fail_next_get = True
        return {"result": "done"}

    def _login(self, params: Any) -> web.Response:
        self.login_attempts += 1
        if not params or params.get("id") != self.user or params.get("pw") != self.password:
            return web.json_response({"error": {"code": -32001, "message": "invalid credentials"}})
        self._token = secrets.token_hex(8)
        response = web.json_response({"result": "done"})
        response.set_cookie(COOKIE, self._token)
        return response
