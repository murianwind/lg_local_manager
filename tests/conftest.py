"""Fixtures and steps shared by every feature."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_bdd import given, parsers, then

from .iptime.fake_router import FakeRouter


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


def listed_macs(router) -> list[str]:
    return [device["mac"] for device in router.config["devices"]]


# ---- steps about the fake router that several features use -----------------------------------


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


@then("공유기에 변경 요청을 보내지 않았다")
def _no_set(router):
    assert router.set_calls() == []


@then(parsers.parse('"{name}" 오류가 난다'))
def _error_raised(ctx, name):
    assert ctx.error is not None, "no error was raised"
    assert type(ctx.error).__name__ == name
