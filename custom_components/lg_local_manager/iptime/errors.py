"""Errors raised by the ipTIME package. Callers can catch `RouterError` for all of them."""

from __future__ import annotations


class RouterError(Exception):
    """Base class of every error this package raises on purpose."""


class RouterConnectionError(RouterError):
    """The router could not be reached or did not return a usable reply."""


class RouterAuthError(RouterError):
    """The router rejected the administrator credentials."""


class RouterApiError(RouterError):
    """The router answered with an error, or with a reply of an unexpected shape."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class InvalidMacError(RouterError):
    """A MAC address was not in a recognizable form."""


class UnsafeScopeError(RouterError):
    """The router applies DNS redirect to every device, so editing the list would be misleading."""


class VerificationError(RouterError):
    """The router did not end up with the setting that was just written."""
