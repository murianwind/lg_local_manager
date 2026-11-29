"""Fixtures and steps shared by every feature."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from pytest_bdd import parsers, then


@pytest.fixture
def ctx():
    """What the last action produced: its result, or the error it raised."""
    return SimpleNamespace(result=None, error=None, before=None)


@then(parsers.parse('"{name}" 오류가 난다'))
def _error_raised(ctx, name):
    assert ctx.error is not None, "no error was raised"
    assert type(ctx.error).__name__ == name
