"""Step definitions for features/dns_redirect.feature."""

from __future__ import annotations

import copy

from pytest_bdd import given, parsers, scenarios, then, when

scenarios("iptime/features/dns_redirect.feature")


def _macs(router) -> list[str]:
    return [device["mac"] for device in router.config["devices"]]


# ---- Given -----------------------------------------------------------------------------------


@given(parsers.parse('공유기가 "{scope}" 모드이고 대상 기기가 없다'))
def _scope(router, scope):
    router.config["scope"] = scope
    router.config["devices"] = []


@given(parsers.parse('대상 기기에 "{mac}" 가 이미 있다'))
def _already_listed(router, mac):
    router.config["devices"].append({"mac": mac, "desc": ""})


@given("공유기의 대상 기기 목록에 MAC이 없는 항목이 있다")
def _malformed_device(router):
    router.config["devices"] = [{"desc": "no mac here"}]


@given("공유기가 설정 조회에 실패한다")
def _fail_get(router):
    router.fail_get = True


@given("공유기가 변경 직후의 확인 조회에 한 번 실패한다")
def _fail_get_after_set(router):
    router.fail_get_after_set = True


@given("공유기가 기기 목록 대신 이상한 응답을 준다")
def _weird_stations(router):
    router.raw_stations = {"not": "a list"}


@given("공유기 기기 목록에 정보가 없는 항목이 섞여 있다")
def _stations_with_junk(router):
    router.stations.append({"mac": "AA:BB:CC:00:00:01"})
    router.stations.append("junk")


@given("공유기가 변경 요청을 무시한다")
def _ignore_set(router):
    router.ignore_set = True


@given("공유기에 다음 기기들이 연결되어 있다")
def _stations(router, datatable):
    header, *rows = datatable
    router.set_stations([dict(zip(header, row, strict=True)) for row in rows])


# ---- When ------------------------------------------------------------------------------------


@when(parsers.parse('"{mac}" 기기를 등록한다'))
def _register(router, ctx, run, mac):
    ctx.before = copy.deepcopy(router.config)
    run(lambda manager, _client: manager.register(mac))


@when(parsers.parse('"{mac}" 기기를 등록하려 하면'))
def _try_register(router, ctx, run, mac):
    ctx.before = copy.deepcopy(router.config)
    run(lambda manager, _client: manager.register(mac), expect_error=True)


@when(parsers.parse('"{mac}" 기기를 해제한다'))
def _unregister(router, ctx, run, mac):
    ctx.before = copy.deepcopy(router.config)
    run(lambda manager, _client: manager.unregister(mac))


@when(parsers.parse('"{mac}" 기기를 해제하려 하면'))
def _try_unregister(router, ctx, run, mac):
    ctx.before = copy.deepcopy(router.config)
    run(lambda manager, _client: manager.unregister(mac), expect_error=True)


@when("LG 기기 후보를 조회한다")
def _candidates(run):
    run(lambda manager, _client: manager.list_candidates())


@when("LG 기기 후보 조회를 시도하면")
def _try_candidates(run):
    run(lambda manager, _client: manager.list_candidates(), expect_error=True)


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('대상 기기는 "{macs}" 만 있다'))
def _devices_are(router, macs):
    assert _macs(router) == macs.split(", ")


@then("대상 기기가 없다")
def _no_devices(router):
    assert _macs(router) == []


@then("DNS 리다이렉트는 꺼져 있다")
def _disabled(router):
    assert router.config["enable"] is False


@then(parsers.parse('서버 주소는 "{ip}" 이다'))
def _server_ip(router, ip):
    assert router.config["ip"] == ip


@then("알 수 없는 추가 설정 필드가 그대로 남아 있다")
def _unknown_field_kept(router):
    assert router.config["future_field"] == 7


@then("공유기에 변경 요청을 보내지 않았다")
def _no_set(router):
    assert router.set_calls() == []


@then("마지막 변경 요청은 원래 설정(대상 기기 없음)을 되돌리는 것이다")
def _restore_sent(router, ctx):
    assert router.set_calls()[-1] == ctx.before


@then(parsers.parse('후보는 "{names}" 이다'))
def _candidate_names(ctx, names):
    assert [station.name for station in ctx.result] == names.split(", ")
