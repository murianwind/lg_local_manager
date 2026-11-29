"""Shared fixtures and steps for the ipTIME scenarios."""

from __future__ import annotations

import asyncio
import contextlib
import socket
from types import SimpleNamespace

import aiohttp
import pytest
from pytest_bdd import given, parsers, then

from custom_components.lg_local_manager.iptime import DnsRedirectManager, RouterClient, RouterError

from .fake_router import FakeRouter


@pytest.fixture
def router():
    fake = FakeRouter()
    fake.start()
    yield fake
    fake.stop()


@pytest.fixture
def ctx():
    """What the last action produced: its result, or the error it raised."""
    return SimpleNamespace(result=None, error=None, before=None)


@pytest.fixture
def run(router, ctx):
    """Run `async def action(manager, client)` against the fake router with the right account."""

    def _run(action, *, expect_error=False, user=None, password=None, base_url=None):
        async def main():
            async with aiohttp.ClientSession() as session:
                client = RouterClient(
                    base_url or router.base_url,
                    user or router.user,
                    password or router.password,
                    session,
                )
                return await action(DnsRedirectManager(client), client)

        ctx.error = None
        try:
            ctx.result = asyncio.run(main())
        except RouterError as err:
            if not expect_error:
                raise
            ctx.error = err

    return _run


@pytest.fixture
def closed_url():
    """An address nothing listens on."""
    with contextlib.closing(socket.socket()) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


# ---- steps shared by both feature files ------------------------------------------------------


@given(parsers.parse('공유기 계정은 "{user}" / "{password}" 이다'))
def _account(router, user, password):
    router.user, router.password = user, password


@then(parsers.parse('"{name}" 오류가 난다'))
def _error_raised(ctx, name):
    assert ctx.error is not None, "no error was raised"
    assert type(ctx.error).__name__ == name
