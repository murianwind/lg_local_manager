"""Errors raised when registering or unregistering an appliance."""

from __future__ import annotations


class RegistrationError(Exception):
    """Base class of every error this package raises on purpose."""


class NotReadyError(RegistrationError):
    """Something an appliance needs is not in place yet (the responder, the router's redirect)."""


class BridgeError(RegistrationError):
    """The LG bridge could not be paused, so the appliance was left as it was."""
