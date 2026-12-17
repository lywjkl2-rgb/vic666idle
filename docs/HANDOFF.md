# 진행 상황과 인수인계

**[T07.3 Windows 시험판](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/dist/T07.3/vic666idle-T07.3-Windows.zip?raw=true)** · [실행 순서](../README.md) · [검증 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.3.md)

## 통합 상태

실행 코드는 [t07-journal](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal)에 있습니다. [Claude C07.3](https://github.com/lywjkl2-rgb/vic666idle/commit/6be6164ec0991e865a5f59e69438a36dbc26e914)을 병합하고 [Gemini G08](https://github.com/lywjkl2-rgb/vic666idle/commit/84da6a218a666cb4816a791018408135b25fcb62) 설계를 Python 실행기에 연결했습니다.

[전체 구조](ARCHITECTURE.md) · [Claude 지침](CLAUDE.md) · [Gemini 지침](GEMINI.md)

- T07.2 실기 14~24턴의 DB 무결성 정상, 턴 11개, 정찰 64개, 충돌 0건입니다. 일지 79줄을 읽었고 대조 8건이 일치했습니다. 정책 교체는 18턴 종료 시점에 확인됐습니다.
- 친선 선포는 메모 22턴과 달리 로그에 21턴으로 기록됐습니다. 연구원 진급은 22턴입니다. 23턴 세 번째 도시 건설은 24턴 도시 수 증가와 맞았습니다.
- 범람, 호위 대형, 정찰병 진급 가능 시점은 이전 일지로 확인할 수 없습니다. 경험치 증가량과 진급 가능 상태, 실제 진급을 구분합니다.
- 16턴 안개 주둔지 관측과 19턴 직접 시야 복귀를 확인했습니다. 이전 턴에 미래 거리나 도시 좌표를 사용하지 않습니다.

## 다음 Windows 실기

- [ ] 게임 종료 후 새 ZIP에서 5번으로 설치하고 감시창의 C07.3 빌드와 이벤트 미지원 메시지를 확인합니다.
- [ ] 범람·폭풍이 발생하면 내 알림과 무작위 사건의 턴을 화면과 대조합니다. 중복 알림이나 공개되지 않은 사건이 표시되는지 확인합니다.
- [ ] 같은 유닛 번호로 진급 가능과 진급 선택을 비교합니다. 호위 대형은 별도 메모합니다.
- [ ] 친선 보정이 해당 상대에게만 적용되는지, 기마 위협이 교전 턴과 이후 두 턴에만 반영되는지 확인합니다.
- [ ] Ctrl+C 후 일지와 전체 구간 덤프의 갱신을 확인합니다. 발생하지 않은 사건은 미실행으로 남깁니다.

## 담당과 자료 관리

Claude는 Lua 수집과 이벤트 확인, Gemini는 전략 평가와 사례 검산, ChatGPT/Codex는 실행기·어댑터·통합 시험을 맡습니다. 토큰 소진 시 [통합 브랜치의 임시 위임 규칙](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/AGENTS.md)을 따릅니다.

덤프에는 과거 구간도 들어 있습니다. 분석할 때 해당 구간 ID를 먼저 확인하고, 원본 로그·DB·덤프·일지·세이브는 공개 저장소에 넣지 않습니다. [제출 규칙](submissions/README.md)에 따라 결과와 미확인 항목을 구분합니다.

## 이전 기록

[초기 작업과 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/1f2a0d352348ffee360adf2d2cdab35087a17101/docs/HANDOFF.md) · [T01~T07.1 통합 이력과 이전 체크리스트](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/docs/HANDOFF.md) · [이전 실행기별 안내](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/README.md)

[T07.1 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/48ac0f0066c42767664dd5137df0326f0770e704/docs/HANDOFF.md)

[T07.2 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/18b83e6b6cee603379e237aaf2b533d58a47c1f2/docs/HANDOFF.md)
