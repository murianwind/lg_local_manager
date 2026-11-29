"""Fixtures for the Home Assistant level tests.

Steps are synchronous and drive Home Assistant through `hass.loop.run_until_complete`: an
`async def` step would never be awaited by pytest-bdd and the scenario would pass without checking
anything.
"""

from __future__ import annotations

import contextlib
import io
import socket
import tarfile
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from pytest_bdd import given, parsers, then, when
from pytest_homeassistant_custom_component.common import MockConfigEntry

import custom_components.lg_local_manager as integration
from custom_components.lg_local_manager import config_flow
from custom_components.lg_local_manager.const import (
    CONF_ALLOWED_SOURCES,
    CONF_DNS_PORT,
    CONF_HTTPS_PORT,
    CONF_LINKS,
    CONF_MQTT_PORT,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_THINQ1_HTTPS_PORT,
    CONF_THINQ1_PORT,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
)
from custom_components.lg_local_manager.dns_responder import DnsResponder
from custom_components.lg_local_manager.rusthinq import scripts
from tests.ha.fake_rusthinq import FakeRusthinq
from tests.ha.helpers import NOTIFY, flip, switch_state


def free_ports(count: int) -> list[int]:
    """Ports that were free a moment ago (the sockets are held until all are chosen)."""
    with contextlib.ExitStack() as stack:
        socks = [stack.enter_context(socket.socket()) for _ in range(count)]
        for sock in socks:
            sock.bind(("127.0.0.1", 0))
        return [sock.getsockname()[1] for sock in socks]


class StubDaemon:
    """Stands in for `EmbeddedDaemon`: the entry talks to a fake rusthinq instead."""

    version = "0.2.9"
    lines = ()

    def __init__(self, url: str) -> None:
        self.url = url
        self.headers: dict[str, str] = {}

    async def async_start(self) -> None:
        pass

    async def async_stop(self) -> None:
        pass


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
        real_daemon=False,  # run the rusthinq binary instead of the fake
        daemon=None,
        daemon_pid=None,
        daemon_builds=0,
        busy_daemon_port=None,
        responder_starts=0,
        links={},  # router MAC -> rusthinq device id, saved in the entry's options
        busy_daemon_ports=[],  # what the set-up screen's port check reports
        checked_ports=None,
    )


def _scripts_tarball() -> bytes:
    """A rusthinq-scripts release with no drivers: enough for the daemon to start."""
    root = f"rusthinq-scripts-{scripts.COMMIT}"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in (
            (f"{root}/VERSION", f"{scripts.COMMIT} 2026-11-26\n".encode()),
            (f"{root}/drivers/.keep", b""),
            (f"{root}/modules/.keep", b""),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _offline_scripts(monkeypatch, hass, tmp_path):
    """Tests stay offline and keep the daemon's files (CA, drivers) in a temporary directory."""
    tarball = _scripts_tarball()

    async def local(_http, ref=None):
        return tarball

    monkeypatch.setattr(scripts, "download", local)
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))


@pytest.fixture
def fake_daemon(hass, run, socket_enabled):
    """A rusthinq management API on localhost, with no appliance until a scenario adds one."""
    server = FakeRusthinq()
    run(server.start())
    yield server
    run(server.stop())


@pytest.fixture(autouse=True)
def _daemon(monkeypatch, ha, fake_daemon):
    """The entry runs the fake unless a scenario asks for the real binary."""
    real = integration.EmbeddedDaemon

    def build(hass, **kwargs):
        ha.daemon_builds += 1
        if not ha.real_daemon:
            return StubDaemon(fake_daemon.url)
        daemon = ha.daemon = real(hass, **kwargs)
        start = daemon.async_start

        async def recording_start():
            await start()
            ha.daemon_pid = int(daemon.pidfile.read_text())

        daemon.async_start = recording_start
        return daemon

    monkeypatch.setattr(integration, "EmbeddedDaemon", build)


@pytest.fixture(autouse=True)
def _daemon_port_check(monkeypatch, ha):
    """The set-up screen asks whether the appliance ports are free; tests never touch the real 443."""

    def check(ports):
        ha.checked_ports = dict(ports)
        return list(ha.busy_daemon_ports)

    monkeypatch.setattr(config_flow, "busy_ports", check)


@pytest.fixture(autouse=True)
def _count_responder_starts(monkeypatch, ha):
    start = DnsResponder.start

    async def counting(self):
        ha.responder_starts += 1
        await start(self)

    monkeypatch.setattr(DnsResponder, "start", counting)


def _daemon_port_options(ha) -> dict[str, int]:
    """Ports the real daemon can open in a test (the default 443 needs privileges and is shared)."""
    https, mqtt, thinq1_https, thinq1 = free_ports(4)
    return {
        CONF_HTTPS_PORT: ha.busy_daemon_port if ha.busy_daemon_port is not None else https,
        CONF_MQTT_PORT: mqtt,
        CONF_THINQ1_HTTPS_PORT: thinq1_https,
        CONF_THINQ1_PORT: thinq1,
    }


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
            options={
                CONF_DNS_PORT: ha.busy_port if ha.busy_port is not None else 0,
                **_daemon_port_options(ha),
                **({CONF_LINKS: dict(ha.links)} if ha.links else {}),
            },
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
    elif entry is not None and entry.state is ConfigEntryState.FAILED_UNLOAD:
        # What a scenario left running because the unload failed.
        hass.loop.run_until_complete(integration.async_unload_entry(hass, entry))
    if ha.busy_socket is not None:
        ha.busy_socket.close()


