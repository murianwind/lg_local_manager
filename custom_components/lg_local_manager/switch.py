"""One "local control" switch per LG appliance the router knows: on means registered."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LgLocalManagerConfigEntry
from .admin import require_admin
from .const import DOMAIN
from .coordinator import LgLocalManagerCoordinator
from .iptime import RouterError, UnsafeScopeError
from .notifications import async_notify_reconnect
from .registration import Appliance, BridgeError, NotReadyError, Result
from .rusthinq.platform import platform_setup

_register_appliance_entities = platform_setup(__name__)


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
            async_add_entities(ApplianceSwitch(coordinator, entry, a) for a in fresh)

    _add_new_appliances()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_appliances))


class ApplianceSwitch(CoordinatorEntity[LgLocalManagerCoordinator], SwitchEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "local_control"

    def __init__(
        self,
        coordinator: LgLocalManagerCoordinator,
        entry: LgLocalManagerConfigEntry,
        appliance: Appliance,
    ) -> None:
        super().__init__(coordinator)
        self._mac = appliance.mac
        self._attr_unique_id = f"{entry.entry_id}_{appliance.mac}"
        # Identified by MAC, so the device merges with the one another integration creates for
        # the same appliance.
        self._attr_device_info = DeviceInfo(
            connections={(dr.CONNECTION_NETWORK_MAC, dr.format_mac(appliance.mac))},
            name=appliance.name,
            manufacturer="LG",
        )

    @property
    def _appliance(self) -> Appliance | None:
        data = self.coordinator.data
        return next((a for a in data.appliances if a.mac == self._mac), None) if data else None

    @property
    def available(self) -> bool:
        return super().available and self._appliance is not None

    @property
    def is_on(self) -> bool | None:
        appliance = self._appliance
        return None if appliance is None else appliance.registered

    @require_admin
    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._change(self.coordinator.registrar.register)

    @require_admin
    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._change(self.coordinator.registrar.unregister)

    async def _change(self, action: Callable[[str], Awaitable[Result]]) -> None:
        try:
            result = await action(self._mac)
        except (NotReadyError, UnsafeScopeError) as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_ready",
                translation_placeholders={"reason": str(err)},
            ) from err
        except (BridgeError, RouterError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={"reason": str(err)},
            ) from err
        await self.coordinator.async_refresh()
        if result.reconnect_needed:
            appliance = self._appliance
            async_notify_reconnect(
                self.hass,
                self._mac,
                appliance.name if appliance else self._mac,
                registered=appliance.registered if appliance else False,
            )
