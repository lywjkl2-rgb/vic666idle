# 진행 상황과 인수인계

**[T07.2 Windows 시험판](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/dist/T07.2/vic666idle-T07.2-Windows.zip?raw=true)** · [실행 순서](../README.md) · [검증 보고서](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.2.md)

## 통합 상태

실행 코드는 `t07-journal`에 있습니다. [Claude 556adfe](https://github.com/lywjkl2-rgb/vic666idle/commit/556adfe596a7e67bc3f1f592a0113aad3de5c441)와 [Gemini e7bccc6](https://github.com/lywjkl2-rgb/vic666idle/commit/e7bccc65b2fb9049f3fe98ebc6516ddc543fa70b)를 확인했습니다. Claude 변경을 병합하고 Gemini의 설계를 Python에 구현했습니다.

- **실기 자료 재생**에서 C07.1 일지 55줄, 대조 5건 일치, 형식 거부 0건입니다. 시설·정책·영감 등은 이 대조 범위 밖입니다. 17턴의 주둔지 툴팁 누락 원인은 아직 확인되지 않았습니다.
- **G07 재검산**에서 캠퍼스가 22턴에도 보였고 17턴의 과학은 완공 전 예상치였습니다. 23턴 지구 합계는 궁수 +4.94, 문자 +4.37, 개척자 +2.46입니다. 24턴 직접 관측한 주둔지의 대응 점수는 1.05입니다.
- **제한**이 있습니다. 환대 선택 자체는 기록하지 않습니다. 교전 압박은 상대가 야만인임이 독립적으로 확인된 입력에서만 계산합니다. 안개 관측만으로 거리를 알 수 없으면 점수를 보류합니다.

## 다음 Windows 실기

- [ ] 게임을 종료한 상태에서 5번으로 설치합니다. 세 모드를 켜고 `VIC666 Journal build C07.2`와 `missing event` 유무를 확인합니다.
- [ ] 내 농장·광산 건설과 정책 교체를 확인합니다. 정책 이벤트가 없으면 턴 종료·시작 비교로 기록되는지 봅니다.
- [ ] 정치 철학 영감과 청동 기술 유레카를 완료 이벤트와 구분합니다. 생산 완료 한 건이 중복되지 않는지 봅니다.
- [ ] 탐험한 안개 주둔지에 커서를 올리고 `seen camp` 또는 `fog_point_miss`가 남는지 확인합니다. 직접 시야 복귀와 소멸 후 점수도 대조합니다.
- [ ] Ctrl+C 종료 후 개인 폴더의 일지와 덤프 갱신을 확인합니다. 재내보내기는 7번입니다. 발생하지 않은 사건은 미실행으로 표시합니다.

## 담당과 자료 관리

Claude는 Lua 수집과 이벤트 확인, Gemini는 전략 평가와 사례 검산, ChatGPT/Codex는 실행기·어댑터·통합 시험을 맡습니다. 토큰 소진 시 [통합 브랜치의 임시 위임 규칙](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/AGENTS.md)을 따릅니다.

덤프에는 과거 구간도 들어 있습니다. 분석할 때 해당 구간 ID를 먼저 확인하고, 원본 로그·DB·덤프·일지·세이브는 공개 저장소에 넣지 않습니다. [제출 규칙](submissions/README.md)에 따라 결과와 미확인 항목을 구분합니다.

## 이전 기록

[초기 작업과 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/blob/1f2a0d352348ffee360adf2d2cdab35087a17101/docs/HANDOFF.md) · [T01~T07.1 통합 이력과 이전 체크리스트](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/docs/HANDOFF.md) · [이전 실행기별 안내](https://github.com/lywjkl2-rgb/vic666idle/blob/1164191917b234410982bfa5aec0d779b4612716/README.md)

[T07.1 배포 당시 인수인계](https://github.com/lywjkl2-rgb/vic666idle/blob/48ac0f0066c42767664dd5137df0326f0770e704/docs/HANDOFF.md)
