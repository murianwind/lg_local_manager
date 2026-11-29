"""A diagnostic sensor: who has been asking the DNS responder."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import LgLocalManagerConfigEntry
from .const import DOMAIN
from .coordinator import LgLocalManagerCoordinator
from .rusthinq.platform import platform_setup

_register_appliance_entities = platform_setup(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LgLocalManagerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    await _register_appliance_entities(hass, entry, async_add_entities)
    async_add_entities([SeenSourcesSensor(entry.runtime_data.coordinator, entry)])


class SeenSourcesSensor(CoordinatorEntity[LgLocalManagerCoordinator], SensorEntity):
    """Shows whether the router keeps an appliance's own address when it redirects its DNS."""

    _attr_has_entity_name = True
    _attr_translation_key = "seen_sources"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: LgLocalManagerCoordinator, entry: LgLocalManagerConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_seen_sources"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="LG Local Manager",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.seen_sources)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        return {"sources": list(data.seen_sources), "recent_names": list(data.recent_names)}
