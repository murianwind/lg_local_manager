Feature: ipTIME DNS 리다이렉트 대상 기기 관리
  가전을 등록하거나 해제하는 일은 공유기의 "DNS 리다이렉트 적용 대상 기기" 목록을
  안전하게 바꾸는 일이다. 공유기 설정은 기기 목록 외에는 건드리지 않아야 한다.

  Background:
    Given 공유기가 "list" 모드이고 대상 기기가 없다

  Scenario: 기기를 등록하면 그 기기만 목록에 추가되고 나머지 설정은 유지된다
    When "20:3D:BD:DD:25:CB" 기기를 등록한다
    Then 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다
    And DNS 리다이렉트는 꺼져 있다
    And 서버 주소는 "192.168.0.51" 이다
    And 알 수 없는 추가 설정 필드가 그대로 남아 있다

  Scenario: 이미 등록된 기기를 다시 등록해도 변경 요청을 보내지 않는다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 기기를 등록한다
    Then 공유기에 변경 요청을 보내지 않았다
    And 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 소문자로 입력한 MAC도 대문자로 정규화해 저장한다
    When "20:3d:bd:dd:25:cb" 기기를 등록한다
    Then 대상 기기는 "20:3D:BD:DD:25:CB" 만 있다

  Scenario: 형식이 잘못된 MAC은 공유기에 보내기 전에 거부한다
    When "not-a-mac" 기기를 등록하려 하면
    Then "InvalidMacError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 기기를 해제하면 그 기기만 목록에서 빠진다
    Given 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    And 대상 기기에 "4C:BA:D7:3F:B9:52" 가 이미 있다
    When "20:3D:BD:DD:25:CB" 기기를 해제한다
    Then 대상 기기는 "4C:BA:D7:3F:B9:52" 만 있다

  Scenario: 목록에 없는 기기를 해제해도 변경 요청을 보내지 않는다
    When "20:3D:BD:DD:25:CB" 기기를 해제한다
    Then 공유기에 변경 요청을 보내지 않았다

  Scenario: 전체 적용 모드에서는 등록을 거부한다
    Given 공유기가 "all" 모드이고 대상 기기가 없다
    When "20:3D:BD:DD:25:CB" 기기를 등록하려 하면
    Then "UnsafeScopeError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 전체 적용 모드에서는 해제도 거부한다
    Given 공유기가 "all" 모드이고 대상 기기가 없다
    When "20:3D:BD:DD:25:CB" 기기를 해제하려 하면
    Then "UnsafeScopeError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 변경 직후 확인 조회에 실패하면 원래 설정으로 복구를 시도한다
    Given 공유기가 변경 직후의 확인 조회에 한 번 실패한다
    When "20:3D:BD:DD:25:CB" 기기를 등록하려 하면
    Then "RouterApiError" 오류가 난다
    And 마지막 변경 요청은 원래 설정(대상 기기 없음)을 되돌리는 것이다
    And 대상 기기가 없다

  Scenario: 설정을 읽지 못하면 변경하지 않는다
    Given 공유기가 설정 조회에 실패한다
    When "20:3D:BD:DD:25:CB" 기기를 등록하려 하면
    Then "RouterApiError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 대상 기기 목록의 형식이 이상하면 변경하지 않는다
    Given 공유기의 대상 기기 목록에 MAC이 없는 항목이 있다
    When "20:3D:BD:DD:25:CB" 기기를 등록하려 하면
    Then "RouterApiError" 오류가 난다
    And 공유기에 변경 요청을 보내지 않았다

  Scenario: 변경이 반영되지 않으면 오류를 알리고 원래 설정으로 복구를 시도한다
    Given 공유기가 변경 요청을 무시한다
    When "20:3D:BD:DD:25:CB" 기기를 등록하려 하면
    Then "VerificationError" 오류가 난다
    And 마지막 변경 요청은 원래 설정(대상 기기 없음)을 되돌리는 것이다

  Scenario: 등록과 해제는 목록이 실제로 바뀌었는지 알려준다
    When "20:3D:BD:DD:25:CB" 기기를 등록한다
    Then 결과는 "변경됨" 이다
    When "20:3D:BD:DD:25:CB" 기기를 등록한다
    Then 결과는 "변경 없음" 이다
    When "20:3D:BD:DD:25:CB" 기기를 해제한다
    Then 결과는 "변경됨" 이다
    When "20:3D:BD:DD:25:CB" 기기를 해제한다
    Then 결과는 "변경 없음" 이다

  Scenario: 리다이렉트 상태를 읽어서 알려준다
    Given DNS 리다이렉트가 켜져 있고 서버는 "192.168.0.51" 이다
    And 대상 기기에 "20:3D:BD:DD:25:CB" 가 이미 있다
    When 리다이렉트 상태를 조회한다
    Then 상태는 켜져 있다
    And 상태의 서버 주소는 "192.168.0.51" 이다
    And 상태의 모드는 "list" 이다
    And 상태의 대상 기기는 "20:3D:BD:DD:25:CB" 이다

  Scenario: 공유기가 알려주는 상위 DNS 주소도 상태에 담긴다
    When 리다이렉트 상태를 조회한다
    Then 상태의 공유기 DNS는 "210.220.163.82" 이다

  Scenario: 공유기가 상위 DNS를 알려주지 않으면 비어 있는 것으로 둔다
    Given 공유기가 상위 DNS 주소를 알려주지 않는다
    When 리다이렉트 상태를 조회한다
    Then 상태의 공유기 DNS는 없다

  Scenario: 리다이렉트 상태 조회는 공유기 설정을 바꾸지 않는다
    When 리다이렉트 상태를 조회한다
    Then 공유기에 변경 요청을 보내지 않았다

  Scenario: 상태에 필요한 항목이 빠져 있으면 오류로 알린다
    Given 공유기의 리다이렉트 설정에 켜짐 여부가 없다
    When 리다이렉트 상태 조회를 시도하면
    Then "RouterApiError" 오류가 난다

  Scenario: LG 기기 후보만 보여준다
    Given 공유기에 다음 기기들이 연결되어 있다
      | mac               | ip           | name                   |
      | 20:3D:BD:DD:25:CB | 192.168.0.2  | LGE_AC2_open           |
      | 4C:BA:D7:3F:B9:52 | 192.168.0.8  | LG_Smart_Laundry2_open |
      | B0:2A:43:65:52:A8 | 192.168.0.9  | Google-Home-Mini       |
      | 00:1E:06:43:4D:1C | 192.168.0.51 | Home Assistant         |
    When LG 기기 후보를 조회한다
    Then 후보는 "LGE_AC2_open, LG_Smart_Laundry2_open" 이다

  Scenario: 기기 목록 응답이 목록이 아니면 후보 조회를 거부한다
    Given 공유기가 기기 목록 대신 이상한 응답을 준다
    When LG 기기 후보 조회를 시도하면
    Then "RouterApiError" 오류가 난다

  Scenario: 쓸 수 없는 항목은 후보에서 제외한다
    Given 공유기에 다음 기기들이 연결되어 있다
      | mac               | ip          | name         |
      | 20:3D:BD:DD:25:CB | 192.168.0.2 | LGE_AC2_open |
    And 공유기 기기 목록에 정보가 없는 항목이 섞여 있다
    When LG 기기 후보를 조회한다
    Then 후보는 "LGE_AC2_open" 이다
