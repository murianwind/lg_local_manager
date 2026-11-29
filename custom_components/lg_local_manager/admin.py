"""Only Home Assistant administrators may change the router through this integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from homeassistant.exceptions import Unauthorized, UnknownUser


def require_admin[E, **P, R](
    method: Callable[..., Awaitable[R]],
) -> Callable[..., Awaitable[R]]:
    """Allow administrators and internal calls that carry no user (automations, scripts).

    The approach follows ipTIME Manager (MIT), see NOTICE.md.
    """

    @wraps(method)
    async def authorized(self: Any, *args: Any, **kwargs: Any) -> R:
        context = self._context
        if context is not None and context.user_id:
            user = await self.hass.auth.async_get_user(context.user_id)
            if user is None:
                raise UnknownUser(context=context)
            if not user.is_admin:
                raise Unauthorized(context=context)
        return await method(self, *args, **kwargs)

    return authorized
