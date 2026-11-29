Feature: LG 가전 로컬 제어 스위치
  공유기가 아는 LG 가전마다 "로컬 제어" 스위치가 생기고, 켜고 끄면 등록과 해제가 된다.
  공유기 설정을 바꾸는 조작은 관리자만 할 수 있다.

  Background:
    Given 공유기 계정은 "admin" / "secret" 이다
    And 공유기 DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이며 "list" 모드이다
    And 공유기에 다음 기기들이 연결되어 있다
      | mac               | ip          | name                   |
      | 20:3D:BD:DD:25:CB | 192.168.0.2 | LGE_AC2_open           |
      | 4C:BA:D7:3F:B9:52 | 192.168.0.8 | LG_Smart_Laundry2_open |
      | B0:2A:43:65:52:A8 | 192.168.0.9 | Google-Home-Mini       |

  Scenario: 설정하면 LG 가전마다 스위치가 생기고 다른 기기는 제외된다
    Given 통합이 설정되어 있다
    Then 로컬 제어 스위치는 "20:3D:BD:DD:25:CB, 4C:BA:D7:3F:B9:52" 에만 있다
    And 항목은 불러와진 상태다

  Scenario: 이미 등록된 가전의 스위치는 켜져 있다
    Given 대상 기기에 "4C:BA:D7:3F:B9:52" 가 이미 있다
    And 통합이 설정되어 있다
    Then 가전 "4C:BA:D7:3F:B9:52" 의 스위치는 켜져 있다
    And 가전 "20:3D:BD:DD:25:CB" 의 스위치는 꺼져 있다

  Scenario: 관리자가 스위치를 켜면 등록되고 Wi-Fi 재연결 안내가 뜬다
    Given 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 켠다
    Then 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다
    And 가전 "20:3D:BD:DD:25:CB" 의 스위치는 켜져 있다
    And 가전 "20:3D:BD:DD:25:CB" 에 대한 재연결 안내 알림이 만들어졌다

  Scenario: 관리자가 스위치를 끄면 해제된다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 끈다
    Then 대상 기기가 없다
    And 가전 "20:3D:BD:DD:25:CB" 의 스위치는 꺼져 있다

  Scenario: 준비가 안 됐으면 켜기가 실패하고 공유기는 그대로다
    Given 공유기 DNS 리다이렉트가 꺼져 있다
    And 통합이 설정되어 있다
    When 관리자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 켜려 하면
    Then "ServiceValidationError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다
    And 가전 "20:3D:BD:DD:25:CB" 의 스위치는 꺼져 있다

  Scenario: 관리자가 아니면 스위치를 켤 수 없다
    Given 통합이 설정되어 있다
    When 관리자가 아닌 사용자가 가전 "20:3D:BD:DD:25:CB" 의 스위치를 켜려 하면
    Then "Unauthorized" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 공유기에 새 가전이 나타나면 스위치가 새로 생긴다
    Given 통합이 설정되어 있다
    When 공유기에 다음 기기가 새로 연결된다
      | mac               | ip           | name                  |
      | 14:7F:67:FC:89:56 | 192.168.0.20 | LG_Smart_KimChi2_open |
    And 상태를 새로 읽는다
    Then 로컬 제어 스위치는 "14:7F:67:FC:89:56, 20:3D:BD:DD:25:CB, 4C:BA:D7:3F:B9:52" 에만 있다

  Scenario: 공유기를 읽지 못하면 스위치는 사용할 수 없음으로 바뀐다
    Given 통합이 설정되어 있다
    When 공유기가 설정 조회에 실패하는 상태에서 상태를 새로 읽는다
    Then 가전 "20:3D:BD:DD:25:CB" 의 스위치는 사용할 수 없다

  Scenario: 설정할 때 비밀번호가 맞지 않으면 재인증 흐름이 시작된다
    Given 통합에 저장된 비밀번호가 공유기의 것과 다르다
    And 통합이 설정되어 있다
    Then 항목은 설정 오류 상태다
    And 재인증 흐름이 시작되어 있다

  Scenario: DNS 포트가 이미 사용 중이면 항목은 재시도 상태가 된다
    Given 응답기가 쓸 포트를 다른 프로그램이 이미 쓰고 있다
    And 통합이 설정되어 있다
    Then 항목은 재시도 상태다

  Scenario: 항목을 제거하면 응답기가 멈춘다
    Given 통합이 설정되어 있다
    When 항목을 제거한다
    Then 응답기는 멈춰 있다

  Scenario: 응답기가 본 질의 출발지가 진단 센서에 나타난다
    Given 통합이 설정되어 있다
    When 가전이 LG 이름을 물어본다
    And 상태를 새로 읽는다
    Then 질의 출발지 센서는 1개를 보이고 "127.0.0.1" 이 포함된다
    And 질의 출발지 센서의 최근 이름에 "common.lgthinq.com" 이 있다
