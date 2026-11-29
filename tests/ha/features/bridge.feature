Feature: 가전과 rusthinq 가전의 연결, 그리고 안전한 등록 해제
  공유기가 아는 가전(MAC)과 rusthinq가 아는 가전은 서로를 알려 주지 않으므로, 사용자가 가전마다
  한 번 짝을 골라 준다. 짝을 알아야 등록을 해제할 때 그 가전의 LG 브릿지를 먼저 멈출 수 있다.

  Background:
    Given 공유기 계정은 "admin" / "secret" 이다
    And 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "list" 모드이다
    And 공유기에 다음 기기들이 연결되어 있다
      | mac               | ip          | name                   |
      | 20:3D:BD:DD:25:CB | 192.168.0.2 | LGE_AC2_open           |
      | 4C:BA:D7:3F:B9:52 | 192.168.0.8 | LG_Smart_Laundry2_open |
    And 가짜 rusthinq 에 가전 "aaaaaaaa-0000-0000-0000-000000000001" 의 이름은 "에어컨" 이고 브릿지는 "켜짐" 이다
    And 가짜 rusthinq 에 가전 "bbbbbbbb-0000-0000-0000-000000000002" 의 이름은 "세탁기" 이고 브릿지는 "켜짐" 이다

  Scenario: 연결 선택지에는 rusthinq 가전이 나오고 처음에는 연결이 없다
    Given 통합이 설정되어 있다
    Then 가전 "20:3D:BD:DD:25:CB" 의 연결 선택지는 "none, 에어컨 · aaaaaaaa, 세탁기 · bbbbbbbb" 이다
    And 가전 "20:3D:BD:DD:25:CB" 의 연결은 "none" 이다

  Scenario: 관리자가 가전을 고르면 연결이 저장된다
    Given 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 연결로 "에어컨 · aaaaaaaa" 를 고른다
    Then 가전 "20:3D:BD:DD:25:CB" 의 연결은 "에어컨 · aaaaaaaa" 이다
    And 저장된 연결은 "20:3D:BD:DD:25:CB" → "aaaaaaaa-0000-0000-0000-000000000001" 이다

  Scenario: 다른 가전에 연결된 rusthinq 가전은 다른 가전의 선택지에서 빠진다
    Given 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    Then 가전 "4C:BA:D7:3F:B9:52" 의 연결 선택지는 "none, 세탁기 · bbbbbbbb" 이다
    And 가전 "20:3D:BD:DD:25:CB" 의 연결 선택지는 "none, 에어컨 · aaaaaaaa, 세탁기 · bbbbbbbb" 이다

  Scenario: 연결 안 함을 고르면 저장된 연결이 없어진다
    Given 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 연결로 "none" 를 고른다
    Then 가전 "20:3D:BD:DD:25:CB" 의 연결은 "none" 이다
    And 저장된 연결은 없다

  Scenario: 다른 가전이 쓰는 rusthinq 가전은 고를 수 없다
    Given 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "4C:BA:D7:3F:B9:52" 의 연결로 "에어컨 · aaaaaaaa" 를 고르려 하면
    Then "ServiceValidationError" 오류가 난다
    And 저장된 연결은 "20:3D:BD:DD:25:CB" → "aaaaaaaa-0000-0000-0000-000000000001" 뿐이다

  Scenario: 관리자가 아니면 연결을 바꿀 수 없다
    Given 통합이 설정되어 있다
    When 관리자가 아닌 사용자가 가전 "20:3D:BD:DD:25:CB" 의 연결을 바꾸려 하면
    Then "Unauthorized" 오류가 난다
    And 저장된 연결은 없다

  Scenario: 연결된 가전을 해제하면 브릿지를 먼저 멈추고 공유기 목록에서 뺀다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에 브릿지 요청 "disable" 이 갔다
    And 대상 기기가 없다

  Scenario: 공유기 목록을 바꾸지 못하면 멈춘 브릿지를 다시 켠다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    And 공유기가 변경 요청에 실패한다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And rusthinq 에 브릿지 요청 "disable, enable" 이 차례로 갔다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 브릿지가 꺼져 있던 가전은 해제해도 다시 켜지 않는다
    Given 가짜 rusthinq 에 가전 "cccccccc-0000-0000-0000-000000000003" 의 이름은 "제습기" 이고 브릿지는 "꺼짐" 이다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "cccccccc-0000-0000-0000-000000000003" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에는 브릿지 요청이 가지 않았다
    And 대상 기기가 없다

  Scenario: 꺼졌지만 아직 LG와 연결된 브릿지는 연결이 끊길 때까지 기다린다
    Given 가짜 rusthinq 에 가전 "cccccccc-0000-0000-0000-000000000003" 의 이름은 "제습기" 이고 브릿지는 "끊기는 중" 이다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "cccccccc-0000-0000-0000-000000000003" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에 브릿지 요청 "disable" 이 갔다
    And 대상 기기가 없다

  Scenario: 통합이 마지막으로 읽은 뒤에 브릿지가 켜졌어도 해제할 때는 최신 상태를 따른다
    Given 가짜 rusthinq 에 가전 "cccccccc-0000-0000-0000-000000000003" 의 이름은 "제습기" 이고 브릿지는 "꺼짐" 이다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "cccccccc-0000-0000-0000-000000000003" 에 연결되어 있다
    And 통합이 설정되어 있다
    And 가짜 rusthinq 의 가전 "cccccccc-0000-0000-0000-000000000003" 의 브릿지가 알림 없이 켜졌다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에 브릿지 요청 "disable" 이 갔다
    And 대상 기기가 없다

  Scenario: 브릿지가 멈추지 않으면 해제는 실패하고 목록은 그대로이다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 가짜 rusthinq 는 브릿지를 끄라는 요청에 응하지 않는다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And rusthinq 에 브릿지 요청 "disable, enable" 이 차례로 갔다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 연결되지 않은 가전은 브릿지가 켜진 가전이 있으면 해제할 수 없다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And rusthinq 에는 브릿지 요청이 가지 않았다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 브릿지가 켜진 가전이 없으면 연결되지 않은 가전도 해제된다
    Given 가짜 rusthinq 의 모든 가전은 브릿지가 꺼져 있다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에는 브릿지 요청이 가지 않았다
    And 대상 기기가 없다

  Scenario: 연결된 가전을 rusthinq 가 모르면 브릿지를 건드리지 않고 해제한다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "dddddddd-0000-0000-0000-000000000009" 에 연결되어 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then rusthinq 에는 브릿지 요청이 가지 않았다
    And 대상 기기가 없다

  Scenario: 데몬과 연결되지 않았으면 가전 목록을 믿을 수 없으므로 해제할 수 없다
    Given 가짜 rusthinq 가 처음 응답을 붙들고 있다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 데몬에서 가전 목록을 읽지 못하면 오래된 목록을 믿지 않고 해제할 수 없다
    Given 가짜 rusthinq 의 모든 가전은 브릿지가 꺼져 있다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 통합이 설정되어 있다
    And 가짜 rusthinq 의 가전 "aaaaaaaa-0000-0000-0000-000000000001" 의 브릿지가 알림 없이 켜졌다
    And 가짜 rusthinq 는 가전 목록을 읽게 해 주지 않는다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And rusthinq 에는 브릿지 요청이 가지 않았다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 브릿지가 멈추기를 기다리는 중에 해제가 취소되면 브릿지를 다시 켠다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 가짜 rusthinq 는 브릿지를 끄라는 요청에 응하지 않는다
    And 통합이 설정되어 있다
    When 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄는 도중에 취소된다
    Then rusthinq 에 브릿지 요청 "disable, enable" 이 차례로 갔다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 브릿지를 끄라는 요청에 답이 오기 전에 해제가 취소되어도 브릿지를 다시 켠다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 가짜 rusthinq 는 브릿지를 끈 뒤 1초 뒤에 답한다
    And 통합이 설정되어 있다
    When 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄는 도중에 취소된다
    Then rusthinq 에 브릿지 요청 "disable, enable" 이 차례로 갔다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: rusthinq 가 브릿지를 끄라는 요청을 거부하면 다시 켜려 하지 않고 해제는 실패한다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 가전 "20:3D:BD:DD:25:CB" 는 rusthinq 가전 "aaaaaaaa-0000-0000-0000-000000000001" 에 연결되어 있다
    And 통합이 설정되어 있다
    And 가짜 rusthinq 가 다음 브릿지 요청을 거부한다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끄려 하면
    Then "HomeAssistantError" 오류가 난다
    And rusthinq 에 브릿지 요청 "disable" 이 갔다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다
