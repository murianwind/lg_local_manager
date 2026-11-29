"""Constants of the LG Local Manager integration."""

from __future__ import annotations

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
CONF_DNS_PORT = "dns_port"
DEFAULT_DNS_PORT = 53
DNS_HOST = "0.0.0.0"

UPDATE_INTERVAL = timedelta(seconds=30)
