"""Step definitions for features/daemon.feature."""

from __future__ import annotations

import asyncio
import json
import os
import socket
from pathlib import Path
from unittest.mock import patch

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.const import DOMAIN

scenarios("ha/features/daemon.feature")

FIXTURES = Path(__file__).parent / "fixtures"


async def _eventually(hass, check, timeout: float = 5) -> None:
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)
            await hass.async_block_till_done()


def _climate_entity(hass) -> str | None:
    registry = er.async_get(hass)
    return next(
        (
            e.entity_id
            for e in registry.entities.values()
            if e.platform == DOMAIN and e.domain == "climate"
        ),
        None,
    )


def _process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ---- Given -----------------------------------------------------------------------------------


@given("실제 rusthinq 데몬을 쓴다")
def _real_daemon(ha):
    ha.real_daemon = True


@given("데몬이 쓸 포트를 다른 프로그램이 이미 쓰고 있다")
def _daemon_port_taken(ha):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("0.0.0.0", 0))
    sock.listen()
    ha.busy_socket = sock
    ha.busy_daemon_port = sock.getsockname()[1]


@given(parsers.parse('가짜 rusthinq 가 에어컨 "{device}" 을 알린다'))
def _announce_air_conditioner(fake_daemon, device):
    fixture = json.loads((FIXTURES / "air_conditioner.json").read_text())
    fake_daemon.add_device(device, fixture["publications"])


# ---- When ------------------------------------------------------------------------------------


@when("통합을 내린다")
def _unload(hass, run, ha):
    run(hass.config_entries.async_unload(ha.entry.entry_id))
    run(hass.async_block_till_done())


@when("다른 프로그램이 포트를 놓고 통합을 다시 불러온다")
def _release_port_and_reload(hass, run, ha):
    ha.busy_socket.close()
    ha.busy_socket = None
    run(hass.config_entries.async_reload(ha.entry.entry_id))
    run(hass.async_block_till_done())


@when("플랫폼을 내리지 못하는 상태에서 통합을 내린다")
def _unload_with_platforms_failing(hass, run, ha):
    with patch.object(hass.config_entries, "async_unload_platforms", return_value=False):
        run(hass.config_entries.async_unload(ha.entry.entry_id))
    run(hass.async_block_till_done())


@when("가짜 rusthinq 가 멈춘다")
def _stop_fake(run, hass, fake_daemon):
    run(fake_daemon.stop())


# ---- Then ------------------------------------------------------------------------------------


@then("데몬의 관리 API가 응답한다")
def _management_answers(run, ha):
    daemon = ha.daemon

    async def health() -> int:
        async with (
            aiohttp.ClientSession() as http,
            http.get(f"{daemon.url}/api/health", headers=daemon.headers) as response,
        ):
            return response.status

    assert run(health()) == 200


@then("데몬 프로세스는 끝나 있다")
def _process_ended(ha):
    assert ha.daemon_pid is not None, "the daemon never started"
    assert not _process_alive(ha.daemon_pid)


@then("데몬 클라이언트는 계속 연결되어 있다")
def _client_still_connected(ha):
    assert ha.entry.runtime_data.client.running


@then("보관된 가전 상태 저장소는 없다")
def _retained_store_gone(ha, hass_storage):
    assert f"{DOMAIN}.{ha.entry.entry_id}.retained" not in hass_storage


@then("포트 사용 불가 문제가 알려져 있다")
def _ports_issue(hass):
    assert ir.async_get(hass).async_get_issue(DOMAIN, "ports_unavailable") is not None


@then("포트 사용 불가 문제는 없다")
def _no_ports_issue(hass):
    assert ir.async_get(hass).async_get_issue(DOMAIN, "ports_unavailable") is None


@then("응답기는 시작되지 않았다")
def _responder_not_started(ha):
    assert ha.responder_starts == 0


@then("데몬은 시작되지 않았다")
def _daemon_not_started(ha):
    assert ha.entry.state is not ConfigEntryState.LOADED
    assert ha.daemon_builds == 0


@given("에어컨 엔티티가 나타나 있다")
def _air_conditioner_present(hass, run):
    run(_eventually(hass, lambda: _climate_entity(hass) is not None))
    run(_eventually(hass, lambda: hass.states.get(_climate_entity(hass)) is not None))


@then("이 통합의 에어컨 엔티티가 있고 가전 장치는 1개이다")
def _air_conditioner_appears(hass, run, ha):
    _air_conditioner_present(hass, run)
    devices = [
        d
        for d in dr.async_entries_for_config_entry(dr.async_get(hass), ha.entry.entry_id)
        if d.entry_type is not dr.DeviceEntryType.SERVICE
    ]
    assert [d.identifiers for d in devices] == [{(DOMAIN, "00000000-0000-0000-0000-0000000000ac")}]


@then("에어컨 엔티티는 사용할 수 없다")
def _air_conditioner_unavailable(hass, run):
    run(_eventually(hass, lambda: hass.states.get(_climate_entity(hass)).state == STATE_UNAVAILABLE))
