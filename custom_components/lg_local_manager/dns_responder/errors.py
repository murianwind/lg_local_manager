"""Errors raised by the DNS responder."""

from __future__ import annotations


class ResponderError(Exception):
    """Base class of every error the responder raises on purpose."""


class ResponderStartError(ResponderError):
    """The responder could not start, usually because its port is taken or not allowed."""


class ResponderConfigError(ResponderError):
    """The responder was given settings it cannot work with."""
