"""Talk to an ipTIME router: sessions and the DNS redirect device list."""

from .client import RouterClient
from .dns_redirect import DnsRedirectManager, Station
from .errors import (
    InvalidMacError,
    RouterApiError,
    RouterAuthError,
    RouterConnectionError,
    RouterError,
    UnsafeScopeError,
    VerificationError,
)

__all__ = [
    "DnsRedirectManager",
    "InvalidMacError",
    "RouterApiError",
    "RouterAuthError",
    "RouterClient",
    "RouterConnectionError",
    "RouterError",
    "Station",
    "UnsafeScopeError",
    "VerificationError",
]
