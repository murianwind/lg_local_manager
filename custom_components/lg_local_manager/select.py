# The platform_setup part is adapted from rusthinq-local
# (https://github.com/3735943886/rusthinq-local), GPL-2.0-or-later.

"""IL entities of this platform, created by the ildevice hub, and the link selector.

Each router appliance gets a selector for the rusthinq appliance it is: the pair is what lets the
LG bridge of the right appliance be stopped when it is unregistered.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LgLocalManagerConfigEntry
from .admin import require_admin
from .coordinator import LgLocalManagerCoordinator
from .links import Links
from .registration import Appliance
from .rusthinq.client import ManagementClient
from .rusthinq.platform import platform_setup

_register_appliance_entities = platform_setup(__name__)

NO_LINK = "none"
_SHORT_ID = 8


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LgLocalManagerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    await _register_appliance_entities(hass, entry, async_add_entities)
    coordinator = entry.runtime_data.coordinator
    known: set[str] = set()

    @callback
    def _add_new_appliances() -> None:
        fresh = [a for a in coordinator.data.appliances if a.mac not in known]
        known.update(a.mac for a in fresh)
        if fresh:
            async_add_entities(
                LinkSelect(coordinator, entry.runtime_data.client, entry.runtime_data.links, entry, a)
                for a in fresh
            )

    _add_new_appliances()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_appliances))


def _label(device: str, info: dict[str, Any]) -> str:
    name = info.get("name") or info.get("modelName") or info.get("model") or "?"
    return f"{name} · {device[:_SHORT_ID]}"


class LinkSelect(CoordinatorEntity[LgLocalManagerCoordinator], SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "appliance_link"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: LgLocalManagerCoordinator,
        client: ManagementClient,
        links: Links,
        entry: LgLocalManagerConfigEntry,
        appliance: Appliance,
    ) -> None:
        super().__init__(coordinator)
        self._client = client
        self._links = links
        self._mac = appliance.mac
        self._attr_unique_id = f"{entry.entry_id}_{appliance.mac}_link"
        self._attr_device_info = DeviceInfo(
            connections={(dr.CONNECTION_NETWORK_MAC, dr.format_mac(appliance.mac))},
            name=appliance.name,
            manufacturer="LG",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The local server's appliances come and go on their own.
        self.async_on_remove(self._client.add_listener(self.async_write_ha_state))

    def _choices(self) -> dict[str, str]:
        """Option label -> rusthinq device id: the ones no other appliance is paired with."""
        own = self._links.device_of(self._mac)
        choices = {
            _label(device, info): device
            for device, info in self._client.devices.items()
            if self._links.mac_of(device) in (None, self._mac)
        }
        if own is not None and own not in choices.values():
            choices[_label(own, {})] = own  # paired, but the local server no longer knows it
        return choices

    @property
    def options(self) -> list[str]:
        return [NO_LINK, *self._choices()]

    @property
    def current_option(self) -> str:
        own = self._links.device_of(self._mac)
        if own is None:
            return NO_LINK
        return next(label for label, device in self._choices().items() if device == own)

    @require_admin
    async def async_select_option(self, option: str) -> None:
        if option == NO_LINK:
            self._links.set(self._mac, None)
        else:
            # Home Assistant has checked that the option is one of `options`.
            self._links.set(self._mac, self._choices()[option])
        # Every other appliance's choices changed with this one.
        self.coordinator.async_update_listeners()
