Feature: LG 계정 로그인
  LG 계정으로 로그인하면 가전이 LG ThinQ 앱에서 쓰던 이름으로 나타나고, 가전별 브릿지로 LG 앱도
  계속 쓸 수 있다. 로그인은 통합 옵션에서 하고, 로그인 주소는 LG 로그인 페이지에서 복사해 붙여 넣는다.

  Background:
    Given 공유기 계정은 "admin" / "secret" 이다
    And 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "list" 모드이다

  Scenario: 로그인하지 않았으면 옵션 메뉴에 로그인만 보인다
    Given 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션 메뉴는 "login" 이다

  Scenario: 국가를 고르고 로그인 후 주소를 붙여 넣으면 로그인된다
    Given 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션에서 "login" 을 고른다
    And 국가 "KR" 을 입력한다
    Then LG 로그인 주소가 안내된다
    When 로그인 후 주소 "https://kr.m.lgaccount.com/login/iabClose?code=abc" 를 붙여 넣는다
    Then 옵션이 저장되고 LG 계정은 로그인된 상태다
    And LG 계정 센서는 켜져 있다

  Scenario: 붙여 넣은 주소 앞뒤의 공백은 지우고 보낸다
    Given 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션에서 "login" 을 고른다
    And 국가 "KR" 을 입력한다
    And 로그인 후 주소 "  https://kr.m.lgaccount.com/login/iabClose?code=abc  " 를 붙여 넣는다
    Then LG에는 공백 없는 주소 "https://kr.m.lgaccount.com/login/iabClose?code=abc" 가 전달되었다

  Scenario: 로그인한 상태에서는 로그아웃과 다시 로그인이 보인다
    Given LG 계정에 로그인되어 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션 메뉴는 "logout, refresh" 이다

  Scenario: 로그인은 풀렸지만 자격 증명이 저장되어 있으면 다시 로그인이 보인다
    Given LG 계정은 로그인이 풀렸지만 자격 증명이 저장되어 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션 메뉴는 "login, refresh" 이다

  Scenario: 로그아웃하면 로그인하지 않은 상태가 된다
    Given LG 계정에 로그인되어 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션에서 "logout" 을 고른다
    And 로그아웃을 확인한다
    Then 옵션이 저장되고 LG 계정은 로그인하지 않은 상태다

  Scenario: 저장된 자격 증명으로 다시 로그인할 수 있다
    Given LG 계정에 로그인되어 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션에서 "refresh" 를 고른다
    Then 옵션이 저장되고 다시 로그인을 요청했다

  Scenario: LG가 로그인 요청을 거부하면 입력 화면에 오류가 표시되고 로그인되지 않는다
    Given 통합이 설정되어 있다
    And LG가 다음 로그인 요청을 거부한다
    When 사용자가 LG 계정 옵션에서 "login" 을 고른다
    And 국가 "KR" 을 입력한다
    Then 입력 화면에 "cloud_failed" 오류가 표시된다
    And LG 계정은 로그인하지 않은 상태다

  Scenario: 데몬의 첫 응답이 늦어도 옵션을 열면 기다렸다가 메뉴를 보여준다
    Given 가짜 rusthinq 가 처음 응답을 붙들고 있다
    And 통합이 설정되어 있다
    When 첫 응답이 풀리는 동안 사용자가 LG 계정 옵션을 연다
    Then 옵션 메뉴는 "login" 이다

  Scenario: LG 계정 상태를 읽는 중에 옵션을 열면 기다렸다가 로그인된 상태의 메뉴를 보여준다
    Given LG 계정에 로그인되어 있다
    And 가짜 rusthinq 가 LG 계정 상태 응답을 붙들고 있다
    And 통합이 설정되어 있다
    When 계정 상태 응답이 풀리는 동안 사용자가 LG 계정 옵션을 연다
    Then 옵션 메뉴는 "logout, refresh" 이다

  Scenario: LG 계정 상태를 읽지 못하면 옵션은 처리하지 못했다며 중단된다
    Given 가짜 rusthinq 가 LG 계정 상태를 읽게 해 주지 않는다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션이 "cloud_failed" 이유로 중단된다

  Scenario: 데몬이 응답하지 않으면 옵션은 연결되지 않았다며 중단된다
    Given 가짜 rusthinq 가 처음 응답을 붙들고 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션이 "not_connected" 이유로 중단된다

  Scenario: LG 브릿지가 없는 데몬이면 옵션은 브릿지가 없다며 중단된다
    Given 가짜 rusthinq 에는 LG 브릿지가 없다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션이 "no_bridge" 이유로 중단된다

  Scenario: 통합이 불러와지지 않았으면 옵션을 열 수 없다
    Given 응답기가 쓸 포트를 다른 프로그램이 이미 쓰고 있다
    And 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션을 연다
    Then 옵션이 "not_loaded" 이유로 중단된다

  Scenario: 로그인해도 기존 옵션은 그대로다
    Given 통합이 설정되어 있다
    When 사용자가 LG 계정 옵션에서 "login" 을 고른다
    And 국가 "KR" 을 입력한다
    And 로그인 후 주소 "https://kr.m.lgaccount.com/login/iabClose?code=abc" 를 붙여 넣는다
    Then 저장된 DNS 포트 옵션은 그대로다
