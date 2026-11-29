"""The LG bridge of an appliance, as the registrar needs to stop and restart it.

Unregistering an appliance sends it back to the LG cloud. If the local server's bridge still speaks
for it there, the two would fight over the appliance, so the bridge is stopped first.
"""

from __future__ import annotations

import asyncio
import contextlib

from .links import Links
from .registration import BridgeError
from .rusthinq.client import ManagementClient, ManagementError

BRIDGE_TIMEOUT = 10.0  # how long a stopping bridge may take to disconnect
_POLL = 0.2


class RusthinqBridge:
    def __init__(self, links: Links) -> None:
        self._links = links
        self._client: ManagementClient | None = None
        self._stopped_devices: dict[str, str] = {}  # MAC -> the device whose bridge pause stopped

    def attach(self, client: ManagementClient) -> None:
        """The client exists only once the local server is up, after the registrar was built."""
        self._client = client

    async def pause(self, mac: str) -> bool:
        """Stop the appliance's bridge; True if it was on, False if there was nothing to stop.

        Raises `BridgeError` if it cannot be stopped, after switching it on again, so the
        appliance is left as it was.
        """
        client = self._require_client()
        await self._read(client)
        device = self._links.device_of(mac)
        if device is None:
            # Not knowing which bridge is this appliance's, any running one might be.
            if any(_running(info) for info in client.devices.values()):
                raise BridgeError(
                    "This appliance is not linked to its rusthinq appliance, and a bridge is "
                    "running: link it first"
                )
            return False
        info = client.devices.get(device)
        if info is None or not _running(info):
            return False
        try:
            try:
                await client.bridge(device, "disable")
            except ManagementError as err:
                raise BridgeError(f"The LG bridge could not be stopped: {err}") from err
            stopped = await self._disconnected(client, device)
        except BridgeError:
            raise  # the local server refused to stop it: nothing to undo
        except (Exception, asyncio.CancelledError):
            # A cancel can arrive after the request took effect but before its answer did. The
            # registrar undoes a pause only after it returned; this one never did. Shielded, so a
            # second cancel cannot cut the undo short.
            await asyncio.shield(self._start_again(client, device))
            raise
        if not stopped:
            await self._start_again(client, device)
            raise BridgeError("The LG bridge did not stop")
        self._stopped_devices[mac] = device
        return True

    async def resume(self, mac: str) -> None:
        client = self._require_client()
        # The appliance `pause` stopped, even if its link was changed in the meantime.
        device = self._stopped_devices.pop(mac)
        try:
            await client.bridge(device, "enable")
        except ManagementError as err:
            raise BridgeError(f"The LG bridge could not be started again: {err}") from err

    def _require_client(self) -> ManagementClient:
        if self._client is None:
            raise BridgeError("The local server is not ready")
        return self._client

    async def _read(self, client: ManagementClient) -> None:
        try:
            await client.refresh()
        except ManagementError as err:
            raise BridgeError(f"The local server could not be asked: {err}") from err

    async def _start_again(self, client: ManagementClient, device: str) -> None:
        """Undo a stop; the failure or cancel being handled matters more, so this never raises."""
        with contextlib.suppress(ManagementError):
            await client.bridge(device, "enable")

    async def _disconnected(self, client: ManagementClient, device: str) -> bool:
        try:
            async with asyncio.timeout(BRIDGE_TIMEOUT):
                while True:
                    with contextlib.suppress(ManagementError):  # try again until the time is up
                        await client.refresh()
                        info = client.devices.get(device)
                        if info is None or not info.get("bridged"):
                            return True
                    await asyncio.sleep(_POLL)
        except TimeoutError:
            return False


def _running(info: dict) -> bool:
    """The bridge is on, or still connected to the LG cloud."""
    return bool(info.get("bridgeEnabled") or info.get("bridged"))
