"""A DNS server that sends LG appliances to Home Assistant and forwards everything else."""

from .errors import ResponderConfigError, ResponderError, ResponderStartError
from .responder import DnsResponder, ResponderConfig

__all__ = [
    "DnsResponder",
    "ResponderConfig",
    "ResponderConfigError",
    "ResponderError",
    "ResponderStartError",
]
