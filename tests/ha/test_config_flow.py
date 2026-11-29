"""Step definitions for features/config_flow.feature."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.const import (
    CONF_ALLOWED_SOURCES,
    CONF_PASSWORD,
    CONF_SERVER_IP,
    CONF_UPSTREAM_DNS,
    CONF_URL,
    DOMAIN,
)

scenarios("ha/features/config_flow.feature")

SOURCE_IP = "custom_components.lg_local_manager.config_flow.network.async_get_source_ip"


def _source_ip_patch(ha):
    if ha.local_ip is None:
        return patch(SOURCE_IP, side_effect=HomeAssistantError("no IPv4 address"))
    return patch(SOURCE_IP, return_value=ha.local_ip)


# ---- Given -----------------------------------------------------------------------------------


@given(parsers.parse('HA의 주소는 "{ip}" 이다'))
def _local_ip(ha, ip):
    ha.local_ip = ip


@given("HA의 주소를 알 수 없다")
def _no_local_ip(ha):
    ha.local_ip = None


@given("공유기가 DNS 리다이렉트 기능을 제공하지 않는다")
def _no_redirect_api(router):
    router.no_redirect_api = True


@given("가전이 접속할 포트를 다른 프로그램이 쓰고 있다")
def _daemon_ports_busy(ha):
    ha.busy_daemon_ports = ["port 443 (https) is already in use"]


@given("이미 설정된 항목이 있다")
def _existing_entry(make_entry):
    make_entry()


# ---- When ------------------------------------------------------------------------------------


def _submit(hass, run, ha, ctx, url, user, password):
    async def go():
        with _source_ip_patch(ha):
            started = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
            assert started["type"] is FlowResultType.FORM
            return await hass.config_entries.flow.async_configure(
                started["flow_id"],
                {CONF_URL: url, "username": user, CONF_PASSWORD: password},
            )

    ctx.result = run(go())


@when(parsers.parse('사용자가 공유기 주소와 계정 "{user}" / "{password}" 을 입력한다'))
def _enter(hass, run, ha, ctx, router, user, password):
    _submit(hass, run, ha, ctx, router.base_url, user, password)


@when(parsers.parse('사용자가 http:// 없이 공유기 주소와 계정 "{user}" / "{password}" 을 입력한다'))
def _enter_without_scheme(hass, run, ha, ctx, router, user, password):
    ha.typed_url = router.base_url.removeprefix("http://")
    _submit(hass, run, ha, ctx, ha.typed_url, user, password)


@when(parsers.parse('사용자가 닫힌 주소와 계정 "{user}" / "{password}" 을 입력한다'))
def _enter_closed(hass, run, ha, ctx, closed_url, user, password):
    _submit(hass, run, ha, ctx, closed_url, user, password)


@when("사용자가 설정 화면을 시작한다")
def _start_flow(hass, run, ctx):
    ctx.result = run(hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"}))


@when(parsers.parse('재인증을 시작해 새 비밀번호 "{password}" 을 입력한다'))
def _reauth(hass, run, ha, ctx, password):
    async def go():
        ha.entry.async_start_reauth(hass)
        await hass.async_block_till_done()
        flows = [
            flow
            for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
            if flow["context"]["source"] == "reauth"
        ]
        assert flows, "no reauth flow was started"
        return await hass.config_entries.flow.async_configure(
            flows[0]["flow_id"], {CONF_PASSWORD: password}
        )

    ctx.result = run(go())
    run(hass.async_block_till_done())


# ---- Then ------------------------------------------------------------------------------------


def _created_data(ctx) -> dict:
    assert ctx.result["type"] is FlowResultType.CREATE_ENTRY, ctx.result
    return ctx.result["data"]


@then(parsers.parse('확인한 포트는 "{ports}" 이다'))
def _checked_ports(ha, ports):
    expected = dict(pair.split("=") for pair in ports.split(", "))
    assert {name: str(port) for name, port in ha.checked_ports.items()} == expected


@then("항목이 만들어진다")
def _entry_created(ctx):
    _created_data(ctx)


@then(parsers.parse('저장된 서버 주소는 "{ip}" 이다'))
def _stored_server_ip(ctx, ip):
    assert _created_data(ctx)[CONF_SERVER_IP] == ip


@then(parsers.parse('저장된 상위 DNS는 "{ip}" 이다'))
def _stored_upstream(ctx, ip):
    assert _created_data(ctx)[CONF_UPSTREAM_DNS] == ip


@then(parsers.parse('저장된 허용 출발지는 "{cidr}" 이다'))
def _stored_allowed(ctx, cidr):
    assert _created_data(ctx)[CONF_ALLOWED_SOURCES] == [cidr]


@then("저장된 공유기 주소는 입력한 것과 같다")
def _stored_url(ctx, router):
    assert _created_data(ctx)[CONF_URL] == router.base_url


@then(parsers.parse('설정이 "{reason}" 이유로 중단된다'))
def _aborted(ctx, reason):
    assert ctx.result["type"] is FlowResultType.ABORT, ctx.result
    assert ctx.result["reason"] == reason


@then(parsers.parse('재인증이 끝나고 항목의 비밀번호는 "{password}" 이다'))
def _reauth_done(ha, ctx, password):
    assert ctx.result["type"] is FlowResultType.ABORT, ctx.result
    assert ctx.result["reason"] == "reauth_successful"
    assert ha.entry.data[CONF_PASSWORD] == password
