"""What the registrar needs from its collaborators, as interfaces.

The router module and the DNS responder already fit these; the LG bridge does not exist yet, so
tests use a stand-in and the registrar treats it as optional.
"""

from __future__ import annotations

from typing import Protocol

from ..iptime import RedirectStatus, Station


class RedirectPort(Protocol):
    async def status(self) -> RedirectStatus: ...
    async def register(self, mac: str) -> bool: ...
    async def unregister(self, mac: str) -> bool: ...
    async def list_candidates(self) -> list[Station]: ...


class ResponderPort(Protocol):
    @property
    def running(self) -> bool: ...


class BridgePort(Protocol):
    async def pause(self, mac: str) -> bool:
        """Stop relaying this appliance to the LG cloud.

        Returns True if it was running before, False if it was already paused. Raises
        `BridgeError` if it cannot be paused.
        """

    async def resume(self, mac: str) -> None:
        """Start relaying it again. Raises `BridgeError` if it cannot."""
