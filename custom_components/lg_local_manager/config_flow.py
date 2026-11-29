"""Set-up screen (the router's address and administrator account, everything else is derived)
and the LG account options."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components import network
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import (
    CONF_ALLOWED_SOURCES,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
    daemon_ports,
)
from .iptime import (
    DnsRedirectManager,
    RedirectStatus,
    RouterApiError,
    RouterAuthError,
    RouterClient,
    RouterConnectionError,
)
from .rusthinq.client import ManagementError
from .rusthinq.embedded import busy_ports

_LOGGER = logging.getLogger(__name__)

# How long the LG account options wait for the local server's first answer.
CONNECT_TIMEOUT = 5.0

# How wide the DNS responder's allowed network is made around this host: its own /24.
_ALLOWED_PREFIX = 24


def normalize_url(raw: str) -> str:
    """`192.168.0.1` and `http://192.168.0.1/` both become `http://192.168.0.1`."""
    url = raw.strip().rstrip("/")
    return url if "://" in url else f"http://{url}"


class LgLocalManagerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return LgAccountOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"problems": ""}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            status, error = await self._probe(
                url, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if status is None:
                errors["base"] = error
            elif problems := await self.hass.async_add_executor_job(busy_ports, daemon_ports({})):
                # Appliances always open 443 and 8883: the user has to free them.
                errors["base"] = "ports_unavailable"
                placeholders["problems"] = "; ".join(problems)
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
            description_placeholders=placeholders,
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


def _account_menu(account: Mapping[str, Any]) -> list[str]:
    """What can be done with the LG account as the daemon reports it.

    A refresh retries the saved credentials, so it is offered whenever some are stored, also
    when LG has ended the session and the account is signed out.
    """
    if account.get("loggedIn"):
        return ["logout", "refresh"]
    return ["login", "refresh"] if account.get("stored") else ["login"]


class LgAccountOptionsFlow(OptionsFlow):
    """Sign the daemon in to LG, out, or in again with the saved credentials.

    With an LG account the daemon names appliances as the LG ThinQ app does, and its per-device
    bridge keeps that app working.
    """

    def __init__(self) -> None:
        self._sign_in_url = ""

    @property
    def _client(self):
        return self.config_entry.runtime_data.client

    def _done(self) -> ConfigFlowResult:
        # The options are the integration's own (ports); signing in changes none of them.
        return self.async_create_entry(data=dict(self.config_entry.options))

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_loaded")
        # The features arrive with the first answer; until then "no bridge" would be a guess.
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                await self._client.connected.wait()
        except TimeoutError:
            return self.async_abort(reason="not_connected")
        if not self._client.features.get("bridge"):
            return self.async_abort(reason="no_bridge")
        try:
            # Not the cached status: right after a start it has not been read yet.
            account = await self._client.read_account()
        except ManagementError as err:
            return self.async_abort(
                reason="cloud_failed", description_placeholders={"problem": str(err)}
            )
        signed_in = bool(account.get("loggedIn"))
        return self.async_show_menu(
            step_id="init",
            menu_options=_account_menu(account),
            description_placeholders={
                "state": f"signed in ({account.get('country') or '?'})"
                if signed_in
                else "not signed in",
                "error": account.get("error") or "none",
            },
        )

    async def async_step_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"problem": ""}
        if user_input is not None:
            try:
                self._sign_in_url = await self._client.cloud_login(user_input["country"])
            except ManagementError as err:
                errors["base"] = "cloud_failed"
                placeholders["problem"] = str(err)
            else:
                return await self.async_step_login_complete()
        default = self._client.account.get("country") or self.hass.config.country or "KR"
        return self.async_show_form(
            step_id="login",
            data_schema=vol.Schema({vol.Required("country", default=default): str}),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_login_complete(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"sign_in_url": self._sign_in_url, "problem": ""}
        if user_input is not None:
            try:
                await self._client.cloud_complete(user_input["url"].strip())
            except ManagementError as err:
                errors["base"] = "cloud_failed"
                placeholders["problem"] = str(err)
            else:
                return self._done()
        return self.async_show_form(
            step_id="login_complete",
            data_schema=vol.Schema(
                {
                    vol.Required("url"): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.URL)
                    )
                }
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_logout(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"problem": ""}
        if user_input is not None:
            try:
                await self._client.cloud_logout()
            except ManagementError as err:
                errors["base"] = "cloud_failed"
                placeholders["problem"] = str(err)
            else:
                return self._done()
        return self.async_show_form(
            step_id="logout",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_refresh(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        try:
            await self._client.cloud_refresh()
        except ManagementError as err:
            return self.async_abort(
                reason="cloud_failed", description_placeholders={"problem": str(err)}
            )
        return self._done()
