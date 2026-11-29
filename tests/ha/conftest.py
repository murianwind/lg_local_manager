"""Fixtures for the Home Assistant level tests.

Steps are synchronous and drive Home Assistant through `hass.loop.run_until_complete`: an
`async def` step would never be awaited by pytest-bdd and the scenario would pass without checking
anything.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lg_local_manager.const import (
    CONF_ALLOWED_SOURCES,
    CONF_DNS_PORT,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Let Home Assistant find custom_components/lg_local_manager."""


@pytest.fixture
def run(hass):
    def _run(coro):
        return hass.loop.run_until_complete(coro)

    return _run


@pytest.fixture
def ha():
    """What a scenario has set up so far."""
    return SimpleNamespace(
        local_ip="192.168.0.51",
        stored_password=None,  # None: the router's current one
        busy_port=None,
        busy_socket=None,
        entry=None,
        responder=None,
    )


@pytest.fixture
def make_entry(hass, router, ha):
    """Create (but do not set up) a config entry that points at the fake router."""

    def _make() -> MockConfigEntry:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="ipTIME",
            unique_id=router.base_url,
            data={
                CONF_URL: router.base_url,
                CONF_USERNAME: router.user,
                CONF_PASSWORD: ha.stored_password or router.password,
                CONF_SERVER_IP: "192.168.0.51",
                CONF_UPSTREAM_DNS: "210.220.163.82",
                CONF_ALLOWED_SOURCES: ["127.0.0.0/8"],
            },
            options={CONF_DNS_PORT: ha.busy_port if ha.busy_port is not None else 0},
        )
        entry.add_to_hass(hass)
        ha.entry = entry
        return entry

    return _make


@pytest.fixture(autouse=True)
def _tear_down_entry(hass, ha):
    """Unload what a scenario set up, so Home Assistant's own leak checks stay quiet."""
    yield
    entry = ha.entry
    if entry is not None and entry.state is ConfigEntryState.LOADED:
        hass.loop.run_until_complete(hass.config_entries.async_unload(entry.entry_id))
    if ha.busy_socket is not None:
        ha.busy_socket.close()
