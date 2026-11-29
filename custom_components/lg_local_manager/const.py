"""Constants of the LG Local Manager integration."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta

DOMAIN = "lg_local_manager"

# Config entry data (set up once from the router address and credentials).
CONF_URL = "url"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_SERVER_IP = "server_ip"  # this host, what LG names resolve to
CONF_UPSTREAM_DNS = "upstream_dns"  # where every other name is forwarded
CONF_ALLOWED_SOURCES = "allowed_sources"  # networks the DNS responder answers

# Config entry options.
CONF_LINKS = "links"  # router MAC -> the rusthinq device id of the same appliance
CONF_DNS_PORT = "dns_port"
DEFAULT_DNS_PORT = 53
DNS_HOST = "0.0.0.0"

# The embedded rusthinq: the ports appliances connect to. They always open HTTPS on 443 and
# reach MQTT on 8883 (the daemon advertises that whatever port it listens on).
CONF_HTTPS_PORT = "https_port"
CONF_MQTT_PORT = "mqtt_port"
CONF_THINQ1_HTTPS_PORT = "thinq1_https_port"
CONF_THINQ1_PORT = "thinq1_port"
DEFAULT_PORTS = {
    CONF_HTTPS_PORT: 443,
    CONF_MQTT_PORT: 8883,
    CONF_THINQ1_HTTPS_PORT: 46030,
    CONF_THINQ1_PORT: 47878,
}


def daemon_ports(options: Mapping[str, int]) -> dict[str, int]:
    """The appliance-facing listeners by the names the daemon wrapper uses, defaults filled in."""
    ports = {**DEFAULT_PORTS, **{k: v for k, v in options.items() if k in DEFAULT_PORTS}}
    return {
        "https": ports[CONF_HTTPS_PORT],
        "mqtt": ports[CONF_MQTT_PORT],
        "thinq1_https": ports[CONF_THINQ1_HTTPS_PORT],
        "thinq1": ports[CONF_THINQ1_PORT],
    }


DEFAULT_PREFIX = "rusthinq"  # the IL prefix of the daemon's devices

UPDATE_INTERVAL = timedelta(seconds=30)
