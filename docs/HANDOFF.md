# 진행 상황과 인수인계

**[T07.4 Windows 시험판](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/dist/T07.4/vic666idle-T07.4-Windows.zip?raw=true)** · [실행 순서](../README.md) · [검증 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.4.md)

## 통합 상태

[통합 코드](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal)에 [Claude C07.4](https://github.com/lywjkl2-rgb/vic666idle/commit/5a1b2925fc1fd9cde4fc06103bc3e0097e49e112)와 [Gemini G09 설계](https://github.com/lywjkl2-rgb/vic666idle/commit/6db8b0e2b6e5bb60eb39e33c20bb38428cb2539e)를 반영했습니다. G09의 예시를 Python으로 구현한 범위와 실기 차이는 [통합 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.4.md)에 정리했습니다.

[전체 구조](ARCHITECTURE.md) · [Claude 지침](CLAUDE.md) · [Gemini 지침](GEMINI.md)

- T07.3 실기 14~27턴의 DB 무결성 정상, 턴 14개, 정찰 82개, 충돌 0건입니다. 일지 172건 중 형식 거부 0건입니다.
- 14턴 종료 후 마을 보상은 15턴 같은 좌표에서 사라졌습니다. 턴 사이 사건만 다음 턴까지 허용해 자동 대조 8건 모두 일치했습니다.
- 19턴 모헨조다로 종주국과 25턴 과두제는 역사적 순간 알림에 남았습니다. 사절 수, 타일 구매액, 빅토르의 배치 도시, 재해 산출 변화량은 이 구간에서 확정할 수 없습니다.

## 다음 Windows 실기

- [ ] 게임을 종료하고 새 ZIP의 5번으로 설치한 뒤 C07.4 빌드, missing event, Journal error를 확인합니다.
- [ ] 사절 증감, 종주국 획득·상실, 정부와 정책 변경을 실제 화면과 대조합니다.
- [ ] 총독 임명·배치·부임 완료, 타일 자연 확장과 골드 구매, 경험치 획득·진급 가능·진급 선택을 구분합니다.
- [ ] 처음부터 플레이해 수도 좌표를 확보하고 안개 주둔지의 거리와 직접 시야 복귀 후 순위를 비교합니다.
- [ ] Ctrl+C 후 일지와 덤프 생성을 확인합니다.

## 담당과 자료 관리

Claude는 Lua 수집과 이벤트 확인, Gemini는 전략 평가와 사례 검산, ChatGPT/Codex는 실행기·어댑터·통합 시험을 맡습니다. 토큰 소진 시 [통합 브랜치의 임시 위임 규칙](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/AGENTS.md)을 따릅니다.

덤프에는 과거 구간도 들어 있습니다. 분석할 때 해당 구간 ID를 먼저 확인하고, 원본 로그·DB·덤프·일지·세이브는 공개 저장소에 넣지 않습니다. [제출 규칙](submissions/README.md)에 따라 결과와 미확인 항목을 구분합니다.

## 이전 기록

[초기 작업과 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/1f2a0d352348ffee360adf2d2cdab35087a17101/docs/HANDOFF.md) · [T01~T07.1 통합 이력과 이전 체크리스트](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/docs/HANDOFF.md) · [이전 실행기별 안내](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/README.md)

[T07.1 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/48ac0f0066c42767664dd5137df0326f0770e704/docs/HANDOFF.md)

[T07.2 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/18b83e6b6cee603379e237aaf2b533d58a47c1f2/docs/HANDOFF.md)

[T07.3 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/9a4ab5c/docs/HANDOFF.md)
