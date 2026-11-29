"""Shared fixtures and steps for the ipTIME scenarios."""

from __future__ import annotations

import aiohttp
import pytest

from custom_components.lg_local_manager.iptime import DnsRedirectManager, RouterClient, RouterError
from tests.support import run_async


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
            ctx.result = run_async(main())
        except RouterError as err:
            if not expect_error:
                raise
            ctx.error = err

    return _run
