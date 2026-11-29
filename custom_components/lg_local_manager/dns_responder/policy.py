"""Which names get a local answer, and who may ask."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable

Labels = tuple[str, ...]


def normalize_domains(domains: Iterable[str]) -> tuple[Labels, ...]:
    """Domains as label tuples, lower case: "LGThinQ.com." -> ("lgthinq", "com")."""
    return tuple(
        tuple(domain.strip().strip(".").lower().split("."))
        for domain in domains
        if domain.strip(".")
    )


def is_local_name(labels: Labels, domains: Iterable[Labels]) -> bool:
    """True for a domain itself or anything below it.

    Matching is by whole labels, so `notlgthinq.com` is not below `lgthinq.com`, and a single
    label that happens to contain a dot (`foo.lgthinq` + `com`) is not read as two.
    """
    return any(
        len(labels) >= len(domain) and labels[-len(domain) :] == domain for domain in domains
    )


def source_allowed(
    address: str, networks: Iterable[ipaddress.IPv4Network | ipaddress.IPv6Network]
) -> bool:
    """True when the sender is inside one of the allowed networks. No networks means nobody."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # a dual-stack socket reports IPv4 senders in this form
    return any(ip in network for network in networks if ip.version == network.version)
