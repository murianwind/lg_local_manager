Feature: ipTIME 공유기 세션 관리
  공유기 호출은 로그인 세션이 필요하고, 세션이 만료되면 한 번만 다시 로그인한다.

  Scenario: 올바른 계정으로 호출하면 로그인 후 결과를 돌려받는다
    Given 공유기 계정은 "admin" / "secret" 이다
    When 올바른 계정으로 "network/dns/redirect/get" 을 호출한다
    Then 호출은 성공한다
    And 로그인은 한 번 했다

  Scenario: 세션이 만료되면 한 번 다시 로그인하고 재시도한다
    Given 공유기 계정은 "admin" / "secret" 이다
    And 공유기가 다음 호출에서 세션 만료를 응답한다
    When 올바른 계정으로 "network/dns/redirect/get" 을 호출한다
    Then 호출은 성공한다
    And 로그인은 두 번 했다

  Scenario: 비밀번호가 틀리면 인증 오류를 내고 더 시도하지 않는다
    Given 공유기 계정은 "admin" / "secret" 이다
    When 틀린 비밀번호로 "network/dns/redirect/get" 을 호출한다
    Then "RouterAuthError" 오류가 난다
    And 로그인은 한 번 했다

  Scenario: 공유기에 연결할 수 없으면 연결 오류를 낸다
    When 닫힌 주소로 "network/dns/redirect/get" 을 호출한다
    Then "RouterConnectionError" 오류가 난다
