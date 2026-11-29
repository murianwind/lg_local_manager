"""Helpers shared by the test modules."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run a coroutine to completion on a private loop.

    Unlike `asyncio.run`, this leaves the thread's current event loop alone. The Home Assistant
    test plugin asks for that loop before every test, and `asyncio.run` removes it.
    """
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()
