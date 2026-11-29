"""Step definitions for features/integration.feature."""

from __future__ import annotations

import socket
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.helpers import entity_registry as er
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.const import DOMAIN
from tests.dns_responder import dnswire

scenarios("ha/features/integration.feature")

NOTIFY = "custom_components.lg_local_manager.notifications.persistent_notification.async_create"


@pytest.fixture
def notifications():
    return []


# ---- helpers ---------------------------------------------------------------------------------


def _entity_id(hass, ha, kind: str, suffix: str) -> str:
    registry = er.async_get(hass)
    unique_id = f"{ha.entry.entry_id}_{suffix}"
    entity_id = registry.async_get_entity_id(kind, DOMAIN, unique_id)
    assert entity_id is not None, f"no {kind} entity with unique id {unique_id}"
    return entity_id


def _switch_macs(hass, ha) -> list[str]:
    registry = er.async_get(hass)
    prefix = f"{ha.entry.entry_id}_"
    return sorted(
        entry.unique_id.removeprefix(prefix)
        for entry in er.async_entries_for_config_entry(registry, ha.entry.entry_id)
        if entry.domain == "switch"
    )


def _switch_state(hass, ha, mac: str) -> str:
    return hass.states.get(_entity_id(hass, ha, "switch", mac)).state


async def _flip(hass, ha, service: str, mac: str, user) -> None:
    await hass.services.async_call(
        "switch",
        service,
        {"entity_id": _entity_id(hass, ha, "switch", mac)},
        blocking=True,
        context=Context(user_id=user.id),
    )


# ---- Given -----------------------------------------------------------------------------------


@given("공유기 DNS 리다이렉트가 꺼져 있다")
def _redirect_off(router):
    router.config["enable"] = False


@given("통합에 저장된 비밀번호가 공유기의 것과 다르다")
def _stale_password(ha):
    ha.stored_password = "an-old-password"


@given("응답기가 쓸 포트를 다른 프로그램이 이미 쓰고 있다")
def _port_taken(ha):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", 0))
    ha.busy_socket = sock
    ha.busy_port = sock.getsockname()[1]


@given("통합이 설정되어 있다")
def _set_up(hass, run, ha, make_entry):
    entry = make_entry()
    run(hass.config_entries.async_setup(entry.entry_id))
    run(hass.async_block_till_done())
    if entry.state is ConfigEntryState.LOADED:
        ha.responder = entry.runtime_data.responder


# ---- When ------------------------------------------------------------------------------------


def _call(hass, run, ha, ctx, notifications, service, mac, user, *, expect_error):
    async def go():
        with patch(
            NOTIFY,
            side_effect=lambda _hass, _message, title=None, notification_id=None: (
                notifications.append(notification_id)
            ),
        ):
            await _flip(hass, ha, service, mac, user)

    ctx.error = None
    try:
        run(go())
    except Exception as err:
        if not expect_error:
            raise
        ctx.error = err
    run(hass.async_block_till_done())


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


@when("공유기에 다음 기기가 새로 연결된다")
def _new_station(router, datatable):
    header, *rows = datatable
    router.add_stations([dict(zip(header, row, strict=True)) for row in rows])


@when("상태를 새로 읽는다")
def _refresh(hass, run, ha):
    run(ha.entry.runtime_data.coordinator.async_refresh())
    run(hass.async_block_till_done())


@when("공유기가 설정 조회에 실패하는 상태에서 상태를 새로 읽는다")
def _refresh_while_router_fails(hass, run, ha, router):
    router.fail_get = True
    _refresh(hass, run, ha)


@when("항목을 제거한다")
def _remove_entry(hass, run, ha):
    run(hass.config_entries.async_remove(ha.entry.entry_id))
    run(hass.async_block_till_done())


@when("가전이 LG 이름을 물어본다")
def _appliance_asks(run, ha):
    port = ha.entry.runtime_data.responder.port
    run(dnswire.exchange(port, dnswire.build_query("common.lgthinq.com", "A")))


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('로컬 제어 스위치는 "{macs}" 에만 있다'))
def _switches_exist_for(hass, ha, macs):
    assert _switch_macs(hass, ha) == sorted(macs.split(", "))


@then("항목은 불러와진 상태다")
def _loaded(ha):
    assert ha.entry.state is ConfigEntryState.LOADED


@then("항목은 설정 오류 상태다")
def _setup_error(ha):
    assert ha.entry.state is ConfigEntryState.SETUP_ERROR


@then("항목은 재시도 상태다")
def _setup_retry(ha):
    assert ha.entry.state is ConfigEntryState.SETUP_RETRY


@then("재인증 흐름이 시작되어 있다")
def _reauth_started(hass, run, ha):
    run(hass.async_block_till_done())
    sources = [
        flow["context"]["source"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ]
    assert "reauth" in sources


@then(parsers.parse('가전 "{mac}" 의 스위치는 켜져 있다'))
def _switch_on(hass, ha, mac):
    assert _switch_state(hass, ha, mac) == "on"


@then(parsers.parse('가전 "{mac}" 의 스위치는 꺼져 있다'))
def _switch_off(hass, ha, mac):
    assert _switch_state(hass, ha, mac) == "off"


@then(parsers.parse('가전 "{mac}" 의 스위치는 사용할 수 없다'))
def _switch_unavailable(hass, ha, mac):
    assert _switch_state(hass, ha, mac) == "unavailable"


@then(parsers.parse('가전 "{mac}" 에 대한 재연결 안내 알림이 만들어졌다'))
def _reconnect_notified(notifications, mac):
    assert any(mac in (notification_id or "") for notification_id in notifications)


@then("응답기는 멈춰 있다")
def _responder_stopped(ha):
    assert ha.responder is not None
    assert ha.responder.running is False


@then(parsers.parse('질의 출발지 센서는 {count:d}개를 보이고 "{ip}" 이 포함된다'))
def _seen_sources_sensor(hass, ha, count, ip):
    state = hass.states.get(_entity_id(hass, ha, "sensor", "seen_sources"))
    assert state.state == str(count)
    assert ip in state.attributes["sources"]
