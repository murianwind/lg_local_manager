"""LG Local Manager: local control of LG ThinQ appliances from Home Assistant."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_ALLOWED_SOURCES,
    CONF_DNS_PORT,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_DNS_PORT,
    DNS_HOST,
)
from .coordinator import LgLocalManagerCoordinator
from .dns_responder import DnsResponder, ResponderConfig, ResponderConfigError, ResponderStartError
from .iptime import DnsRedirectManager, RouterClient
from .registration import Registrar

PLATFORMS = [Platform.SWITCH, Platform.SENSOR]


@dataclass
class RuntimeData:
    coordinator: LgLocalManagerCoordinator
    registrar: Registrar
    responder: DnsResponder


type LgLocalManagerConfigEntry = ConfigEntry[RuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: LgLocalManagerConfigEntry) -> bool:
    redirect = DnsRedirectManager(
        RouterClient(
            entry.data[CONF_URL],
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
            async_get_clientsession(hass),
        )
    )
    try:
        responder = DnsResponder(
            ResponderConfig(
                answer_ip=entry.data[CONF_SERVER_IP],
                upstream=entry.data[CONF_UPSTREAM_DNS],
                allowed_sources=tuple(
                    ipaddress.ip_network(source) for source in entry.data[CONF_ALLOWED_SOURCES]
                ),
            ),
            host=DNS_HOST,
            port=entry.options.get(CONF_DNS_PORT, DEFAULT_DNS_PORT),
        )
    except (ResponderConfigError, ValueError) as err:
        raise ConfigEntryError(f"The saved DNS settings cannot be used: {err}") from err

    registrar = Registrar(
        redirect=redirect, responder=responder, server_ip=entry.data[CONF_SERVER_IP]
    )
    coordinator = LgLocalManagerCoordinator(hass, entry, registrar, responder)

    # Read the router first: a wrong password or an unreachable router should not leave a
    # DNS server running.
    await coordinator.async_config_entry_first_refresh()
    try:
        await responder.start()
    except ResponderStartError as err:
        raise ConfigEntryNotReady(str(err)) from err

    entry.runtime_data = RuntimeData(coordinator, registrar, responder)
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await responder.stop()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LgLocalManagerConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.responder.stop()
    return unloaded
