"""A small UDP DNS server for LG appliances.

LG names get the address of this host; everything else is forwarded to an upstream resolver and the
reply is passed back unchanged. Only senders inside the allowed networks are served, so the server
cannot become an open resolver; with no allowed network it refuses everyone.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
from dataclasses import dataclass

from . import codec
from .errors import ResponderConfigError, ResponderStartError
from .policy import is_local_name, normalize_domains, source_allowed

_LOGGER = logging.getLogger(__name__)
_MAX_SEEN_SOURCES = 32
_MAX_RECENT_NAMES = 50
_MAX_DATAGRAM = 65535  # the largest UDP payload; a smaller buffer would cut a reply short


@dataclass(frozen=True)
class ResponderConfig:
    answer_ip: str  # what LG names resolve to (this host)
    upstream: str  # the resolver everything else is forwarded to
    allowed_sources: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]
    upstream_port: int = 53
    domains: tuple[str, ...] = ("lgthinq.com",)
    ttl: int = 30
    upstream_timeout: float = 3.0
    max_pending: int = 64  # forwards in flight; more are dropped


class DnsResponder:
    def __init__(self, config: ResponderConfig, *, host: str = "0.0.0.0", port: int = 53) -> None:
        _check_answer_ip(config.answer_ip)  # fail now, not on the first query
        self._config = config
        self._domains = normalize_domains(config.domains)
        self._upstream = _parse_upstream(config.upstream)
        self._host = host
        self._requested_port = port
        self._transport: asyncio.DatagramTransport | None = None
        self._tasks: set[asyncio.Task] = set()
        self._seen: dict[str, None] = {}
        self._names: dict[str, None] = {}

    @property
    def running(self) -> bool:
        return self._transport is not None

    @property
    def port(self) -> int:
        """The port actually bound (useful when 0 was requested)."""
        assert self._transport is not None, "the responder is not running"
        return self._transport.get_extra_info("sockname")[1]

    @property
    def seen_sources(self) -> tuple[str, ...]:
        """Recent distinct sender addresses, to see whether the router keeps the appliance's address."""
        return tuple(self._seen)

    @property
    def recent_names(self) -> tuple[str, ...]:
        """Names served queries asked for, the latest first: what an appliance talks to."""
        return tuple(reversed(self._names))

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        try:
            self._transport, _ = await loop.create_datagram_endpoint(
                lambda: _Protocol(self), local_addr=(self._host, self._requested_port)
            )
        except OSError as err:
            raise ResponderStartError(
                f"Cannot listen on {self._host}:{self._requested_port}: {err}"
            ) from err

    async def stop(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    # ---- handling one datagram --------------------------------------------------------------

    def handle(self, data: bytes, addr: tuple, transport: asyncio.DatagramTransport) -> None:
        query = codec.parse_query(data)
        if query is None:
            return  # malformed: ignore
        self._remember(addr[0])
        if not source_allowed(addr[0], self._config.allowed_sources):
            transport.sendto(codec.build_empty(query, codec.RCODE_REFUSED), addr)
            return
        self._remember_name(query.name)
        if is_local_name(query.labels, self._domains):
            transport.sendto(self._local_reply(query), addr)
        elif len(self._tasks) < self._config.max_pending:
            task = asyncio.create_task(self._forward(data, query, addr, transport))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    def _local_reply(self, query: codec.Query) -> bytes:
        if query.qtype == codec.TYPE_A and query.qclass == codec.CLASS_IN:
            return codec.build_answer(query, self._config.answer_ip, self._config.ttl)
        # No IPv6 or other records for these names, so clients fall back to the A answer.
        return codec.build_empty(query, codec.RCODE_NOERROR)

    async def _forward(
        self, data: bytes, query: codec.Query, addr: tuple, transport: asyncio.DatagramTransport
    ) -> None:
        reply = await self._ask_upstream(data)
        if reply is None:
            reply = codec.build_empty(query, codec.RCODE_SERVFAIL)
        transport.sendto(reply, addr)

    async def _ask_upstream(self, data: bytes) -> bytes | None:
        """Send the query on a fresh socket (so the source port varies) and wait for the match."""
        loop = asyncio.get_running_loop()
        family = socket.AF_INET6 if self._upstream.version == 6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        sock.setblocking(False)
        try:
            async with asyncio.timeout(self._config.upstream_timeout):
                await loop.sock_sendto(
                    sock, data, (str(self._upstream), self._config.upstream_port)
                )
                while True:
                    reply, source = await loop.sock_recvfrom(sock, _MAX_DATAGRAM)
                    if self._is_expected_reply(reply, source, data):
                        return reply
        except (TimeoutError, OSError):
            return None
        finally:
            sock.close()

    def _is_expected_reply(self, reply: bytes, source: tuple, query: bytes) -> bool:
        """Accept only a reply from the upstream's own address and port that echoes the query ID."""
        return (
            ipaddress.ip_address(source[0]) == self._upstream
            and source[1] == self._config.upstream_port
            and reply[:2] == query[:2]
        )

    def _remember_name(self, name: str) -> None:
        self._names.pop(name, None)  # asked again: it moves to the latest place
        self._names[name] = None
        if len(self._names) > _MAX_RECENT_NAMES:
            del self._names[next(iter(self._names))]

    def _remember(self, host: str) -> None:
        if host in self._seen:
            return
        if len(self._seen) >= _MAX_SEEN_SOURCES:
            del self._seen[next(iter(self._seen))]
        self._seen[host] = None
        _LOGGER.info("DNS query from a new source: %s", host)


def _check_answer_ip(value: str) -> None:
    try:
        ipaddress.IPv4Address(value)
    except ValueError as err:
        raise ResponderConfigError(f"answer_ip must be an IPv4 address, got {value!r}") from err


def _parse_upstream(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    try:
        address = ipaddress.ip_address(value)
    except ValueError as err:
        raise ResponderConfigError(f"upstream must be an IP address, got {value!r}") from err
    if getattr(address, "scope_id", None):
        # A reply would have to be matched on its scope ID too; not supported, so say so.
        raise ResponderConfigError(f"a scoped IPv6 upstream is not supported: {value!r}")
    return address


class _Protocol(asyncio.DatagramProtocol):
    def __init__(self, owner: DnsResponder) -> None:
        self._owner = owner
        self._transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self._transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        self._owner.handle(data, addr, self._transport)
