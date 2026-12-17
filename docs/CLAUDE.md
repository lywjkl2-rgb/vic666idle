# Claude · 읽기 전용 수집과 실기 대조

[인수인계](HANDOFF.md) · [데이터 계약](ARCHITECTURE.md) · [정찰 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C06.md) · [일지 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C07.md)

Collector는 내 턴 시작과 도시 수, Scout는 접촉·정찰·공개 툴팁, Journal은 내 행동과 내가 확인한 알림을 맡습니다. Journal이 Scout의 판단을 재사용하면 누락을 발견할 수 없으므로 이벤트 처리와 상태를 독립적으로 유지합니다.

## T07.2 실기에서 확인된 범위

| 턴 | 관측 결과 | 재시험 기준 |
|---|---|---|
| 14~16 | 전사 공격, 농장, 관개 유레카, 난마돌 조우, 정치 철학 영감 | 유레카와 연구 완료를 분리하고 같은 턴의 근접 사건만으로 원인을 확정하지 않음 |
| 18 | 규율·도시 계획이 턴 종료 비교로 검출됨. 전사 함성과 핑갈라 감정사 기록 | 포스강 범람은 기존 일지에 없음. 공개 알림과 재난 이벤트를 구분 |
| 20 | 마을 보상과 궁술 유레카 확인 | 호위 대형, 경험치 획득, 진급 가능 여부를 각각 구분 |
| 21~23 | 친선 선포는 로그 21턴, 메모 22턴. 연구원은 22턴, 세 번째 도시 건설은 23턴 | 외교 상태가 바뀐 턴과 화면에서 확인한 턴을 별도로 비교 |

## C07.3 · T07.3 연동과 다음 확인

[제출 커밋](https://github.com/lywjkl2-rgb/vic666idle/commit/6be6164ec0991e865a5f59e69438a36dbc26e914)의 추가 항목은 notification, random_event, promotion_ready입니다. 새 로그에서 VIC666 Journal build C07.3과 missing event를 먼저 확인합니다. 공개 알림만 사용하며 재난의 IsRevealed 판정이 실제 화면의 공개 범위와 같은지 확인합니다. 이 판정은 현재 시야와 다릅니다.

- 내 알림만 기록하고 반복 알림을 제거합니다. 재난 위치는 플레이어에게 공개된 범위인지 확인합니다. 범람 알림과 재난 콜백이 함께 와도 두 사건으로 단정하지 않습니다.
- 진급 가능 상태, 실제 진급 선택, 경험치 증가량은 별개입니다. 유닛 번호로 같은 종류의 전사를 구분하고, 진급 후 다시 가능해질 때 한 번만 기록되는지 검사합니다.
- 호위 대형은 전용 공개 이벤트가 확인되지 않았습니다. 같은 칸의 두 유닛이나 동시 이동으로 호위 상태를 추정하지 않습니다.
- Lua 5.1 모의 시험, 기존 로그 재생, Windows 실제 플레이를 구분해 [제출 폴더](submissions/README.md)에 기록합니다. 버전·변경 파일·이벤트 인자 근거와 미확인 항목을 포함합니다.

[최초 C01 지시서](https://github.com/lywjkl2-rgb/vic666idle/blob/18b83e6b6cee603379e237aaf2b533d58a47c1f2/docs/CLAUDE.md)
