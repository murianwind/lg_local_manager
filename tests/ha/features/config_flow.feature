Feature: 통합 설정 화면
  공유기 주소와 관리자 계정만 입력하면 나머지(HA 주소, 상위 DNS, 허용 출발지)는 자동으로 채워진다.
  채울 수 없는 값은 추측하지 않고 이유와 함께 중단한다.

  Background:
    Given 공유기 계정은 "admin" / "secret" 이다
    And HA의 주소는 "192.168.0.51" 이다

  Scenario: 올바른 계정이면 항목이 만들어지고 나머지 값은 자동으로 채워진다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 항목이 만들어진다
    And 저장된 서버 주소는 "192.168.0.51" 이다
    And 저장된 상위 DNS는 "210.220.163.82" 이다
    And 저장된 허용 출발지는 "192.168.0.0/24" 이다
    And 저장된 공유기 주소는 입력한 것과 같다

  Scenario: http:// 없이 주소만 입력해도 된다
    When 사용자가 http:// 없이 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 항목이 만들어진다
    And 저장된 공유기 주소는 입력한 것과 같다

  Scenario: 비밀번호가 틀리면 입력 화면에 인증 오류를 보여준다
    When 사용자가 공유기 주소와 계정 "admin" / "wrong" 을 입력한다
    Then 입력 화면에 "invalid_auth" 오류가 표시된다

  Scenario: 공유기에 연결할 수 없으면 입력 화면에 연결 오류를 보여준다
    When 사용자가 닫힌 주소와 계정 "admin" / "secret" 을 입력한다
    Then 입력 화면에 "cannot_connect" 오류가 표시된다

  Scenario: DNS 리다이렉트를 지원하지 않는 공유기이면 입력 화면에 알려준다
    Given 공유기가 DNS 리다이렉트 기능을 제공하지 않는다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 입력 화면에 "unsupported_router" 오류가 표시된다

  Scenario: 공유기가 상위 DNS를 알려주지 않으면 추측하지 않고 중단한다
    Given 공유기가 상위 DNS 주소를 알려주지 않는다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 설정이 "no_upstream_dns" 이유로 중단된다

  Scenario: HA의 주소를 알 수 없으면 추측하지 않고 중단한다
    Given HA의 주소를 알 수 없다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 설정이 "no_local_ip" 이유로 중단된다

  Scenario Outline: 쓸 수 없는 HA 주소가 감지되면 추측하지 않고 중단한다
    Given HA의 주소는 "<address>" 이다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 설정이 "no_local_ip" 이유로 중단된다

    Examples:
      | address       |
      | 127.0.0.1     |
      | 0.0.0.0       |
      | 169.254.10.20 |
      | not-an-ip     |

  Scenario: 이미 설정되어 있으면 하나만 허용한다
    Given 이미 설정된 항목이 있다
    When 사용자가 설정 화면을 시작한다
    Then 설정이 "single_instance_allowed" 이유로 중단된다

  Scenario: 비밀번호가 바뀌어 재인증하면 새 비밀번호로 항목이 갱신된다
    Given 이미 설정된 항목이 있다
    When 재인증을 시작해 새 비밀번호 "secret" 을 입력한다
    Then 재인증이 끝나고 항목의 비밀번호는 "secret" 이다

  Scenario: 재인증에서 틀린 비밀번호를 넣으면 다시 입력하게 한다
    Given 이미 설정된 항목이 있다
    When 재인증을 시작해 새 비밀번호 "wrong" 을 입력한다
    Then 입력 화면에 "invalid_auth" 오류가 표시된다

  Scenario: 가전이 접속할 포트를 다른 프로그램이 쓰고 있으면 입력 화면에 알려주고 항목을 만들지 않는다
    Given 가전이 접속할 포트를 다른 프로그램이 쓰고 있다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 입력 화면에 "ports_unavailable" 오류가 표시된다

  Scenario: 기본 포트 4개를 확인한다
    When 사용자가 공유기 주소와 계정 "admin" / "secret" 을 입력한다
    Then 확인한 포트는 "https=443, mqtt=8883, thinq1_https=46030, thinq1=47878" 이다
