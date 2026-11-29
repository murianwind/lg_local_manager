"""Step definitions for features/registration.feature."""

from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace

import aiohttp
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.iptime import (
    DnsRedirectManager,
    RouterClient,
    RouterError,
)
from custom_components.lg_local_manager.registration import (
    BridgeError,
    Registrar,
    RegistrationError,
)

scenarios("registration/features/registration.feature")

SERVER_IP = "192.168.0.51"


class FakeResponder:
    def __init__(self) -> None:
        self.running = True


class FakeBridge:
    """Stands in for the LG bridge; notes whether the device was still listed when it paused."""

    def __init__(self, router) -> None:
        self._router = router
        self.fail = False
        self.fail_resume = False
        self.already_paused = False
        self.paused: list[str] = []
        self.resumed: list[str] = []
        self.still_listed_at_pause: list[bool] = []

    async def pause(self, mac: str) -> bool:
        if self.fail:
            raise BridgeError("the bridge would not pause")
        self.still_listed_at_pause.append(
            mac in [device["mac"] for device in self._router.config["devices"]]
        )
        self.paused.append(mac)
        return not self.already_paused  # was it running before

    async def resume(self, mac: str) -> None:
        if self.fail_resume:
            raise BridgeError("the bridge would not resume")
        self.resumed.append(mac)


@pytest.fixture
def setup(router):
    return SimpleNamespace(responder=FakeResponder(), bridge=FakeBridge(router))


def _registrar(router, setup, session) -> Registrar:
    client = RouterClient(router.base_url, router.user, router.password, session)
    return Registrar(
        redirect=DnsRedirectManager(client),
        responder=setup.responder,
        bridge=setup.bridge,
        server_ip=SERVER_IP,
    )


@pytest.fixture
def run(router, ctx, setup):
    """Run `async def action(registrar)` against the fake router with the current setup."""

    def _run(action, *, expect_error=False):
        async def main():
            async with aiohttp.ClientSession() as session:
                return await action(_registrar(router, setup, session))

        ctx.error = None
        try:
            ctx.result = asyncio.run(main())
        except (RouterError, RegistrationError) as err:
            if not expect_error:
                raise
            ctx.error = err

    return _run


# ---- Given -----------------------------------------------------------------------------------


@given(parsers.parse('공유기 DNS 리다이렉트가 켜져 있고 서버는 "{ip}" 이며 "{scope}" 모드이다'))
def _redirect_on(router, ip, scope):
    router.config.update(enable=True, ip=ip, scope=scope, devices=[])


@given("응답기가 실행 중이다")
def _responder_running(setup):
    setup.responder.running = True


@given("응답기가 꺼져 있다")
def _responder_off(setup):
    setup.responder.running = False


@given("브릿지 연동이 있다")
def _bridge_present(setup, router):
    setup.bridge = FakeBridge(router)


@given("브릿지 연동이 없다")
def _bridge_absent(setup):
    setup.bridge = None


@given("브릿지가 멈추지 못한다")
def _bridge_fails(setup):
    setup.bridge.fail = True


@given("공유기가 변경 요청을 거부한다")
def _router_refuses_writes(router):
    router.fail_set = True


@given("공유기가 변경 요청에 한참 걸린다")
def _router_is_slow(router):
    router.delay_set = 2.0


@given("공유기가 변경은 적용하지만 응답이 늦는다")
def _router_loses_response(router):
    router.lose_set_response = True


@given("변경 직후의 확인 조회가 한 번 실패한다")
def _read_after_write_fails(router):
    router.fail_get_after_set = True


@given("브릿지는 이미 멈춰 있었다")
def _bridge_was_paused(setup):
    setup.bridge.already_paused = True


@given("브릿지를 다시 켜지 못한다")
def _bridge_cannot_resume(setup):
    setup.bridge.fail_resume = True


@given("공유기 DNS 리다이렉트가 꺼져 있다")
def _redirect_off(router):
    router.config["enable"] = False


