"""Which rusthinq appliance is which router appliance.

The router knows an appliance by its MAC, the local server by its own device id, and neither tells
the other. The user pairs them once; the pairs live in the config entry's options, so they are in
Home Assistant's backups.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_LINKS


class Links:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry

    @property
    def _links(self) -> dict[str, str]:
        return dict(self._entry.options.get(CONF_LINKS, {}))

    def device_of(self, mac: str) -> str | None:
        """The rusthinq device id paired with this MAC, if any."""
        return self._links.get(mac)

    def mac_of(self, device: str) -> str | None:
        """The MAC this rusthinq device is paired with, if any."""
        return next((mac for mac, linked in self._links.items() if linked == device), None)

    def set(self, mac: str, device: str | None) -> None:
        """Pair a MAC with a device, or with none (None)."""
        links = {m: d for m, d in self._links.items() if m != mac}
        if device is not None:
            links[mac] = device
        self._hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, CONF_LINKS: links}
        )
