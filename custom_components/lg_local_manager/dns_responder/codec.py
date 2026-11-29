"""The little of DNS this responder needs: read one question, write an answer or an empty reply.

Queries that cannot be read safely (too short, not a plain single-question query, compressed or
oversized names, non-ASCII labels) are reported as `None` and ignored by the caller.
"""

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass

RCODE_NOERROR = 0
RCODE_SERVFAIL = 2
RCODE_REFUSED = 5

TYPE_A = 1
CLASS_IN = 1

_HEADER = struct.Struct("!HHHHHH")
_FLAG_RESPONSE = 0x8000
_FLAG_RD = 0x0100
_FLAG_RA = 0x0080
_OPCODE_MASK = 0x7800
_MAX_LABEL = 63
_MAX_NAME = 255


@dataclass(frozen=True)
class Query:
    id: int
    flags: int
    labels: tuple[str, ...]  # lower case; a label may itself contain a dot
    qtype: int
    qclass: int
    question: bytes  # the question section as sent, echoed back in replies

    @property
    def name(self) -> str:
        """The labels joined with dots, for display only: not a safe key for matching."""
        return ".".join(self.labels)


def parse_query(data: bytes) -> Query | None:
    if len(data) < _HEADER.size:
        return None
    qid, flags, qdcount, _an, _ns, _ar = _HEADER.unpack_from(data)
    if flags & _FLAG_RESPONSE or flags & _OPCODE_MASK or qdcount != 1:
        return None

    labels: list[str] = []
    offset = _HEADER.size
    name_length = 1  # the closing zero byte
    while True:
        if offset >= len(data):
            return None
        length = data[offset]
        if length == 0:
            offset += 1
            break
        name_length += length + 1
        if length > _MAX_LABEL or name_length > _MAX_NAME:  # also rejects 0xC0 compression
            return None
        raw = data[offset + 1 : offset + 1 + length]
        if len(raw) != length:
            return None
        try:
            labels.append(raw.decode("ascii"))
        except UnicodeDecodeError:
            return None
        offset += 1 + length

    if offset + 4 > len(data):
        return None
    qtype, qclass = struct.unpack_from("!HH", data, offset)
    return Query(
        qid,
        flags,
        tuple(label.lower() for label in labels),
        qtype,
        qclass,
        data[_HEADER.size : offset + 4],
    )


def build_answer(query: Query, ip: str, ttl: int) -> bytes:
    """A reply with one A record pointing at `ip`."""
    answer = (
        b"\xc0\x0c"  # the name, as a pointer to the question
        + struct.pack("!HHIH", TYPE_A, CLASS_IN, ttl, 4)
        + ipaddress.IPv4Address(ip).packed
    )
    return _header(query, RCODE_NOERROR, answers=1) + query.question + answer


def build_empty(query: Query, rcode: int) -> bytes:
    """A reply with the given response code and no answers."""
    return _header(query, rcode, answers=0) + query.question


def _header(query: Query, rcode: int, *, answers: int) -> bytes:
    flags = _FLAG_RESPONSE | _FLAG_RA | (query.flags & _FLAG_RD) | rcode
    return _HEADER.pack(query.id, flags, 1, answers, 0, 0)
