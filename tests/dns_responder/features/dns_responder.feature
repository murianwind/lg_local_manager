Feature: LG 기기용 DNS 응답기
  가전이 LG 서버 이름을 물으면 HA 주소로 답하고, 그 밖의 이름은 상위 DNS에 전달한다.
  허용하지 않은 출발지에는 답하지 않아 열린 DNS 서버가 되지 않게 한다.

  Background:
    Given 응답기는 LG 도메인에 "192.168.0.51" 를 답하도록 설정되어 있다
    And 허용된 출발지는 "127.0.0.0/8" 이다
    And 상위 DNS는 모든 이름에 "93.184.216.34" 를 답한다

  Scenario Outline: LG 도메인의 A 질의에는 HA 주소로 답한다
    When "<name>" 의 "A" 를 질의한다
    Then 응답 코드는 "NOERROR" 이다
    And 답은 "192.168.0.51" 이다
    And TTL은 30초이다
    And 상위 DNS에는 질의가 가지 않았다
    And 응답 ID는 질의 ID와 같다

    Examples:
      | name                      |
      | common.lgthinq.com        |
      | route.lgthinq.com         |
      | common.iot.kic.lgthinq.com |
      | Common.LGThinQ.com        |
      | lgthinq.com               |

  Scenario Outline: 이름만 비슷한 도메인은 LG 도메인으로 취급하지 않고 전달한다
    When "<name>" 의 "A" 를 질의한다
    Then 답은 "93.184.216.34" 이다
    And 상위 DNS에 "<name>" 질의가 갔다

    Examples:
      | name                        |
      | notlgthinq.com              |
      | lgthinq.com.example.org     |
      | www.example.com             |

  Scenario Outline: LG 도메인의 A가 아닌 질의에는 빈 정상 응답을 준다
    When "common.lgthinq.com" 의 "<type>" 를 질의한다
    Then 응답 코드는 "NOERROR" 이다
    And 답이 없다
    And 상위 DNS에는 질의가 가지 않았다

    Examples:
      | type |
      | AAAA |
      | TXT  |

  Scenario: 다른 도메인의 응답은 상위 DNS의 것을 그대로 돌려준다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답 코드는 "NOERROR" 이다
    And 답은 "93.184.216.34" 이다
    And 응답 ID는 질의 ID와 같다

  Scenario: 허용되지 않은 출발지에는 거절한다
    Given 허용된 출발지는 "10.0.0.0/8" 이다
    When "common.lgthinq.com" 의 "A" 를 질의한다
    Then 응답 코드는 "REFUSED" 이다
    And 답이 없다
    And 상위 DNS에는 질의가 가지 않았다

  Scenario: 허용된 출발지가 없으면 모두 거절한다
    Given 허용된 출발지가 없다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답 코드는 "REFUSED" 이다
    And 상위 DNS에는 질의가 가지 않았다

  Scenario: 4096바이트를 넘는 상위 DNS 응답도 잘리지 않고 그대로 전달한다
    Given 상위 DNS는 4096바이트를 넘는 응답을 보낸다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답은 상위 DNS가 보낸 크기 그대로 전달된다

  Scenario: 상위 DNS가 응답하지 않으면 서버 실패로 답한다
    Given 상위 DNS는 응답하지 않는다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답 코드는 "SERVFAIL" 이다

  Scenario: 상위 DNS 응답의 ID가 질의와 다르면 무시하고 서버 실패로 답한다
    Given 상위 DNS는 ID가 다른 응답을 보낸다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답 코드는 "SERVFAIL" 이다
    And 답이 없다

  Scenario: 상위 DNS가 아닌 곳에서 온 응답은 무시하고 서버 실패로 답한다
    Given 상위 DNS가 아닌 곳이 먼저 응답을 보낸다
    When "www.example.com" 의 "A" 를 질의한다
    Then 응답 코드는 "SERVFAIL" 이다
    And 답이 없다

  Scenario Outline: 형식이 잘못된 패킷은 무시하고 이후 질의에는 정상으로 답한다
    When 형식이 잘못된 "<kind>" 패킷을 보낸 뒤 "common.lgthinq.com" 의 "A" 를 질의한다
    Then 깨진 패킷에는 응답이 오지 않는다
    And 응답 코드는 "NOERROR" 이다
    And 답은 "192.168.0.51" 이다

    Examples:
      | kind            |
      | 너무 짧은       |
      | 압축 포인터     |
      | 너무 긴 레이블  |
      | 너무 긴 이름    |
      | 잘린 이름       |
      | 질문이 두 개    |
      | 응답 패킷       |
      | 표준 질의 아님  |
      | ASCII가 아닌 이름 |

  Scenario Outline: 출발지 주소 표기가 달라도 허용 목록으로 올바르게 판정한다
    Given 허용된 출발지는 "<allowed>" 이다
    Then 출발지 "<source>" 는 <result>

    Examples:
      | allowed     | source           | result   |
      | 127.0.0.0/8 | 127.0.0.1        | 허용된다 |
      | 127.0.0.0/8 | ::ffff:127.0.0.1 | 허용된다 |
      | 10.0.0.0/8  | ::ffff:127.0.0.1 | 거절된다 |
      | ::1/128     | ::1              | 허용된다 |
      | ::1/128     | 127.0.0.1        | 거절된다 |

  Scenario: 점이 들어 있는 레이블은 이어 붙이지 않고 별개의 이름으로 전달한다
    When 레이블 "foo.lgthinq" 과 "com" 으로 이루어진 이름의 "A" 를 질의한다
    Then 답은 "93.184.216.34" 이다
    And 상위 DNS에 질의가 갔다

  Scenario Outline: 잘못된 설정은 시작하기 전에 거부한다
    Given 응답기 설정의 "<field>" 는 "<value>" 이다
    When 이 설정으로 응답기를 만들려 하면
    Then "ResponderConfigError" 오류가 난다

    Examples:
      | field     | value        |
      | answer_ip | not-an-ip    |
      | answer_ip | ::1          |
      | upstream  | not-an-ip    |
      | upstream  | fe80::1%eth0 |

  Scenario: 질의한 출발지 주소를 기록해 둔다
    When "common.lgthinq.com" 의 "A" 를 질의한다
    Then 응답기가 본 출발지에 "127.0.0.1" 이 있다

  Scenario: 질의된 이름을 최근 것부터 기록해 둔다
    When 이름 "common.lgthinq.com", "www.example.com" 을 차례로 질의한다
    Then 기록된 이름은 "www.example.com, common.lgthinq.com" 이다

  Scenario: 같은 이름을 다시 물으면 한 번만 기록하고 가장 최근으로 옮긴다
    When 이름 "a.lgthinq.com", "b.lgthinq.com", "A.LGThinQ.com" 을 차례로 질의한다
    Then 기록된 이름은 "a.lgthinq.com, b.lgthinq.com" 이다

  Scenario: 허용되지 않은 출발지의 질의 이름은 기록하지 않는다
    Given 허용된 출발지는 "10.0.0.0/8" 이다
    When 이름 "common.lgthinq.com" 을 차례로 질의한다
    Then 기록된 이름이 없다

  Scenario: 기록하는 이름은 최근 50개까지이다
    When 서로 다른 이름 51개를 차례로 질의한다
    Then 기록된 이름은 50개이고 가장 오래된 이름은 없다

  Scenario: 응답기는 시작하면 실행 중이고 멈추면 실행 중이 아니다
    When 응답기를 시작했다가 멈춘다
    Then 시작 전에는 실행 중이 아니었다
    And 시작한 뒤에는 실행 중이었다
    And 멈춘 뒤에는 실행 중이 아니다

  Scenario: 포트가 이미 사용 중이면 시작하지 못한다
    Given 해당 포트를 다른 프로그램이 이미 쓰고 있다
    When 응답기를 시작하려 하면
    Then "ResponderStartError" 오류가 난다