@given(parsers.parse('공유기 리다이렉트 서버는 "{ip}" 이다'))
def _redirect_server(router, ip):
    router.config["ip"] = ip


# ---- When ------------------------------------------------------------------------------------


@when(parsers.parse('"{mac}" 가전을 등록한다'))
def _register(run, mac):
    run(lambda registrar: registrar.register(mac))


@when(parsers.parse('"{mac}" 가전을 등록하려 하면'))
def _try_register(run, mac):
    run(lambda registrar: registrar.register(mac), expect_error=True)


@when(parsers.parse('"{mac}" 가전을 해제한다'))
def _unregister(run, mac):
    run(lambda registrar: registrar.unregister(mac))


@when(parsers.parse('"{mac}" 가전을 해제하려 하면'))
def _try_unregister(run, mac):
    run(lambda registrar: registrar.unregister(mac), expect_error=True)


@when(parsers.parse('두 가전 "{first}" 와 "{second}" 를 동시에 등록한다'))
def _register_both(run, first, second):
    async def both(registrar):
        await asyncio.gather(registrar.register(first), registrar.register(second))

    run(both)


@when(parsers.parse('같은 가전 "{mac}" 의 등록과 해제를 동시에 요청한다'))
def _register_and_unregister(run, mac):
    async def both(registrar):
        await asyncio.gather(registrar.register(mac), registrar.unregister(mac))

    run(both)


@when(parsers.parse('"{mac}" 가전 해제 도중에 요청을 취소한다'))
def _cancel_midway(router, ctx, setup, mac):
    async def main():
        async with aiohttp.ClientSession() as session:
            task = asyncio.create_task(_registrar(router, setup, session).unregister(mac))
            await asyncio.sleep(0.4)  # the bridge is paused and the router write is pending
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            return task.cancelled()

    ctx.result = asyncio.run(main())


@when("가전 목록을 조회한다")
def _appliances(run):
    run(lambda registrar: registrar.appliances())


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('결과는 "{outcome}" 이다'))
def _outcome(ctx, outcome):
    assert ctx.result.changed is (outcome == "변경됨")


@then("Wi-Fi 재연결 안내가 있다")
def _reconnect_advised(ctx):
    assert ctx.result.reconnect_needed is True


@then("Wi-Fi 재연결 안내가 없다")
def _no_reconnect_advice(ctx):
    assert ctx.result.reconnect_needed is False


@then(parsers.parse('브릿지는 "{mac}" 를 멈췄다'))
def _bridge_paused(setup, mac):
    assert setup.bridge.paused == [mac]


@then(parsers.parse('브릿지는 "{mac}" 를 다시 켰다'))
def _bridge_resumed(setup, mac):
    assert setup.bridge.resumed == [mac]


@then("해제 요청은 취소된 상태로 끝났다")
def _ended_cancelled(ctx):
    assert ctx.result is True


@then("브릿지는 아무것도 다시 켜지 않았다")
def _bridge_not_resumed(setup):
    assert setup.bridge.resumed == []


@then("브릿지는 아무것도 멈추지 않았다")
def _bridge_untouched(setup):
    assert setup.bridge.paused == []


@then(parsers.parse('브릿지가 멈출 때 "{mac}" 는 아직 목록에 있었다'))
def _bridge_paused_before_removal(setup, mac):
    assert setup.bridge.still_listed_at_pause == [True]


@then("대상 기기가 없다")
def _no_devices(router):
    assert router.config["devices"] == []


@then("가전 목록은 다음과 같다")
def _appliance_table(ctx, datatable):
    header, *rows = datatable
    expected = [dict(zip(header, row, strict=True)) for row in rows]
    actual = [
        {
            "mac": a.mac,
            "name": a.name,
            "registered": "예" if a.registered else "아니오",
        }
        for a in ctx.result
    ]
    assert actual == expected
