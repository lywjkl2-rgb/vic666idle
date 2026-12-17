# 진행 상황과 인수인계

**[T07.4-RC1 Windows 시험판](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/dist/T07.4-RC1/vic666idle-T07.4-RC1-Windows.zip?raw=true)** · [실행 순서](../README.md) · [검증 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.4-RC1.md)

## 실기테스트 개선 과정 단축

T07.4-RC1은 앞서 배포한 C07.4와 G09를 유지하고 실행기·검증 절차를 변경했습니다. [공통 규칙](TESTING.md)과 [담당별 프롬프트](PROMPTS.md)를 사용합니다. 기존 T07.4의 5번 설치는 **4번**, 6번 일지 재생성은 **10번**으로 이동했습니다. 평소에는 2번으로 시작해 Ctrl+C로 마칩니다.

- L1 Python 110건과 C07 Lua 모의 62건 통과. L2 과거 로그 4개에서 일지 347건과 자동 대조 28건을 확인했습니다. 구형 두 DB는 point 저장 방식 차이만 확인 필요로 남겼습니다.
- 다음 제출부터 Claude는 모의 이벤트, Gemini는 합성 기대값, Codex는 재생·비교·요청 취합을 담당합니다. 아래 목록은 RC에서 자연 발생 시 확인할 후보입니다. 각 항목을 위해 다시 플레이할 필요가 없습니다.

## 통합 상태

[통합 코드](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal)에 [Claude C07.4](https://github.com/lywjkl2-rgb/vic666idle/commit/5a1b2925fc1fd9cde4fc06103bc3e0097e49e112)와 [Gemini G09 설계](https://github.com/lywjkl2-rgb/vic666idle/commit/6db8b0e2b6e5bb60eb39e33c20bb38428cb2539e)를 반영했습니다. G09의 예시를 Python으로 구현한 범위와 실기 차이는 [통합 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.4-RC1.md)에 정리했습니다.

[전체 구조](ARCHITECTURE.md) · [Claude 지침](CLAUDE.md) · [Gemini 지침](GEMINI.md)

- T07.3 실기 14~27턴의 DB 무결성 정상, 턴 14개, 정찰 82개, 충돌 0건입니다. 일지 172건 중 형식 거부 0건입니다.
- 14턴 종료 후 마을 보상은 15턴 같은 좌표에서 사라졌습니다. 턴 사이 사건만 다음 턴까지 허용해 자동 대조 8건이 모두 통과했습니다.
- 19턴 모헨조다로 종주국과 25턴 과두제는 역사적 순간 알림에 남았습니다. 사절 수, 타일 구매액, 빅토르의 배치 도시, 재해 산출 변화량은 이 구간에서 확정할 수 없습니다.

## 다음 Windows 실기 후보

[실기 후보 제출 양식](TESTING.md#실기-후보-제출-양식)에 따라 자유 플레이 중 해당 상황이 생길 때만 확인합니다. [판정 용어](../AGENTS.md#판정-용어)에서 미관측은 실패로 세지 않으며, 그 항목만을 위해 플레이를 반복하지 않습니다.

| 담당 ID | 자연 발생 조건 | 확인 위치 | 기대 결과 | L1·L2 검증 한계 | 검증 등급 |
|---|---|---|---|---|---|
| T07.4 | 4번으로 갱신하고 게임을 불러오면 | 감시창·Lua.log | C07.4 빌드가 표시되고 missing event와 Journal error가 없음 | Windows의 이벤트 지원 여부는 모의 환경에서 확인 불가 | L3 |
| C07 | 사절 수나 종주국 지위가 바뀌면 | 일지·도시국가 화면 | 사절 증감과 종주국 획득·상실이 화면과 일치 | 이전 일지에 사절 수가 없음 | L3 |
| C07 | 정부나 정책을 바꾸면 | 일지·정부 화면 | 변경한 정부와 슬롯별 정책이 중복 없이 기록됨 | 실제 변경 순서와 화면 비교 필요 | L3 |
| C07 | 총독을 임명·배치하거나 부임이 끝나면 | 일지·총독 화면 | 임명과 배치가 구분되고 배치 도시와 부임 상태가 맞음 | 이전 기록에 배치 도시가 없음 | L3 |
| C07 | 국경 확장이나 골드 구매로 타일을 얻으면 | 일지·도시 화면 | 획득 도시와 국고 변화가 기록되고 골드 감소만으로 구매를 확정하지 않음 | 다른 지출이 섞일 수 있음 | L3 |
| C07 | 유닛이 경험치를 얻거나 진급하면 | 일지·유닛 화면 | 같은 유닛의 경험치 획득, 진급 가능 시점과 실제 진급을 구분할 수 있음 | 기존 알림만으로 진급 버튼 활성 시점 확인 불가 | L3 |
| G09 | 수도 위치를 아는 게임에서 안개 속 주둔지가 다시 보이면 | 감시창·지도 | 도시 거리와 직접 관측 후 대응 순위가 현재 지도에 부합함 | 중간 로드 기록에 수도 좌표가 없음 | L3 |
| T07.4 | 새 일지 이벤트가 기록된 감시창을 Ctrl+C로 종료하면 | 감시창·개인 보관 폴더 | 일지·덤프·보관 기록·공통 보고서가 생성됨 | Windows 콘솔 종료와 파일 잠금은 실환경 확인 필요 | L3 |

공통 보고서와 화면 차이 메모는 제공되면 먼저 검토합니다. 없어도 독립 작업을 계속합니다. Codex가 L2 최종 검증과 요청 취합을 맡고, L4는 필요성과 근거가 있을 때만 별도로 제안합니다.

## 담당과 자료 관리

Claude는 Lua 수집과 이벤트 확인, Gemini는 전략 평가와 사례 검산, ChatGPT/Codex는 실행기·어댑터·통합 시험을 맡습니다. 토큰 소진 시 [통합 브랜치의 임시 위임 규칙](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/AGENTS.md)을 따릅니다.

덤프에는 과거 구간도 들어 있습니다. 분석할 때 해당 구간 ID를 먼저 확인하고, 원본 로그·DB·덤프·일지·세이브는 공개 저장소에 넣지 않습니다. [제출 규칙](submissions/README.md)에 따라 검증 결과와 확인 필요 항목을 구분합니다.

## 이전 기록

[초기 작업과 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/1f2a0d352348ffee360adf2d2cdab35087a17101/docs/HANDOFF.md) · [T01~T07.1 통합 이력과 이전 체크리스트](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/docs/HANDOFF.md) · [이전 실행기별 안내](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/README.md)

[T07.1 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/48ac0f0066c42767664dd5137df0326f0770e704/docs/HANDOFF.md)

[T07.2 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/18b83e6b6cee603379e237aaf2b533d58a47c1f2/docs/HANDOFF.md)

[T07.3 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/9a4ab5c/docs/HANDOFF.md)
