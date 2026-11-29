"""Fixtures and steps shared by every feature."""

from __future__ import annotations

import contextlib
import socket
from types import SimpleNamespace

import pytest
from pytest_bdd import given, parsers, then

from .iptime.fake_router import FakeRouter


@pytest.fixture(autouse=True)
def _real_localhost_sockets(socket_enabled):
    """The Home Assistant test plugin forbids sockets; these tests use real ones on 127.0.0.1.

    The plugin still limits connections to 127.0.0.1 once sockets are enabled.
    """


@pytest.fixture
def ctx():
    """What the last action produced: its result, or the error it raised."""
    return SimpleNamespace(result=None, error=None, before=None)


@pytest.fixture
def router():
    fake = FakeRouter()
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
def closed_url():
    """An address nothing listens on."""
    with contextlib.closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def listed_macs(router) -> list[str]:
    return [device["mac"] for device in router.config["devices"]]


# ---- steps about the fake router that several features use -----------------------------------


@given(parsers.parse('공유기 계정은 "{user}" / "{password}" 이다'))
def _account(router, user, password):
    router.user, router.password = user, password


@given(parsers.parse('공유기 DNS 리다이렉트가 켜져 있고 서버는 "{ip}" 이며 "{scope}" 모드이다'))
def _redirect_on(router, ip, scope):
    router.config.update(enable=True, ip=ip, scope=scope, devices=[])


@given("공유기가 상위 DNS 주소를 알려주지 않는다")
def _no_router_dns(router):
    router.omit_router_dns = True


@given(parsers.parse('대상 기기에 "{mac}" 가 이미 있다'))
def _already_listed(router, mac):
    router.config["devices"].append({"mac": mac, "desc": ""})


@given("공유기에 다음 기기들이 연결되어 있다")
def _stations(router, datatable):
    header, *rows = datatable
    router.set_stations([dict(zip(header, row, strict=True)) for row in rows])


@then(parsers.parse('대상 기기는 "{macs}" 만 있다'))
def _devices_are(router, macs):
    assert listed_macs(router) == macs.split(", ")


@then("대상 기기가 없다")
def _no_devices(router):
    assert listed_macs(router) == []


@then("공유기에 변경 요청을 보내지 않았다")
def _no_set(router):
    assert router.set_calls() == []


@then(parsers.parse('"{name}" 오류가 난다'))
def _error_raised(ctx, name):
    assert ctx.error is not None, "no error was raised"
    assert type(ctx.error).__name__ == name
