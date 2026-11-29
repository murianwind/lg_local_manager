"""Step definitions for features/integration.feature."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.const import DOMAIN
from tests.dns_responder import dnswire
from tests.ha.helpers import entity_id

scenarios("ha/features/integration.feature")

# ---- helpers ---------------------------------------------------------------------------------


def _switch_macs(hass, ha) -> list[str]:
    registry = er.async_get(hass)
    prefix = f"{ha.entry.entry_id}_"
    return sorted(
        entry.unique_id.removeprefix(prefix)
        for entry in er.async_entries_for_config_entry(registry, ha.entry.entry_id)
        if entry.domain == "switch"
    )


# ---- Given -----------------------------------------------------------------------------------


@given("공유기 DNS 리다이렉트가 꺼져 있다")
def _redirect_off(router):
    router.config["enable"] = False


# ---- When ------------------------------------------------------------------------------------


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


@when("가전이 LG 이름을 물어본다")
def _appliance_asks(run, ha):
    port = ha.entry.runtime_data.responder.port
    run(dnswire.exchange(port, dnswire.build_query("common.lgthinq.com", "A")))


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('로컬 제어 스위치는 "{macs}" 에만 있다'))
def _switches_exist_for(hass, ha, macs):
    assert _switch_macs(hass, ha) == sorted(macs.split(", "))


@then("항목은 설정 오류 상태다")
def _setup_error(ha):
    assert ha.entry.state is ConfigEntryState.SETUP_ERROR


@then("재인증 흐름이 시작되어 있다")
def _reauth_started(hass, run, ha):
    run(hass.async_block_till_done())
    sources = [
        flow["context"]["source"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ]
    assert "reauth" in sources


@then(parsers.parse('질의 출발지 센서는 {count:d}개를 보이고 "{ip}" 이 포함된다'))
def _seen_sources_sensor(hass, ha, count, ip):
    state = hass.states.get(entity_id(hass, ha, "sensor", "seen_sources"))
    assert state.state == str(count)
    assert ip in state.attributes["sources"]


@then(parsers.parse('질의 출발지 센서의 최근 이름에 "{name}" 이 있다'))
def _recent_names_sensor(hass, ha, name):
    state = hass.states.get(entity_id(hass, ha, "sensor", "seen_sources"))
    assert name in state.attributes["recent_names"]
