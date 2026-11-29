"""Polls the router for the LG appliances it knows and which of them are registered."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, UPDATE_INTERVAL
from .dns_responder import DnsResponder
from .iptime import RouterAuthError, RouterError
from .registration import Appliance, Registrar

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class CoordinatorData:
    appliances: tuple[Appliance, ...]
    seen_sources: tuple[str, ...]  # who has asked the DNS responder recently
    recent_names: tuple[str, ...]  # what they asked for, the latest first


class LgLocalManagerCoordinator(DataUpdateCoordinator[CoordinatorData]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        registrar: Registrar,
        responder: DnsResponder,
    ) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
        )
        self.registrar = registrar
        self.responder = responder

    async def _async_update_data(self) -> CoordinatorData:
        try:
            appliances = await self.registrar.appliances()
        except RouterAuthError as err:
            raise ConfigEntryAuthFailed(
                "The router rejected the administrator credentials"
            ) from err
        except RouterError as err:
            raise UpdateFailed(f"Could not read the router: {err}") from err
        return CoordinatorData(
            tuple(appliances), self.responder.seen_sources, self.responder.recent_names
        )
