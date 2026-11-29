"""Set-up screen: the router's address and administrator account, everything else is derived."""

from __future__ import annotations

import ipaddress
import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components import network
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_ALLOWED_SOURCES,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
)
from .iptime import (
    DnsRedirectManager,
    RedirectStatus,
    RouterApiError,
    RouterAuthError,
    RouterClient,
    RouterConnectionError,
)

_LOGGER = logging.getLogger(__name__)

# How wide the DNS responder's allowed network is made around this host: its own /24.
_ALLOWED_PREFIX = 24


def normalize_url(raw: str) -> str:
    """`192.168.0.1` and `http://192.168.0.1/` both become `http://192.168.0.1`."""
    url = raw.strip().rstrip("/")
    return url if "://" in url else f"http://{url}"


class LgLocalManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            status, error = await self._probe(
                url, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if status is None:
                errors["base"] = error
            else:
                return await self._create(url, user_input, status)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL): str,
                    vol.Required(CONF_USERNAME, default="admin"): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            status, error = await self._probe(
                entry.data[CONF_URL], entry.data[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if status is None:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"url": entry.data[CONF_URL]},
            errors=errors,
        )

    async def _probe(
        self, url: str, username: str, password: str
    ) -> tuple[RedirectStatus | None, str]:
        """Log in and read the redirect settings; (status, "") or (None, error key)."""
        manager = DnsRedirectManager(
            RouterClient(url, username, password, async_get_clientsession(self.hass))
        )
        try:
            return await manager.status(), ""
        except RouterAuthError:
            return None, "invalid_auth"
        except RouterConnectionError:
            return None, "cannot_connect"
        except RouterApiError:
            return None, "unsupported_router"
        except Exception:
            _LOGGER.exception("Unexpected error while talking to the router")
            return None, "unknown"

    async def _create(
        self, url: str, user_input: dict[str, Any], status: RedirectStatus
    ) -> ConfigFlowResult:
        if not status.router_dns:
            return self.async_abort(reason="no_upstream_dns")
        server_ip = await self._local_ip(url)
        if server_ip is None:
            return self.async_abort(reason="no_local_ip")

        await self.async_set_unique_id(url)
        self._abort_if_unique_id_configured()
        allowed = ipaddress.ip_network(f"{server_ip}/{_ALLOWED_PREFIX}", strict=False)
        return self.async_create_entry(
            title=url.split("://", 1)[1],
            data={
                CONF_URL: url,
                CONF_USERNAME: user_input[CONF_USERNAME],
                CONF_PASSWORD: user_input[CONF_PASSWORD],
                CONF_SERVER_IP: server_ip,
                CONF_UPSTREAM_DNS: status.router_dns,
                CONF_ALLOWED_SOURCES: [str(allowed)],
            },
        )

    async def _local_ip(self, router_url: str) -> str | None:
        """This host's address on the network the router is on, or None if that is unclear."""
        host = router_url.split("://", 1)[1].split("/", 1)[0].rsplit(":", 1)[0]
        try:
            ipaddress.ip_address(host)
            kwargs: dict[str, Any] = {"target_ip": host}
        except ValueError:
            kwargs = {}  # a name: let Home Assistant pick its default route
        try:
            candidate = await network.async_get_source_ip(self.hass, **kwargs)
            address = ipaddress.IPv4Address(candidate)
        except (HomeAssistantError, ValueError):
            return None
        if address.is_loopback or address.is_unspecified or address.is_link_local:
            return None
        return str(address)
