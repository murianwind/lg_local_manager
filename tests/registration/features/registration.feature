Feature: 가전 등록과 해제
  가전 한 대를 등록하면 그 기기의 DNS 요청이 응답기로 오게 되고, 해제하면 원래대로 돌아간다.
  준비가 안 된 상태에서는 공유기를 건드리지 않고, 해제는 브릿지를 먼저 멈춘 뒤에 한다.

  Background:
    Given 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "list" 모드이다
    And 응답기가 실행 중이다
    And 브릿지 연동이 있다

  Scenario: 준비가 되어 있으면 가전을 등록하고 재연결을 안내한다
    When "20:3D:BD:DD:25:CB" 가전을 등록한다
    Then 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다
    And 결과는 "변경됨" 이다
    And Wi-Fi 재연결 안내가 있다

  Scenario: 이미 등록된 가전을 다시 등록해도 공유기를 건드리지 않는다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 가전을 등록한다
    Then 결과는 "변경 없음" 이다
    And Wi-Fi 재연결 안내가 없다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 응답기가 꺼져 있으면 등록하지 않는다
    Given 응답기가 꺼져 있다
    When "20:3D:BD:DD:25:CB" 가전을 등록하려 하면
    Then "NotReadyError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 공유기의 DNS 리다이렉트가 꺼져 있으면 등록하지 않는다
    Given 공유기 DNS 리다이렉트가 꺼져 있다
    When "20:3D:BD:DD:25:CB" 가전을 등록하려 하면
    Then "NotReadyError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 공유기의 리다이렉트 서버가 다른 주소이면 등록하지 않는다
    Given 공유기 리다이렉트 서버는 "8.8.8.8" 이다
    When "20:3D:BD:DD:25:CB" 가전을 등록하려 하면
    Then "NotReadyError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 공유기가 모든 기기에 적용하는 모드이면 등록하지 않는다
    Given 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "all" 모드이다
    When "20:3D:BD:DD:25:CB" 가전을 등록하려 하면
    Then "UnsafeScopeError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 해제하면 브릿지를 먼저 멈추고 그 다음 목록에서 뺀다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 대상 기기에 "4C:BA:D7:3F:B9:52" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 가전을 해제한다
    Then 브릿지는 "20:3D:BD:DD:25:CB" 를 멈췄다
    And 브릿지가 멈출 때 "20:3D:BD:DD:25:CB" 는 아직 목록에 있었다
    And 대상 기기는 "4C:BA:D7:3F:B9:52" 만 있다
    And 결과는 "변경됨" 이다
    And Wi-Fi 재연결 안내가 있다

  Scenario: 브릿지를 멈추지 못하면 목록은 그대로 두고 오류로 알린다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 브릿지가 멈추지 못한다
    When "20:3D:BD:DD:25:CB" 가전을 해제하려 하면
    Then "BridgeError" 오류가 난다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 공유기가 모든 기기에 적용하는 모드이면 브릿지를 멈추기 전에 해제를 거부한다
    Given 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "all" 모드이다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 가전을 해제하려 하면
    Then "UnsafeScopeError" 오류가 난다
    And 브릿지는 아무것도 멈추지 않았다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 목록에서 빼지 못하면 멈췄던 브릿지를 다시 켠다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 공유기가 변경 요청을 거부한다
    When "20:3D:BD:DD:25:CB" 가전을 해제하려 하면
    Then "RouterApiError" 오류가 난다
    And 브릿지는 "20:3D:BD:DD:25:CB" 를 멈췄다
    And 브릿지는 "20:3D:BD:DD:25:CB" 를 다시 켰다

  Scenario: 원래 멈춰 있던 브릿지는 실패해도 다시 켜지 않는다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 브릿지는 이미 멈춰 있었다
    And 공유기가 변경 요청을 거부한다
    When "20:3D:BD:DD:25:CB" 가전을 해제하려 하면
    Then "RouterApiError" 오류가 난다
    And 브릿지는 아무것도 다시 켜지 않았다

  Scenario: 브릿지를 다시 켜지 못해도 원래 오류를 알린다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 공유기가 변경 요청을 거부한다
    And 브릿지를 다시 켜지 못한다
    When "20:3D:BD:DD:25:CB" 가전을 해제하려 하면
    Then "RouterApiError" 오류가 난다

  Scenario: 해제 도중 취소되어도 멈췄던 브릿지를 다시 켜고 취소는 그대로 전달한다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 공유기가 변경 요청에 한참 걸린다
    When "20:3D:BD:DD:25:CB" 가전 해제 도중에 요청을 취소한다
    Then 해제 요청은 취소된 상태로 끝났다
    And 브릿지는 "20:3D:BD:DD:25:CB" 를 멈췄다
    And 브릿지는 "20:3D:BD:DD:25:CB" 를 다시 켰다

  Scenario: 공유기가 변경을 적용한 뒤 응답 전에 취소되면 브릿지를 다시 켜지 않는다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 공유기가 변경은 적용하지만 응답이 늦는다
    When "20:3D:BD:DD:25:CB" 가전 해제 도중에 요청을 취소한다
    Then 해제 요청은 취소된 상태로 끝났다
    And 대상 기기가 없다
    And 브릿지는 "20:3D:BD:DD:25:CB" 를 멈췄다
    And 브릿지는 아무것도 다시 켜지 않았다

  Scenario: 변경이 적용됐는지 확인할 수 없으면 브릿지를 다시 켜지 않는다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 공유기가 변경은 적용하지만 응답이 늦는다
    And 변경 직후의 확인 조회가 한 번 실패한다
    When "20:3D:BD:DD:25:CB" 가전 해제 도중에 요청을 취소한다
    Then 해제 요청은 취소된 상태로 끝났다
    And 브릿지는 아무것도 다시 켜지 않았다

  Scenario: 브릿지 연동이 없으면 목록에서만 뺀다
    Given 브릿지 연동이 없다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 가전을 해제한다
    Then 대상 기기가 없다
    And 결과는 "변경됨" 이다

  Scenario: 등록된 적 없는 가전을 해제해도 아무것도 하지 않는다
    When "20:3D:BD:DD:25:CB" 가전을 해제한다
    Then 결과는 "변경 없음" 이다
    And Wi-Fi 재연결 안내가 없다
    And 브릿지는 아무것도 멈추지 않았다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 해제는 공유기가 준비되지 않았어도 할 수 있다
    Given 응답기가 꺼져 있다
    And 공유기 DNS 리다이렉트가 꺼져 있다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 가전을 해제한다
    Then 대상 기기가 없다

  Scenario: 두 가전을 동시에 등록해도 둘 다 목록에 남는다
    When 두 가전 "20:3D:BD:DD:25:CB" 와 "4C:BA:D7:3F:B9:52" 를 동시에 등록한다
    Then 대상 기기는 "20:3D:BD:DD:25:CB, 4C:BA:D7:3F:B9:52" 만 있다

  Scenario: 같은 가전의 등록과 해제가 동시에 와도 요청 순서대로 처리한다
    When 같은 가전 "20:3D:BD:DD:25:CB" 의 등록과 해제를 동시에 요청한다
    Then 대상 기기가 없다

  Scenario: 가전 목록은 LG 후보에 등록 여부를 붙여서 보여준다
    Given 공유기에 다음 기기들이 연결되어 있다
      | mac               | ip           | name                   |
      | 20:3D:BD:DD:25:CB | 192.168.0.2  | LGE_AC2_open           |
      | 4C:BA:D7:3F:B9:52 | 192.168.0.8  | LG_Smart_Laundry2_open |
      | B0:2A:43:65:52:A8 | 192.168.0.9  | Google-Home-Mini       |
    And 대상 기기에 "4C:BA:D7:3F:B9:52" 가 이미 있다
    When 가전 목록을 조회한다
    Then 가전 목록은 다음과 같다
      | mac               | name                   | registered |
      | 20:3D:BD:DD:25:CB | LGE_AC2_open           | 아니오     |
      | 4C:BA:D7:3F:B9:52 | LG_Smart_Laundry2_open | 예         |
