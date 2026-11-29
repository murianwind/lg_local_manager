"""Step definitions for features/dns_responder.feature."""

from __future__ import annotations

import contextlib
import ipaddress
import socket
from types import SimpleNamespace

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from custom_components.lg_local_manager.dns_responder import (
    DnsResponder,
    ResponderConfig,
    ResponderError,
)
from custom_components.lg_local_manager.dns_responder.policy import source_allowed
from tests.support import run_async

from . import dnswire

scenarios("dns_responder/features/dns_responder.feature")

QUERY_ID = 0x1A2B


@pytest.fixture
def setup():
    """Settings the Given steps adjust before the responder is started."""
    return SimpleNamespace(
        answer_ip="192.168.0.51",
        allowed=["127.0.0.0/8"],
        upstream_ip="93.184.216.34",
        upstream_silent=False,
        upstream_mode="normal",
        overrides={},
        busy_port_socket=None,
    )


# ---- Given -----------------------------------------------------------------------------------


@given(parsers.parse('응답기는 LG 도메인에 "{ip}" 를 답하도록 설정되어 있다'))
def _answer_ip(setup, ip):
    setup.answer_ip = ip


@given(parsers.parse('허용된 출발지는 "{cidr}" 이다'))
def _allowed(setup, cidr):
    setup.allowed = [cidr]


@given("허용된 출발지가 없다")
def _no_allowed(setup):
    setup.allowed = []


@given(parsers.parse('상위 DNS는 모든 이름에 "{ip}" 를 답한다'))
def _upstream_ip(setup, ip):
    setup.upstream_ip = ip


@given("상위 DNS는 응답하지 않는다")
def _upstream_silent(setup):
    setup.upstream_silent = True


@given("상위 DNS는 ID가 다른 응답을 보낸다")
def _upstream_wrong_id(setup):
    setup.upstream_mode = "wrong_id"


@given("상위 DNS가 아닌 곳이 먼저 응답을 보낸다")
def _upstream_stranger(setup):
    setup.upstream_mode = "stranger"


@given("상위 DNS는 4096바이트를 넘는 응답을 보낸다")
def _upstream_large(setup):
    setup.upstream_mode = "large"


@given(parsers.parse('응답기 설정의 "{field}" 는 "{value}" 이다'))
def _config_override(setup, field, value):
    setup.overrides[field] = value


@given("해당 포트를 다른 프로그램이 이미 쓰고 있다")
def _port_busy(setup):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    setup.busy_port_socket = sock


# ---- When ------------------------------------------------------------------------------------


def _config(setup, upstream_port: int) -> ResponderConfig:
    return ResponderConfig(
        answer_ip=setup.overrides.get("answer_ip", setup.answer_ip),
        upstream=setup.overrides.get("upstream", "127.0.0.1"),
        upstream_port=upstream_port,
        allowed_sources=tuple(ipaddress.ip_network(c) for c in setup.allowed),
        upstream_timeout=0.3,
    )


def _run_queries(
    ctx, setup, *, bad_packet: bytes | None = None, name="", qtype="A", labels=None, names=()
):
    async def main():
        upstream = dnswire.FakeUpstream(
            setup.upstream_ip, silent=setup.upstream_silent, mode=setup.upstream_mode
        )
        await upstream.start()
        responder = DnsResponder(_config(setup, upstream.port), host="127.0.0.1", port=0)
        await responder.start()
        try:
            bad_reply = None
            if bad_packet is not None:
                bad_reply = await dnswire.exchange(responder.port, bad_packet, timeout=0.3)
            query = (
                dnswire.build_query_from_labels(labels, qtype, QUERY_ID)
                if labels
                else dnswire.build_query(name, qtype, QUERY_ID)
            )
            raw = await dnswire.exchange(responder.port, query, timeout=2)
            for more in names:  # further queries, answered or refused
                await dnswire.exchange(responder.port, dnswire.build_query(more, "A"), timeout=0.3)
            return SimpleNamespace(
                reply=dnswire.parse_reply(raw) if raw else None,
                bad_reply=bad_reply,
                reply_size=len(raw) if raw else 0,
                upstream_sent_sizes=list(upstream.sent_sizes),
                upstream_queried=list(upstream.queried),
                seen_sources=set(responder.seen_sources),
                recent_names=list(responder.recent_names),
            )
        finally:
            await responder.stop()
            upstream.close()

    ctx.result = run_async(main())


@when(parsers.parse('"{name}" 의 "{qtype}" 를 질의한다'))
def _query(ctx, setup, name, qtype):
    _run_queries(ctx, setup, name=name, qtype=qtype)


def _names(quoted: str) -> list[str]:
    return [part.strip().strip('"') for part in quoted.split(",")]


@when(parsers.parse("이름 {quoted} 을 차례로 질의한다"))
def _query_in_turn(ctx, setup, quoted):
    first, *rest = _names(quoted)
    _run_queries(ctx, setup, name=first, names=rest)


@when("서로 다른 이름 51개를 차례로 질의한다")
def _query_many(ctx, setup):
    _run_queries(
        ctx, setup, name="n0.lgthinq.com", names=[f"n{i}.lgthinq.com" for i in range(1, 51)]
    )