# ---- steps that several features use ---------------------------------------------------------


@given("통합이 설정되어 있다")
def _set_up(hass, run, ha, make_entry):
    entry = make_entry()
    run(hass.config_entries.async_setup(entry.entry_id))
    run(hass.async_block_till_done())
    if entry.state is ConfigEntryState.LOADED:
        ha.responder = entry.runtime_data.responder


@then("항목은 불러와진 상태다")
def _loaded(ha):
    assert ha.entry.state is ConfigEntryState.LOADED


@then("항목은 재시도 상태다")
def _setup_retry(ha):
    assert ha.entry.state is ConfigEntryState.SETUP_RETRY


@then("응답기는 멈춰 있다")
def _responder_stopped(ha):
    assert ha.responder is not None
    assert ha.responder.running is False


@given("통합에 저장된 비밀번호가 공유기의 것과 다르다")
def _stale_password(ha):
    ha.stored_password = "an-old-password"


@given("응답기가 쓸 포트를 다른 프로그램이 이미 쓰고 있다")
def _port_taken(ha):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 0))
    ha.busy_socket = sock
    ha.busy_port = sock.getsockname()[1]


@when("항목을 제거한다")
def _remove_entry(hass, run, ha):
    run(hass.config_entries.async_remove(ha.entry.entry_id))
    run(hass.async_block_till_done())


@then(parsers.parse('입력 화면에 "{error}" 오류가 표시된다'))
def _form_error(ctx, error):
    assert ctx.result["type"] is FlowResultType.FORM, ctx.result
    assert ctx.result["errors"]["base"] == error


@pytest.fixture
def notifications():
    return []


@when(parsers.parse('관리자가 가전 "{mac}" 의 스위치를 켠다'))
def _admin_on(hass, run, ha, ctx, notifications, hass_admin_user, mac):
    _call(hass, run, ha, ctx, notifications, "turn_on", mac, hass_admin_user, expect_error=False)


@when(parsers.parse('관리자가 가전 "{mac}" 의 스위치를 끈다'))
def _admin_off(hass, run, ha, ctx, notifications, hass_admin_user, mac):
    _call(hass, run, ha, ctx, notifications, "turn_off", mac, hass_admin_user, expect_error=False)


@when(parsers.parse('관리자가 가전 "{mac}" 의 스위치를 켜려 하면'))
def _admin_try_on(hass, run, ha, ctx, notifications, hass_admin_user, mac):
    _call(hass, run, ha, ctx, notifications, "turn_on", mac, hass_admin_user, expect_error=True)


@when(parsers.parse('관리자가 아닌 사용자가 가전 "{mac}" 의 스위치를 켜려 하면'))
def _regular_try_on(hass, run, ha, ctx, notifications, hass_owner_user, mac):
    # The first user of an instance is its owner, who is an administrator: have one already.
    user = run(hass.auth.async_create_user("Regular", group_ids=["system-users"]))
    _call(hass, run, ha, ctx, notifications, "turn_on", mac, user, expect_error=True)


@then(parsers.parse('가전 "{mac}" 의 스위치는 켜져 있다'))
def _switch_on(hass, ha, mac):
    assert switch_state(hass, ha, mac) == "on"


@then(parsers.parse('가전 "{mac}" 의 스위치는 꺼져 있다'))
def _switch_off(hass, ha, mac):
    assert switch_state(hass, ha, mac) == "off"


@then(parsers.parse('가전 "{mac}" 의 스위치는 사용할 수 없다'))
def _switch_unavailable(hass, ha, mac):
    assert switch_state(hass, ha, mac) == "unavailable"


@then(parsers.parse('가전 "{mac}" 에 대한 재연결 안내 알림이 만들어졌다'))
def _reconnect_notified(notifications, mac):
    assert any(mac in (notification_id or "") for notification_id in notifications)


def _call(hass, run, ha, ctx, notifications, service, mac, user, *, expect_error):
    async def go():
        with patch(
            NOTIFY,
            side_effect=lambda _hass, _message, title=None, notification_id=None: (
                notifications.append(notification_id)
            ),
        ):
            await flip(hass, ha, service, mac, user)

    ctx.error = None
    try:
        run(go())
    except Exception as err:
        if not expect_error:
            raise
        ctx.error = err
    run(hass.async_block_till_done())


@when(parsers.parse('관리자가 가전 "{mac}" 의 스위치를 끄려 하면'))
def _admin_try_off(hass, run, ha, ctx, notifications, hass_admin_user, mac):
    _call(hass, run, ha, ctx, notifications, "turn_off", mac, hass_admin_user, expect_error=True)
