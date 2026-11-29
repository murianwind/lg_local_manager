"""Which names get a local answer, and who may ask."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable


def normalize_domains(domains: Iterable[str]) -> tuple[str, ...]:
    return tuple(domain.strip().strip(".").lower() for domain in domains)


def is_local_name(name: str, domains: Iterable[str]) -> bool:
    """True for a domain itself or anything below it; `notlgthinq.com` is not below `lgthinq.com`."""
    return any(name == domain or name.endswith("." + domain) for domain in domains)


def source_allowed(
    address: str, networks: Iterable[ipaddress.IPv4Network | ipaddress.IPv6Network]
) -> bool:
    """True when the sender is inside one of the allowed networks. No networks means nobody."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in networks if ip.version == network.version)
