"""Helpers the Home Assistant level tests share."""

from __future__ import annotations

from homeassistant.core import Context
from homeassistant.helpers import entity_registry as er

from custom_components.lg_local_manager.const import DOMAIN

NOTIFY = "custom_components.lg_local_manager.notifications.persistent_notification.async_create"


def entity_id(hass, ha, kind: str, suffix: str) -> str:
    registry = er.async_get(hass)
    unique_id = f"{ha.entry.entry_id}_{suffix}"
    found = registry.async_get_entity_id(kind, DOMAIN, unique_id)
    assert found is not None, f"no {kind} entity with unique id {unique_id}"
    return found


def switch_state(hass, ha, mac: str) -> str:
    return hass.states.get(entity_id(hass, ha, "switch", mac)).state


async def flip(hass, ha, service: str, mac: str, user) -> None:
    await hass.services.async_call(
        "switch",
        service,
        {"entity_id": entity_id(hass, ha, "switch", mac)},
        blocking=True,
        context=Context(user_id=user.id),
    )
