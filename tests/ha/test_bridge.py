"""Step definitions for features/bridge.feature."""

from __future__ import annotations

import asyncio
import contextlib

import pytest
from homeassistant.core import Context
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager import bridge as bridge_module
from custom_components.lg_local_manager.const import CONF_LINKS
from tests.ha.helpers import entity_id, flip

scenarios("ha/features/bridge.feature")

BRIDGE_STATES = {
    "켜짐": {"bridgePaired": True, "bridgeEnabled": True, "bridged": True},
    "꺼짐": {"bridgePaired": True, "bridgeEnabled": False, "bridged": False},
    "끊기는 중": {"bridgePaired": True, "bridgeEnabled": False, "bridged": True},
    "짝 지어지지 않음": {"bridgePaired": False, "bridgeEnabled": False, "bridged": False},
}


@pytest.fixture(autouse=True)
def _quick_bridge_timeout(monkeypatch):
    """A bridge that does not stop makes the unregister give up; do not wait the full time."""
    monkeypatch.setattr(bridge_module, "BRIDGE_TIMEOUT", 0.5)


def _bridge_calls(fake_daemon) -> list[str]:
    return [
        action.removeprefix("bridge/")
        for action, _ in fake_daemon.cloud_calls
        if action.startswith("bridge/")
    ]


def _select(hass, run, ha, ctx, mac, option, user, *, expect_error):
    async def go():
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": entity_id(hass, ha, "select", f"{mac}_link"), "option": option},
            blocking=True,
            context=Context(user_id=user.id),
        )

    ctx.error = None
    try:
        run(go())
    except Exception as err:
        if not expect_error:
            raise
        ctx.error = err
    run(hass.async_block_till_done())


# ---- Given -----------------------------------------------------------------------------------


@given(
    parsers.parse('가짜 rusthinq 에 가전 "{device}" 의 이름은 "{name}" 이고 브릿지는 "{state}" 이다')
)
def _add_device(fake_daemon, device, name, state):
    fake_daemon.add_device(device, [], name=name, **BRIDGE_STATES[state])


@given(parsers.parse('가전 "{mac}" 는 rusthinq 가전 "{device}" 에 연결되어 있다'))
def _linked(ha, mac, device):
    ha.links[mac] = device


@given("가짜 rusthinq 는 브릿지를 끄라는 요청에 응하지 않는다")
def _sticky_bridge(fake_daemon):
    fake_daemon.bridge_sticks = True


@given("가짜 rusthinq 는 브릿지를 끈 뒤 1초 뒤에 답한다")
def _slow_disable_reply(fake_daemon):
    fake_daemon.bridge_reply_delay = 1.0


@given("가짜 rusthinq 가 다음 브릿지 요청을 거부한다")
def _refuse_next_bridge_request(fake_daemon):
    fake_daemon.cloud_failure = (409, "stale")


@given("가짜 rusthinq 의 모든 가전은 브릿지가 꺼져 있다")
def _all_bridges_off(fake_daemon):
    for info in fake_daemon.devices.values():
        info.update(BRIDGE_STATES["꺼짐"])


@given(parsers.parse('가짜 rusthinq 의 가전 "{device}" 의 브릿지가 알림 없이 켜졌다'))
def _bridge_switched_on_quietly(fake_daemon, device):
    fake_daemon.devices[device].update(BRIDGE_STATES["켜짐"])


@given("가짜 rusthinq 가 처음 응답을 붙들고 있다")
def _hold_snapshot(fake_daemon):
    fake_daemon.snapshot_gate = asyncio.Event()


@given("가짜 rusthinq 는 가전 목록을 읽게 해 주지 않는다")
def _devices_unreadable(fake_daemon):
    fake_daemon.devices_read_fails = True


@given("공유기가 변경 요청에 실패한다")
def _router_write_fails(router):
    router.fail_set = True


# ---- When ------------------------------------------------------------------------------------


@when(parsers.parse('관리자가 가전 "{mac}" 의 연결로 "{option}" 를 고른다'))
def _choose(hass, run, ha, ctx, hass_admin_user, mac, option):
    _select(hass, run, ha, ctx, mac, option, hass_admin_user, expect_error=False)


@when(parsers.parse('관리자가 가전 "{mac}" 의 연결로 "{option}" 를 고르려 하면'))
def _try_choose(hass, run, ha, ctx, hass_admin_user, mac, option):
    _select(hass, run, ha, ctx, mac, option, hass_admin_user, expect_error=True)


@when(parsers.parse('가전 "{mac}" 의 스위치를 끄는 도중에 취소된다'))
def _cancelled_while_turning_off(hass, run, ha, hass_admin_user, mac):
    async def go():
        call = asyncio.ensure_future(flip(hass, ha, "turn_off", mac, hass_admin_user))
        await asyncio.sleep(0.2)  # the bridge was asked to stop and is being waited for
        call.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await call
        await asyncio.sleep(0.3)  # the undo runs on, shielded from the cancel

    run(go())
    run(hass.async_block_till_done())


@when(parsers.parse('관리자가 아닌 사용자가 가전 "{mac}" 의 연결을 바꾸려 하면'))
def _regular_try_choose(hass, run, ha, ctx, hass_owner_user, mac):
    # The first user of an instance is its owner, who is an administrator: have one already.
    user = run(hass.auth.async_create_user("Regular", group_ids=["system-users"]))
    _select(hass, run, ha, ctx, mac, "none", user, expect_error=True)


# ---- Then ------------------------------------------------------------------------------------


def _state(hass, ha, mac):
    return hass.states.get(entity_id(hass, ha, "select", f"{mac}_link"))


@then(parsers.parse('가전 "{mac}" 의 연결 선택지는 "{options}" 이다'))
def _options(hass, ha, mac, options):
    assert _state(hass, ha, mac).attributes["options"] == options.split(", ")


@then(parsers.parse('가전 "{mac}" 의 연결은 "{option}" 이다'))
def _current(hass, ha, mac, option):
    assert _state(hass, ha, mac).state == option


@then(parsers.parse('저장된 연결은 "{mac}" → "{device}" 이다'))
@then(parsers.parse('저장된 연결은 "{mac}" → "{device}" 뿐이다'))
def _saved_link(ha, mac, device):
    assert dict(ha.entry.options.get(CONF_LINKS, {})) == {mac: device}


@then("저장된 연결은 없다")
def _no_saved_links(ha):
    assert dict(ha.entry.options.get(CONF_LINKS, {})) == {}


@then(parsers.parse('rusthinq 에 브릿지 요청 "{calls}" 이 갔다'))
@then(parsers.parse('rusthinq 에 브릿지 요청 "{calls}" 이 차례로 갔다'))
def _bridge_requests(fake_daemon, calls):
    assert _bridge_calls(fake_daemon) == calls.split(", ")


@then("rusthinq 에는 브릿지 요청이 가지 않았다")
def _no_bridge_requests(fake_daemon):
    assert _bridge_calls(fake_daemon) == []
