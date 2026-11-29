Feature: 내장 rusthinq 데몬
  이 통합이 rusthinq 데몬을 직접 실행한다. 데몬은 가전이 접속할 서버이므로,
  공유기가 가전을 DNS 응답기로 보내기 전에 먼저 떠 있어야 한다.

  Background:
    Given 공유기 계정은 "admin" / "secret" 이다
    And 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "list" 모드이다

  Scenario: 설정하면 실제 데몬이 시작되고 관리 API가 응답한다
    Given 실제 rusthinq 데몬을 쓴다
    And 통합이 설정되어 있다
    Then 항목은 불러와진 상태다
    And 데몬의 관리 API가 응답한다

  Scenario: 통합을 내리면 데몬 프로세스가 끝난다
    Given 실제 rusthinq 데몬을 쓴다
    And 통합이 설정되어 있다
    When 통합을 내린다
    Then 데몬 프로세스는 끝나 있다
    And 응답기는 멈춰 있다

  Scenario: 데몬이 쓸 포트를 다른 프로그램이 쓰면 재시도 상태이고 응답기는 시작되지 않는다
    Given 실제 rusthinq 데몬을 쓴다
    And 데몬이 쓸 포트를 다른 프로그램이 이미 쓰고 있다
    And 통합이 설정되어 있다
    Then 항목은 재시도 상태다
    And 포트 사용 불가 문제가 알려져 있다
    And 응답기는 시작되지 않았다

  Scenario: 포트가 비면 다시 불러와지고 포트 문제 알림은 사라진다
    Given 실제 rusthinq 데몬을 쓴다
    And 데몬이 쓸 포트를 다른 프로그램이 이미 쓰고 있다
    And 통합이 설정되어 있다
    When 다른 프로그램이 포트를 놓고 통합을 다시 불러온다
    Then 항목은 불러와진 상태다
    And 포트 사용 불가 문제는 없다

  Scenario: 응답기가 시작되지 못하면 이미 뜬 데몬도 끝난다
    Given 실제 rusthinq 데몬을 쓴다
    And 응답기가 쓸 포트를 다른 프로그램이 이미 쓰고 있다
    And 통합이 설정되어 있다
    Then 항목은 재시도 상태다
    And 데몬 프로세스는 끝나 있다

  Scenario: 공유기를 읽지 못하면 데몬도 응답기도 시작되지 않는다
    Given 통합에 저장된 비밀번호가 공유기의 것과 다르다
    And 통합이 설정되어 있다
    Then 데몬은 시작되지 않았다
    And 응답기는 시작되지 않았다

  Scenario: 데몬이 알린 가전은 이 통합 아래 엔티티로 나타난다
    Given 가짜 rusthinq 가 에어컨 "00000000-0000-0000-0000-0000000000ac" 을 알린다
    And 통합이 설정되어 있다
    Then 이 통합의 에어컨 엔티티가 있고 가전 장치는 1개이다

  Scenario: 데몬과 연결이 끊기면 가전 엔티티는 사용할 수 없다
    Given 가짜 rusthinq 가 에어컨 "00000000-0000-0000-0000-0000000000ac" 을 알린다
    And 통합이 설정되어 있다
    And 에어컨 엔티티가 나타나 있다
    When 가짜 rusthinq 가 멈춘다
    Then 에어컨 엔티티는 사용할 수 없다
