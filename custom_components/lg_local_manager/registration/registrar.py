"""Register and unregister appliances by calling the collaborators in the right order.

Registering needs the responder running and the router's DNS redirect switched on, pointing at
this host and limited to its device list; none of that is changed here, a missing piece is reported
instead. Unregistering pauses the LG bridge first and only then takes the appliance off the
router's list, so an appliance is never left redirected while its bridge still speaks for it; if
the list cannot be edited, a bridge this call paused is resumed, after checking that the
appliance is still on the list.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass

from ..iptime import RedirectStatus, UnsafeScopeError, normalize_mac
from .errors import BridgeError, NotReadyError
from .ports import BridgePort, RedirectPort, ResponderPort

_SCOPE_LIST = "list"


@dataclass(frozen=True)
class Result:
    mac: str
    changed: bool  # did the router's list change
    reconnect_needed: bool  # the appliance must reconnect to Wi-Fi to pick up the change


@dataclass(frozen=True)
class Appliance:
    mac: str
    ip: str
    name: str
    registered: bool


class Registrar:
    def __init__(
        self,
        *,
        redirect: RedirectPort,
        responder: ResponderPort,
        server_ip: str,
        bridge: BridgePort | None = None,
    ) -> None:
        self._redirect = redirect
        self._responder = responder
        self._server_ip = server_ip
        self._bridge = bridge
        self._lock = asyncio.Lock()

    async def register(self, mac: str) -> Result:
        mac = normalize_mac(mac)
        async with self._lock:
            if not self._responder.running:
                raise NotReadyError("The DNS responder is not running")
            status = await self._redirect.status()
            self._require_ready(status)
            changed = await self._redirect.register(mac)
            return Result(mac, changed, reconnect_needed=changed)

    async def unregister(self, mac: str) -> Result:
        mac = normalize_mac(mac)
        async with self._lock:
            status = await self._redirect.status()
            _require_list_scope(status)
            if mac not in status.devices:
                return Result(mac, changed=False, reconnect_needed=False)
            was_running = await self._pause_bridge(mac)  # on failure the list stays as it is
            try:
                changed = await self._redirect.unregister(mac)
            except (Exception, asyncio.CancelledError):
                # A failure or a cancelled caller can leave the appliance half unregistered, so
                # undo the pause; shielded so a second cancel cannot cut the undo short.
                if was_running:
                    await asyncio.shield(self._undo_pause(mac))
                raise
            return Result(mac, changed, reconnect_needed=changed)

    async def appliances(self) -> list[Appliance]:
        """The LG appliances the router knows, each marked registered or not."""
        listed = set((await self._redirect.status()).devices)
        return [
            Appliance(c.mac.upper(), c.ip, c.name, c.mac.upper() in listed)
            for c in await self._redirect.list_candidates()
        ]

    async def _pause_bridge(self, mac: str) -> bool:
        """Pause the bridge if there is one; True if it was running before."""
        if self._bridge is None:
            return False
        return await self._bridge.pause(mac)

    async def _undo_pause(self, mac: str) -> None:
        """Resume the bridge, but only if the router still lists the appliance.

        The failed call may have reached the router before it failed (a lost reply, a cancel), so
        look again instead of assuming. If the appliance is already off the list, it is
        unregistered and the bridge stays paused. If the router cannot be asked, the bridge also
        stays paused: switching it on while the appliance may already talk to LG directly would
        make the two fight over it, whereas a paused bridge is put right by repeating the
        unregister.
        """
        try:
            still_listed = mac in (await self._redirect.status()).devices
        except Exception:  # noqa: BLE001 - whatever went wrong, the original error matters more
            return
        if still_listed:
            await self._resume_bridge(mac)

    async def _resume_bridge(self, mac: str) -> None:
        """Undo a pause after a failure. The original error matters more, so this never raises."""
        with contextlib.suppress(BridgeError):
            await self._bridge.resume(mac)

    def _require_ready(self, status: RedirectStatus) -> None:
        if not status.enabled:
            raise NotReadyError("The router's DNS redirect is switched off")
        if status.server_ip != self._server_ip:
            raise NotReadyError(
                f"The router redirects DNS to {status.server_ip}, not to this host ({self._server_ip})"
            )
        _require_list_scope(status)


def _require_list_scope(status: RedirectStatus) -> None:
    if status.scope != _SCOPE_LIST:
        raise UnsafeScopeError(
            "DNS redirect applies to every device; switch the router to its device list first"
        )
