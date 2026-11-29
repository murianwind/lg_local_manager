"""Step definitions for features/router_session.feature."""

from __future__ import annotations

from pytest_bdd import given, parsers, scenarios, then, when

scenarios("iptime/features/router_session.feature")


@given("공유기가 다음 호출에서 세션 만료를 응답한다")
def _expire(router):
    router.expire_next = True


@when(parsers.parse('올바른 계정으로 "{method}" 을 호출한다'))
def _call(run, method):
    run(lambda _manager, client: client.call(method))


@when(parsers.parse('틀린 비밀번호로 "{method}" 을 호출한다'))
def _call_wrong_password(run, method):
    run(lambda _manager, client: client.call(method), expect_error=True, password="wrong")


@when(parsers.parse('닫힌 주소로 "{method}" 을 호출한다'))
def _call_closed(run, closed_url, method):
    run(lambda _manager, client: client.call(method), expect_error=True, base_url=closed_url)


@then("호출은 성공한다")
def _succeeded(ctx):
    assert ctx.error is None
    assert ctx.result is not None


@then("로그인은 한 번 했다")
def _one_login(router):
    assert router.login_attempts == 1


@then("로그인은 두 번 했다")
def _two_logins(router):
    assert router.login_attempts == 2
