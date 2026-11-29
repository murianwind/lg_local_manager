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
class RedirectStatus:
    """What the router's DNS redirect is currently set to (read only)."""

    enabled: bool
    server_ip: str
    scope: str
    devices: tuple[str, ...]  # MAC addresses, upper case
    router_dns: str | None  # the DNS server the router itself uses, if it says so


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

    async def register(self, mac: str) -> bool:
        """Add a device to the redirect list; True if the list changed.

        Refuses when the router redirects every device.
        """
        mac = normalize_mac(mac)
        async with self._lock:
            config = await self._read()
            _require_list_scope(config)
            if mac in _macs(config):
                return False
            await self._write(config, [*config["devices"], {"mac": mac, "desc": ""}])
            return True

    async def unregister(self, mac: str) -> bool:
        """Remove a device from the redirect list; True if the list changed.

        Refuses when the router redirects every device.
        """
        mac = normalize_mac(mac)
        async with self._lock:
            config = await self._read()
            _require_list_scope(config)
            if mac not in _macs(config):
                return False
            remaining = [d for d in config["devices"] if _mac_of(d) != mac]
            await self._write(config, remaining)
            return True

    async def status(self) -> RedirectStatus:
        """Read the current redirect settings without changing anything."""
        config, router_dns = await self._read_with_router_dns()
        enabled, server_ip = config.get("enable"), config.get("ip")
        if not isinstance(enabled, bool) or not isinstance(server_ip, str):
            raise RouterApiError("The DNS redirect config lacks its on/off state or server address")
        return RedirectStatus(enabled, server_ip, config["scope"], tuple(_macs(config)), router_dns)

    async def list_candidates(self) -> list[Station]:
        """Devices on the LAN whose name says they are LG appliances."""
        rows = await self._client.call(_STATIONS)
        if not isinstance(rows, list):
            raise RouterApiError("The router's device list has an unexpected shape")
        stations = [station for row in rows if (station := _station_from(row)) is not None]
        return [s for s in stations if s.name.upper().startswith(_LG_NAME_PREFIXES)]

    async def _read(self) -> dict[str, Any]:
        config, _router_dns = await self._read_with_router_dns()
        return config

    async def _read_with_router_dns(self) -> tuple[dict[str, Any], str | None]:
        result = await self._client.call(_GET)
        config = result.get("config") if isinstance(result, dict) else None
        if not _has_expected_shape(config):
            raise RouterApiError("The DNS redirect config has an unexpected shape")
        router_dns = result.get("router_dns")
        return copy.deepcopy(config), router_dns if isinstance(router_dns, str) else None

    async def _write(self, original: dict[str, Any], devices: list[dict[str, Any]]) -> None:
        updated = {**original, "devices": devices}
        await self._client.call(_SET, updated)
        try:
            actual = await self._read()
        except RouterError:
            await self._restore(original)
            raise
        if _same_settings(actual, updated):
            return
        await self._restore(original)
        raise VerificationError("The router did not keep the new DNS redirect list")

    async def _restore(self, original: dict[str, Any]) -> None:
        """Best effort: put back what was there before a write that could not be confirmed."""
        with contextlib.suppress(RouterError):
            await self._client.call(_SET, original)


def _require_list_scope(config: dict[str, Any]) -> None:
    if config["scope"] != _SCOPE_LIST:
        raise UnsafeScopeError(
            "DNS redirect applies to every device; switch the router to its device list first"
        )


def _station_from(row: Any) -> Station | None:
    """A row without a MAC and an info block cannot be a candidate, so it is left out."""
    if not isinstance(row, dict) or not isinstance(row.get("mac"), str):
        return None
    info = row.get("info")
    if not isinstance(info, dict):
        return None
    return Station(row["mac"], str(info.get("ip", "")), str(info.get("name", "")))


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
