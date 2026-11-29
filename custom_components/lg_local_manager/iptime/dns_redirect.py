"""Edit the router's "DNS redirect target devices" list, and nothing else.

The router has one call to read the whole DNS redirect config and one to replace it. Every change
therefore reads the config, copies it, changes only `devices`, writes it back, reads it again and
checks. All other fields (enable, server address, scope, fields this code does not know) are
sent back exactly as they were read.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import re
from dataclasses import dataclass
from typing import Any

from .client import RouterClient
from .errors import (
    InvalidMacError,
    RouterApiError,
    RouterError,
    UnsafeScopeError,
    VerificationError,
)

_GET = "network/dns/redirect/get"
_SET = "network/dns/redirect/set"
_STATIONS = "network/interface/lan/stations"
_SCOPE_LIST = "list"
_LG_NAME_PREFIXES = ("LG_", "LGE_")
_MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")


@dataclass(frozen=True)
class Station:
    """A device the router currently knows about."""

    mac: str
    ip: str
    name: str


def normalize_mac(mac: str) -> str:
    normalized = mac.strip().upper().replace("-", ":")
    if not _MAC.match(normalized):
        raise InvalidMacError(f"Not a MAC address: {mac!r}")
    return normalized


class DnsRedirectManager:
    def __init__(self, client: RouterClient) -> None:
        self._client = client
        self._lock = asyncio.Lock()

    async def register(self, mac: str) -> None:
        """Add a device to the redirect list. Refuses when the router redirects every device."""
        mac = normalize_mac(mac)
        async with self._lock:
            config = await self._read()
            if config["scope"] != _SCOPE_LIST:
                raise UnsafeScopeError(
                    "DNS redirect applies to every device; "
                    "switch the router to its device list first"
                )
            if mac in _macs(config):
                return
            await self._write(config, [*config["devices"], {"mac": mac, "desc": ""}])

    async def unregister(self, mac: str) -> None:
        """Remove a device from the redirect list."""
        mac = normalize_mac(mac)
        async with self._lock:
            config = await self._read()
            if mac not in _macs(config):
                return
            remaining = [d for d in config["devices"] if _mac_of(d) != mac]
            await self._write(config, remaining)

    async def list_candidates(self) -> list[Station]:
        """Devices on the LAN whose name says they are LG appliances."""
        rows = await self._client.call(_STATIONS)
        stations = [
            Station(row["mac"], row["info"].get("ip", ""), row["info"].get("name", ""))
            for row in rows
        ]
        return [s for s in stations if s.name.upper().startswith(_LG_NAME_PREFIXES)]

    async def _read(self) -> dict[str, Any]:
        result = await self._client.call(_GET)
        config = result.get("config") if isinstance(result, dict) else None
        if not _has_expected_shape(config):
            raise RouterApiError("The DNS redirect config has an unexpected shape")
        return copy.deepcopy(config)

    async def _write(self, original: dict[str, Any], devices: list[dict[str, Any]]) -> None:
        updated = {**original, "devices": devices}
        await self._client.call(_SET, updated)
        if _same_settings(await self._read(), updated):
            return
        # Best effort: put back what was there before, then report the failure.
        with contextlib.suppress(RouterError):
            await self._client.call(_SET, original)
        raise VerificationError("The router did not keep the new DNS redirect list")


def _has_expected_shape(config: Any) -> bool:
    return (
        isinstance(config, dict)
        and isinstance(config.get("scope"), str)
        and isinstance(config.get("devices"), list)
        and all(isinstance(d, dict) and isinstance(d.get("mac"), str) for d in config["devices"])
    )


def _mac_of(device: dict[str, Any]) -> str:
    return str(device["mac"]).upper()


def _macs(config: dict[str, Any]) -> list[str]:
    return [_mac_of(device) for device in config["devices"]]


def _without_devices(config: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in config.items() if key != "devices"}


def _same_settings(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    """Same fields, with the device list compared by MAC (the router may rewrite descriptions)."""
    return _without_devices(actual) == _without_devices(expected) and _macs(actual) == _macs(
        expected
    )
