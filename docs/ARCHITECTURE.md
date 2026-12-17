# 수집·평가·일지의 데이터 흐름

[현재 실행판과 검증 상태](HANDOFF.md) · [Claude 수집 지침](CLAUDE.md) · [Gemini 평가 지침](GEMINI.md) · [통합 소스](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal)

게임은 Windows Steam 문명 VI 몰려드는 폭풍 싱글플레이를 기준으로 합니다. 읽기 전용 Lua 모드 세 개가 Lua.log에 JSON을 한 줄씩 출력합니다. Python 실행기는 각 줄의 접두어를 보고 수집·평가와 행동 일지를 분리합니다.

## 데이터 계약

| 모드와 접두어 | 내용 | 처리 경로 |
|---|---|---|
| Collector · `VIC666\|` | v1의 v, kind=turn_start, turn, cities | collector.py가 구간과 턴별로 turns에 저장하고 다른 값은 conflicts로 분리 |
| Scout · `VIC666S\|` | v1의 턴, 시야·탐험 수, 접촉, 공사 현장과 v2의 lands, points, hint | scout.py가 검증한 표본을 scout에 저장. 같은 턴에도 변화가 있으면 별도 표본 |
| Scout · `VIC666C03\|` | work, tip, point, pantheon, pantheon_chosen 및 진단 | observation_events에 관측을 저장하고 마을 상태는 hut_state에도 반영 |
| Journal · `VIC666J\|` | v, turn, my_turn, kind와 행동별 공개 필드 | journal.py가 같은 구간의 DB를 읽어 한국어 일지를 생성. 일지 자체는 추천의 독립 검증에 사용 |

```text
VIC666|{"v":1,"kind":"turn_start","turn":12,"cities":2}
VIC666J|{"v":1,"turn":12,"my_turn":true,"kind":"tech_boost","name":"관개"}
```

두 줄은 합성 예시입니다. 유레카가 발생해도 완료 이벤트가 없으면 완료로 처리하지 않습니다. 같은 턴의 발생 순서와 내 턴 여부를 보존합니다.

## 구간과 시야

- 새 로드나 로그 교체 시 구간을 분리합니다. 같은 턴 번호라도 다른 구간의 도시·조우·주둔지·공사 관측을 합치지 않습니다. DB를 재생할 때는 구간 ID와 해당 시점까지의 표본 순서를 함께 봅니다.
- 공식 조우, 직접 시야, 탐험한 안개 칸의 공개 툴팁, 마지막으로 본 기억을 구분합니다. 미탐험 칸과 상대의 비공개 상태는 조회하지 않습니다. 이전 칸의 툴팁이 남으면 제외합니다.
- `src/site_tracker.py`는 좌표·종류·이름과 소유자를 확인합니다. 소유자가 바뀌면 이전 기록을 제외하고, 건설 중 예상 과학을 완공 뒤 실제 산출량으로 승계하지 않습니다.
- `src/c03_adapter.py`가 관측을 평가 입력으로 바꾸고 `src/evaluator.py`가 후보를 비교합니다. 한 위치의 반복 관측은 중복 가산하지 않습니다. 거리나 소유자가 불확실하면 근거 없는 점수를 만들지 않습니다.

## 실기 대조와 보관

도시 건설·획득은 다음 턴 도시 수 순증, 마을 보상은 같은 턴·좌표의 gone, 첫 조우는 상대 번호의 최초 접촉 턴, 종교관은 같은 턴의 선택 번호와 대조합니다. 나머지 일지 항목은 별도 확인 대상입니다. 시점 차이나 자료 부재를 자동으로 성공 처리하지 않습니다.

`%USERPROFILE%\.vic666`에 turns.db와 구간별 journal 파일을 둡니다. 감시창의 Ctrl+C 또는 메뉴 7번이 전체 구간을 turns_dump.txt에 저장합니다. 6번은 원본 로그에서 일지를 다시 만듭니다. 개인 파일과 게임 원본은 Git·배포 ZIP에 포함하지 않습니다.

[설계 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/18b83e6b6cee603379e237aaf2b533d58a47c1f2/docs/ARCHITECTURE.md) · [제출 보고서](submissions/README.md)
