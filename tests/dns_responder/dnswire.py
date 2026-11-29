"""A tiny DNS codec for the tests, written independently of the code under test."""

from __future__ import annotations

import asyncio
import socket
import struct
from dataclasses import dataclass

TYPES = {"A": 1, "AAAA": 28, "TXT": 16}
RCODES = {"NOERROR": 0, "FORMERR": 1, "SERVFAIL": 2, "NXDOMAIN": 3, "REFUSED": 5}


def build_query_from_labels(labels: list[str], qtype: str, qid: int = 0x1A2B) -> bytes:
    """A query whose labels are given exactly (a label may itself contain a dot)."""
    wire = b"".join(bytes([len(p)]) + p.encode() for p in labels)
    question = wire + b"\x00" + struct.pack("!HH", TYPES[qtype], 1)
    return struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0) + question


def build_query(name: str, qtype: str, qid: int = 0x1A2B) -> bytes:
    return build_query_from_labels(name.split("."), qtype, qid)


def malformed(kind: str) -> bytes:
    """Packets a well-behaved server must ignore."""
    valid_tail = b"\x03abc\x00" + struct.pack("!HH", 1, 1)

    def header(flags: int = 0x0100, qd: int = 1) -> bytes:
        return struct.pack("!HHHHHH", 0x1A2B, flags, qd, 0, 0, 0)

    packets = {
        "너무 짧은": b"\x00\x01garbage",
        "압축 포인터": header() + b"\xc0\x0c" + struct.pack("!HH", 1, 1),
        "너무 긴 레이블": header() + b"\x40" + b"a" * 64 + b"\x00" + struct.pack("!HH", 1, 1),
        "너무 긴 이름": header() + (b"\x3f" + b"a" * 63) * 5 + b"\x00" + struct.pack("!HH", 1, 1),
        "잘린 이름": header() + b"\x05ab",
        "질문이 두 개": header(qd=2) + valid_tail,
        "응답 패킷": header(flags=0x8100) + valid_tail,
        "표준 질의 아님": header(flags=0x2100) + valid_tail,
        "ASCII가 아닌 이름": header() + b"\x02\xc3\xa9\x00" + struct.pack("!HH", 1, 1),
    }
    return packets[kind]


def read_name(data: bytes, offset: int) -> tuple[str, int]:
    """Return (name, offset after it), following compression pointers."""
    labels: list[str] = []
    end: int | None = None
    while True:
        length = data[offset]
        if length & 0xC0 == 0xC0:
            if end is None:
                end = offset + 2
            offset = ((length & 0x3F) << 8) | data[offset + 1]
            continue
        offset += 1
        if length == 0:
            break
        labels.append(data[offset : offset + length].decode())
        offset += length
    return ".".join(labels), end if end is not None else offset


def question_of(query: bytes) -> tuple[str, int]:
    name, offset = read_name(query, 12)
    qtype = struct.unpack("!H", query[offset : offset + 2])[0]
    return name, qtype


def build_a_reply(query: bytes, ip: str) -> bytes:
    """Answer any query with one A record, as an upstream resolver would."""
    qid = query[:2]
    _, offset = read_name(query, 12)
    question = query[12 : offset + 4]
    answer = (
        b"\xc0\x0c"
        + struct.pack("!HHIH", 1, 1, 300, 4)
        + bytes(int(part) for part in ip.split("."))
    )
    return qid + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0) + question + answer


@dataclass
class Reply:
    id: int
    rcode: int
    answers: list[tuple[int, int, bytes]]  # (type, ttl, rdata)


def parse_reply(data: bytes) -> Reply:
    qid, flags, qdcount, ancount, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
    offset = 12
    for _ in range(qdcount):
        _, offset = read_name(data, offset)
        offset += 4
    answers = []
    for _ in range(ancount):
        _, offset = read_name(data, offset)
        rtype, _cls, ttl, rdlength = struct.unpack("!HHIH", data[offset : offset + 10])
        offset += 10
        answers.append((rtype, ttl, data[offset : offset + rdlength]))
        offset += rdlength
    return Reply(qid, flags & 0x000F, answers)


def ipv4_of(rdata: bytes) -> str:
    return ".".join(str(b) for b in rdata)


class _Capture(asyncio.DatagramProtocol):
    def __init__(self, on_data) -> None:
        self._on_data = on_data
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        self._on_data(data, addr, self.transport)


class FakeUpstream:
    """An upstream DNS server that answers every A query with a fixed address."""

    def __init__(self, ip: str, *, silent: bool = False, mode: str = "normal") -> None:
        self.ip = ip
        self.silent = silent
        self.mode = mode  # "normal", "wrong_id", "stranger" (another port answers) or "large"
        self.queried: list[str] = []
        self.sent_sizes: list[int] = []
        self.port = 0
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _Capture(self._on_query), local_addr=("127.0.0.1", 0)
        )
        self.port = self._transport.get_extra_info("sockname")[1]

    def close(self) -> None:
        if self._transport:
            self._transport.close()

    def _on_query(self, data: bytes, addr, transport) -> None:
        try:
            name, _qtype = question_of(data)
        except (IndexError, struct.error, UnicodeDecodeError):
            return
        self.queried.append(name.lower())
        if self.silent:
            return
        reply = build_a_reply(data, self.ip)
        if self.mode == "large":
            reply += b"\x00" * 6000  # a legitimate EDNS-sized reply, well over 4096 bytes
        if self.mode == "wrong_id":
            reply = bytes([reply[0] ^ 0xFF]) + reply[1:]
        if self.mode == "stranger":
            self._send_from_stranger(reply, addr)
            return
        self.sent_sizes.append(len(reply))
        transport.sendto(reply, addr)

    def _send_from_stranger(self, reply: bytes, addr) -> None:
        """Answer from another socket, so the reply comes from a different source port."""
        stranger = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            stranger.sendto(reply, addr)
        finally:
            stranger.close()


async def exchange(port: int, payload: bytes, *, timeout: float = 2.0) -> bytes | None:
    """Send one datagram to 127.0.0.1:port and return the reply, or None on timeout."""
    loop = asyncio.get_running_loop()
    future: asyncio.Future[bytes] = loop.create_future()

    def on_data(data: bytes, _addr, _transport) -> None:
        if not future.done():
            future.set_result(data)

    transport, _ = await loop.create_datagram_endpoint(
        lambda: _Capture(on_data), remote_addr=("127.0.0.1", port)
    )
    try:
        transport.sendto(payload)
        return await asyncio.wait_for(future, timeout)
    except TimeoutError:
        return None
    finally:
        transport.close()
