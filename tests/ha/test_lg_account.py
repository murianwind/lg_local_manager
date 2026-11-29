"""Step definitions for features/lg_account.feature."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager import config_flow
from custom_components.lg_local_manager.const import DOMAIN
from custom_components.lg_local_manager.rusthinq import client as client_module

scenarios("ha/features/lg_account.feature")


@pytest.fixture(autouse=True)
def _quick_connect_timeout(monkeypatch):
    """A daemon that never answers makes the options give up; do not wait the full time."""
    monkeypatch.setattr(config_flow, "CONNECT_TIMEOUT", 0.3)


@pytest.fixture(autouse=True)
def _quick_status(monkeypatch):
    """The client re-reads the LG account shortly after a change; do not wait the full second."""
    monkeypatch.setattr(client_module, "STATUS_SETTLE", 0.05)


# ---- Given -----------------------------------------------------------------------------------


@given("LG 계정에 로그인되어 있다")
def _signed_in(fake_daemon):
    fake_daemon.account.update(loggedIn=True, stored=True, country="KR")


@given("LG 계정은 로그인이 풀렸지만 자격 증명이 저장되어 있다")
def _signed_out_but_stored(fake_daemon):
    fake_daemon.account.update(loggedIn=False, stored=True, country="KR")


@given("가짜 rusthinq 가 처음 응답을 붙들고 있다")
def _hold_snapshot(fake_daemon):
    fake_daemon.snapshot_gate = asyncio.Event()


@given("가짜 rusthinq 가 LG 계정 상태 응답을 붙들고 있다")
def _hold_account(fake_daemon):
    fake_daemon.cloud_gate = asyncio.Event()


@given("가짜 rusthinq 가 LG 계정 상태를 읽게 해 주지 않는다")
def _account_unreadable(fake_daemon):
    fake_daemon.cloud_read_fails = True


@given("가짜 rusthinq 에는 LG 브릿지가 없다")
def _no_bridge(fake_daemon):
    fake_daemon.bridge = False


@given("LG가 다음 로그인 요청을 거부한다")
def _lg_refuses(fake_daemon):
    fake_daemon.cloud_failure = (400, "bad address")


# ---- When ------------------------------------------------------------------------------------


def _options(hass):
    return hass.config_entries.options


@when("사용자가 LG 계정 옵션을 연다")
def _open_options(hass, run, ha, ctx):
    ctx.before = dict(ha.entry.options)
    ctx.result = run(_options(hass).async_init(ha.entry.entry_id))


@when("첫 응답이 풀리는 동안 사용자가 LG 계정 옵션을 연다")
def _open_while_released(hass, run, ha, ctx, fake_daemon):
    async def go():
        opening = asyncio.ensure_future(_options(hass).async_init(ha.entry.entry_id))
        await asyncio.sleep(0.2)
        assert not opening.done(), "the flow did not wait for the daemon"
        fake_daemon.snapshot_gate.set()
        return await opening

    ctx.before = dict(ha.entry.options)
    ctx.result = run(go())


@when("계정 상태 응답이 풀리는 동안 사용자가 LG 계정 옵션을 연다")
def _open_while_account_released(hass, run, ha, ctx, fake_daemon):
    async def go():
        async with asyncio.timeout(5):
            while not ha.entry.runtime_data.client.connected.is_set():
                await asyncio.sleep(0.02)
        opening = asyncio.ensure_future(_options(hass).async_init(ha.entry.entry_id))
        await asyncio.sleep(0.2)
        assert not opening.done(), "the flow did not wait for the account status"
        fake_daemon.cloud_gate.set()
        return await opening

    ctx.before = dict(ha.entry.options)
    ctx.result = run(go())


@when(parsers.parse('사용자가 LG 계정 옵션에서 "{step}" 을 고른다'))
@when(parsers.parse('사용자가 LG 계정 옵션에서 "{step}" 를 고른다'))
def _choose(hass, run, ha, ctx, step):
    _open_options(hass, run, ha, ctx)
    ctx.result = run(
        _options(hass).async_configure(ctx.result["flow_id"], {"next_step_id": step})
    )


def _submit(hass, run, ctx, answer):
    ctx.result = run(_options(hass).async_configure(ctx.result["flow_id"], answer))


@when(parsers.parse('국가 "{country}" 을 입력한다'))
def _country(hass, run, ctx, country):
    _submit(hass, run, ctx, {"country": country})


@when(parsers.parse('로그인 후 주소 "{url}" 를 붙여 넣는다'))
def _paste(hass, run, ctx, url):
    _submit(hass, run, ctx, {"url": url})


@when("로그아웃을 확인한다")
def _confirm_logout(hass, run, ctx):
    _submit(hass, run, ctx, {})


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('옵션 메뉴는 "{options}" 이다'))
def _menu(ctx, options):
    assert ctx.result["type"] is FlowResultType.MENU, ctx.result
    assert ctx.result["menu_options"] == options.split(", ")


@then("LG 로그인 주소가 안내된다")
def _sign_in_url(ctx):
    assert ctx.result["type"] is FlowResultType.FORM, ctx.result
    assert ctx.result["step_id"] == "login_complete"
    assert ctx.result["description_placeholders"]["sign_in_url"].startswith("https://")


def _saved(ctx):
    assert ctx.result["type"] is FlowResultType.CREATE_ENTRY, ctx.result


@then("옵션이 저장되고 LG 계정은 로그인된 상태다")
def _saved_signed_in(ctx, fake_daemon):
    _saved(ctx)
    assert fake_daemon.account["loggedIn"] is True


@then("옵션이 저장되고 LG 계정은 로그인하지 않은 상태다")
def _saved_signed_out(ctx, fake_daemon):
    _saved(ctx)
    assert fake_daemon.account["loggedIn"] is False


@then("LG 계정은 로그인하지 않은 상태다")
def _signed_out(fake_daemon):
    assert fake_daemon.account["loggedIn"] is False


@then("옵션이 저장되고 다시 로그인을 요청했다")
def _refreshed(ctx, fake_daemon):
    _saved(ctx)
    assert [action for action, _ in fake_daemon.cloud_calls] == ["refresh"]


@then(parsers.parse('LG에는 공백 없는 주소 "{url}" 가 전달되었다'))
def _url_sent(fake_daemon, url):
    assert ("login/complete", {"url": url}) in fake_daemon.cloud_calls


@then("LG 계정 센서는 켜져 있다")
def _account_sensor(hass, run, ha):
    unique_id = f"{ha.entry.entry_id}-lg-account"

    def sensor_on() -> bool:
        entity_id = er.async_get(hass).async_get_entity_id("binary_sensor", DOMAIN, unique_id)
        state = hass.states.get(entity_id) if entity_id else None
        return state is not None and state.state == "on"

    async def wait() -> None:
        async with asyncio.timeout(5):
            while not sensor_on():
                await asyncio.sleep(0.02)
                await hass.async_block_till_done()

    run(wait())


@then(parsers.parse('옵션이 "{reason}" 이유로 중단된다'))
def _aborted(ctx, reason):
    assert ctx.result["type"] is FlowResultType.ABORT, ctx.result
    assert ctx.result["reason"] == reason


@then("저장된 DNS 포트 옵션은 그대로다")
def _options_kept(ha, ctx):
    assert dict(ha.entry.options) == ctx.before
