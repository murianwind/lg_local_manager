"""LG Local Manager: local control of LG ThinQ appliances from Home Assistant."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import TYPE_CHECKING

# The platform modules, and `ildevice_ha.entity` (the hub's entity classes, which import the Home
# Assistant component of each platform), load with this module, in the import executor job that
# loads the integration. Otherwise forwarding the entry imports them in the import executor,
# behind every other integration's imports while Home Assistant starts.
import ildevice_ha.entity  # noqa: F401
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from ildevice_ha.attach import build_hub
from ildevice_ha.const import CONF_AUTO_ADD, CONF_IL_PREFIX
from ildevice_ha.core.memory import InProcessTransport

from .const import (
    CONF_ALLOWED_SOURCES,
    CONF_DNS_PORT,
    CONF_HTTPS_PORT,
    CONF_MQTT_PORT,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_THINQ1_HTTPS_PORT,
    CONF_THINQ1_PORT,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_DNS_PORT,
    DEFAULT_PORTS,
    DEFAULT_PREFIX,
    DNS_HOST,
    DOMAIN,
)
from .coordinator import LgLocalManagerCoordinator
from .dns_responder import DnsResponder, ResponderConfig, ResponderConfigError, ResponderStartError
from .iptime import DnsRedirectManager, RouterClient
from .registration import Registrar
from .rusthinq.client import ManagementClient
from .rusthinq.embedded import DaemonError, EmbeddedDaemon, PortsUnavailable, ports_issue
from .rusthinq.retained import RetainedStore
from .rusthinq.status import DeviceStatus

# Every platform an appliance entity can have: the ildevice hub creates them as descriptors arrive.
PLATFORMS = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.COVER,
    Platform.EVENT,
    Platform.FAN,
    Platform.HUMIDIFIER,
    Platform.IMAGE,
    Platform.LIGHT,
    Platform.LOCK,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SIREN,
    Platform.SWITCH,
    Platform.TEXT,
    Platform.VACUUM,
    Platform.VALVE,
]

if TYPE_CHECKING:
    from ildevice_ha.hub import IlHub


@dataclass
class RuntimeData:
    coordinator: LgLocalManagerCoordinator
    registrar: Registrar
    responder: DnsResponder
    daemon: EmbeddedDaemon
    client: ManagementClient
    hub: IlHub
    status: DeviceStatus


type LgLocalManagerConfigEntry = ConfigEntry[RuntimeData]


def _daemon_ports(entry: ConfigEntry) -> dict[str, int]:
    ports = {**DEFAULT_PORTS, **{k: v for k, v in entry.options.items() if k in DEFAULT_PORTS}}
    return {
        "https": ports[CONF_HTTPS_PORT],
        "mqtt": ports[CONF_MQTT_PORT],
        "thinq1_https": ports[CONF_THINQ1_HTTPS_PORT],
        "thinq1": ports[CONF_THINQ1_PORT],
    }


def _build_responder(entry: ConfigEntry) -> DnsResponder:
    try:
        return DnsResponder(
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


async def _start_daemon(hass: HomeAssistant, entry: ConfigEntry) -> EmbeddedDaemon:
    daemon = EmbeddedDaemon(hass, ports=_daemon_ports(entry), prefix=DEFAULT_PREFIX)
    try:
        await daemon.async_start()
    except DaemonError as err:
        await daemon.async_stop()
        if isinstance(err, PortsUnavailable):
            ports_issue(hass, err.problems)
        raise ConfigEntryNotReady(str(err)) from err
    ports_issue(hass, None)
    return daemon


async def async_setup_entry(hass: HomeAssistant, entry: LgLocalManagerConfigEntry) -> bool:
    redirect = DnsRedirectManager(
        RouterClient(
            entry.data[CONF_URL],
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
            async_get_clientsession(hass),
        )
    )
    responder = _build_responder(entry)
    registrar = Registrar(
        redirect=redirect, responder=responder, server_ip=entry.data[CONF_SERVER_IP]
    )
    coordinator = LgLocalManagerCoordinator(hass, entry, registrar, responder)

    # Read the router first: a wrong password or an unreachable router should not leave
    # anything running. The daemon comes before the DNS responder, so no appliance is ever
    # sent to an address nothing listens on.
    await coordinator.async_config_entry_first_refresh()
    daemon = await _start_daemon(hass, entry)
    try:
        await responder.start()
    except ResponderStartError as err:
        await daemon.async_stop()
        raise ConfigEntryNotReady(str(err)) from err

    client: ManagementClient | None = None

    async def stop(_event: Event) -> None:
        # Home Assistant does not unload entries when it stops. The client first: once the
        # daemon is gone, its reconnect loop would try again on a session that is closing.
        if client is not None:
            await client.stop()
        await daemon.async_stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))

    transport = InProcessTransport()
    # Every device of the daemon is the user's own appliance: add it, never offer it.
    hub = build_hub(
        hass, {CONF_IL_PREFIX: DEFAULT_PREFIX, CONF_AUTO_ADD: True}, transport, DOMAIN, entry.entry_id
    )
    retained = RetainedStore(hass, entry.entry_id, transport, DEFAULT_PREFIX)
    await retained.async_restore()
    client = ManagementClient(
        async_get_clientsession(hass), daemon.url, transport, DEFAULT_PREFIX, headers=daemon.headers
    )
    entry.async_on_unload(await retained.start(client))
    status = DeviceStatus(hass, entry, client)
    entry.async_on_unload(status.start())
    entry.runtime_data = RuntimeData(
        coordinator, registrar, responder, daemon, client, hub, status
    )
    try:
        # Before the platforms: the hub and `DeviceStatus` hold their entities until each
        # platform is registered.
        await hub.async_start()
        await client.start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception as err:
        await client.stop()
        await hub.async_stop()
        await daemon.async_stop()
        await responder.stop()
        if isinstance(err, ConfigEntryNotReady | ConfigEntryError):
            raise
        raise ConfigEntryNotReady(f"could not start: {err}") from err
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LgLocalManagerConfigEntry) -> bool:
    data = entry.runtime_data
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # Only now: an entry whose platforms stayed loaded must keep its working client.
        await data.client.stop()
        await data.hub.async_stop()
        await data.daemon.async_stop()
        await data.responder.stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: LgLocalManagerConfigEntry) -> None:
    """Forget the appliance state the daemon's devices left in Home Assistant's storage."""
    await RetainedStore.async_remove(hass, entry.entry_id)