@when(parsers.parse('형식이 잘못된 "{kind}" 패킷을 보낸 뒤 "{name}" 의 "{qtype}" 를 질의한다'))
def _query_after_malformed(ctx, setup, kind, name, qtype):
    _run_queries(ctx, setup, bad_packet=dnswire.malformed(kind), name=name, qtype=qtype)


@when(parsers.parse('레이블 "{first}" 과 "{second}" 으로 이루어진 이름의 "{qtype}" 를 질의한다'))
def _query_labels(ctx, setup, first, second, qtype):
    _run_queries(ctx, setup, labels=[first, second], qtype=qtype)


@when("이 설정으로 응답기를 만들려 하면")
def _try_build(ctx, setup):
    ctx.error = None
    try:
        DnsResponder(_config(setup, 53), host="127.0.0.1", port=0)
    except ResponderError as err:
        ctx.error = err


@when("응답기를 시작했다가 멈춘다")
def _start_and_stop(ctx, setup):
    async def main():
        responder = DnsResponder(_config(setup, 53), host="127.0.0.1", port=0)
        before = responder.running
        await responder.start()
        during = responder.running
        await responder.stop()
        return SimpleNamespace(before=before, during=during, after=responder.running)

    ctx.result = run_async(main())


@when("응답기를 시작하려 하면")
def _try_start(ctx, setup):
    async def main():
        port = setup.busy_port_socket.getsockname()[1]
        responder = DnsResponder(_config(setup, 53), host="127.0.0.1", port=port)
        try:
            await responder.start()
        finally:
            await responder.stop()

    ctx.error = None
    try:
        run_async(main())
    except ResponderError as err:
        ctx.error = err
    finally:
        with contextlib.suppress(Exception):
            setup.busy_port_socket.close()


# ---- Then ------------------------------------------------------------------------------------


@then(parsers.parse('응답 코드는 "{rcode}" 이다'))
def _rcode(ctx, rcode):
    assert ctx.result.reply is not None, "no reply was received"
    assert ctx.result.reply.rcode == dnswire.RCODES[rcode]


@then(parsers.parse('답은 "{ip}" 이다'))
def _answer(ctx, ip):
    answers = ctx.result.reply.answers
    assert [dnswire.ipv4_of(rdata) for _type, _ttl, rdata in answers] == [ip]


@then(parsers.parse("TTL은 {ttl:d}초이다"))
def _ttl(ctx, ttl):
    assert [t for _type, t, _rdata in ctx.result.reply.answers] == [ttl]


@then("응답은 상위 DNS가 보낸 크기 그대로 전달된다")
def _reply_not_truncated(ctx):
    sent = ctx.result.upstream_sent_sizes
    assert sent and sent[-1] > 4096
    assert ctx.result.reply_size == sent[-1]


@then(parsers.parse('출발지 "{source}" 는 {result}'))
def _source_verdict(setup, source, result):
    networks = [ipaddress.ip_network(c) for c in setup.allowed]
    assert source_allowed(source, networks) is (result == "허용된다")


@then("상위 DNS에 질의가 갔다")
def _upstream_was_asked(ctx):
    assert len(ctx.result.upstream_queried) == 1


@then("시작 전에는 실행 중이 아니었다")
def _not_running_before(ctx):
    assert ctx.result.before is False


@then("시작한 뒤에는 실행 중이었다")
def _running_during(ctx):
    assert ctx.result.during is True


@then("멈춘 뒤에는 실행 중이 아니다")
def _not_running_after(ctx):
    assert ctx.result.after is False


@then("깨진 패킷에는 응답이 오지 않는다")
def _no_reply_to_malformed(ctx):
    assert ctx.result.bad_reply is None


@then("답이 없다")
def _no_answer(ctx):
    assert ctx.result.reply.answers == []


@then("상위 DNS에는 질의가 가지 않았다")
def _upstream_untouched(ctx):
    assert ctx.result.upstream_queried == []


@then(parsers.parse('상위 DNS에 "{name}" 질의가 갔다'))
def _upstream_asked(ctx, name):
    assert ctx.result.upstream_queried == [name.lower()]


@then("응답 ID는 질의 ID와 같다")
def _same_id(ctx):
    assert ctx.result.reply.id == QUERY_ID


@then(parsers.parse('기록된 이름은 "{names}" 이다'))
def _recent_names(ctx, names):
    assert ctx.result.recent_names == names.split(", ")


@then("기록된 이름이 없다")
def _no_recent_names(ctx):
    assert ctx.result.recent_names == []


@then("기록된 이름은 50개이고 가장 오래된 이름은 없다")
def _recent_names_bounded(ctx):
    assert len(ctx.result.recent_names) == 50
    assert "n0.lgthinq.com" not in ctx.result.recent_names
    assert ctx.result.recent_names[0] == "n50.lgthinq.com"


@then(parsers.parse('응답기가 본 출발지에 "{ip}" 이 있다'))
def _seen_source(ctx, ip):
    assert ip in ctx.result.seen_sources
