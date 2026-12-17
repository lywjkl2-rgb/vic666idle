# 진행 상황과 인수인계

**현재 기준은 [T07.1 Windows 시험판](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/dist/T07.1/vic666idle-T07.1-Windows.zip?raw=true)입니다.** 다음 단계는 Windows에서 새 게임을 시작해 C07.1의 한글 출력과 Ctrl+C 자동 덤프를 확인하는 것입니다.

[실행 순서](../README.md) · [통합 브랜치](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal) · [검증 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.1.md)

## 이어서 작업할 기준

`main`은 문서 중심이며 실행 코드는 `t07-journal`에 있습니다. Claude의 [C07.1·C06.2 변경](https://github.com/lywjkl2-rgb/vic666idle/commit/80754893f14d16c3a51300cd52ac56b7e5189f8a)은 이미 통합했습니다. 배포 소스는 `ba27db8`, ZIP은 [1164191](https://github.com/lywjkl2-rgb/vic666idle/commit/1164191917b234410982bfa5aec0d779b4612716)입니다. 기존 C07·C06 브랜치를 다시 병합할 필요가 없습니다.

| 구성 | 반영한 내용 | 남은 확인 |
|---|---|---|
| [C07.1 일지](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C07.md) | 한글 UTF-8 출력 수정, 기존 로그 복원, 처치 유닛과 보상 기록 보완 | 지구 진행률 인자, 보상 종류, 처치 직전 유닛 이름 |
| [C06.2 정찰](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C06.md) | 탐험한 안개 칸의 공개 툴팁에서 부족 마을·주둔지를 기록 | 시야 복귀 후 실제 상태와 대조 |
| [G06.1 평가](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/G06.1.md) | 공사 완공과 안개 관측에 따른 평가 보정 | 완공 전후 추천 변화와 중복 가산 여부 |
| T07.1 실행기 | 5번 설치·갱신, 6번 일지 재생성, Ctrl+C 전체 SQL 덤프, 7번 재내보내기 | Windows에서 종료 후 파일 갱신 확인 |

**남은 통합 작업**은 안개 툴팁으로만 확인한 주둔지의 추천 반영입니다. C06.2는 `VIC666C03`의 `point`로 기록합니다. 현재 평가기의 `outposts`는 직접 시야에 있는 `VIC666S.points`만 사용합니다. 다음 작업에서는 관측 출처를 구분하고 재발견·소멸 때 중복 가산이나 오래된 추천이 생기지 않는지 검사합니다.

## 검증 근거

- **기존 실기 자료 재처리**에서 일지 41줄 중 한글 인코딩 때문에 거부된 28줄을 복원했습니다. 대조 대상은 도시 1건, 마을 3건, 조우 2건, 종교관 1건입니다. 일치 7건, 불일치·미확인·형식 거부 각 0건입니다. 나머지 줄에는 일지 시작과 자동 대조 범위 밖의 행동이 포함됩니다.
- **Linux 검증**에서 Python 55개와 평가 시험 28개, C07 모의 검사 43개, C03·T03.1·T03.2 모의 시험이 통과했습니다. 별도 감시 프로세스에 SIGINT를 보내 덤프 생성을 확인했고, 기존 DB 복사본의 덤프를 원본 SQLite 출력과 대조했습니다.
- **실기 미확인** 항목은 아래 체크리스트에 따라 새 로그에서 확인합니다. 기존 로그 복원 결과만으로 새 Lua 출력이나 Windows 콘솔 동작을 판정하지 않습니다.

## 다음 실기 체크리스트

- [ ] 이전 로그 복원이 필요하면 게임 실행 전에 6번을 사용합니다. 게임 종료 상태에서 5번으로 갱신하고 세 모드를 켭니다.
- [ ] 새 Lua.log에서 `VIC666 Journal build C07.1`을 확인합니다. 감시창의 구간 ID와 일지 파일명이 일치하는지 봅니다.
- [ ] 도시 건설 후 다음 턴까지 진행합니다. 마을 보상, 첫 조우, 종교관 창시가 발생하면 해당 턴의 판정과 한글 이름을 비교합니다. 발생하지 않은 항목은 미실행으로 남깁니다.
- [ ] 가능하면 지구 배치·전투 처치와 안개 칸의 마을·주둔지 툴팁을 확인합니다. 마우스를 올린 턴과 의도만 짧게 메모합니다.
- [ ] 마지막 기록이 표시된 뒤 Ctrl+C를 한 번 누릅니다. 저장 완료 문구, `turns_dump.txt` 수정 시각, 일지의 거부 건수를 확인합니다. 자동 저장이 실패하면 증상을 기록한 뒤 7번으로 재시도합니다.

## 담당과 자료 관리

Claude는 Lua 수집과 이벤트 확인, Gemini는 전략 평가와 사례 검산, ChatGPT/Codex는 실행기·어댑터·통합 시험을 맡습니다. 토큰 소진 시 [통합 브랜치의 임시 위임 규칙](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/AGENTS.md)을 따릅니다.

덤프에는 과거 구간도 들어 있습니다. 분석할 때 해당 구간 ID를 먼저 확인하고, 원본 로그·DB·덤프·일지·세이브는 공개 저장소에 넣지 않습니다. [제출 규칙](submissions/README.md)에 따라 결과와 미확인 항목을 구분합니다.

## 이전 기록

[초기 작업과 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/1f2a0d352348ffee360adf2d2cdab35087a17101/docs/HANDOFF.md) · [T01~T07.1 통합 이력과 이전 체크리스트](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/docs/HANDOFF.md) · [이전 실행기별 안내](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/README.md)
