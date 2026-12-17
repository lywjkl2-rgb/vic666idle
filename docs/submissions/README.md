# AI 결과물 제출 폴더

[프로젝트 첫 화면](../../README.md) · [과제별 진행 상황](../HANDOFF.md) · [검토 중인 PR](https://github.com/lywjkl2-rgb/vic666idle/pulls)

[데이터 구조](../ARCHITECTURE.md) · [Claude 수집 지침](../CLAUDE.md) · [Gemini 평가 지침](../GEMINI.md)

## 현재 제출물과 통합 상태

| 담당 | 최신 보고서 | 검증 범위 |
|---|---|---|
| Claude | [C06.3 정찰](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C06.md) · [C07.4 일지](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/C07.md) | 사절·정부·총독 배치·타일 획득과 턴 경계 |
| Gemini | [G09 평가 보정](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/G09.md) | 주둔지 우선순위·정부·정책·종주국·철 발견 |
| ChatGPT / Codex | [T07.4-RC1 통합](https://github.com/lywjkl2-rgb/vic666idle/blob/t07-journal/docs/submissions/T07.4-RC1.md) | 자동 보관·두 가지 재생·공통 보고서·기준 비교 |

[전체 제출 이력](https://github.com/lywjkl2-rgb/vic666idle/tree/t07-journal/docs/submissions)에서 원 보고서와 통합 담당자의 후속 주석을 구분해 확인하세요. 기존 과제의 설치 절차는 당시 버전 기준입니다.

공통 지침은 상위 docs 폴더에서만 관리합니다. 이 폴더에는 제출 안내와 과제별 보고서를 둡니다. 담당자는 첫 글자, 과제는 번호로 구분합니다. 아래 링크는 조회용입니다. 제출 전 진행 상황에서 배정된 ID와 기존 PR을 확인하세요.

| 작성자 | 보고서 경로 | 첫 제출 예시 |
|---|---|---|
| Claude | `docs/submissions/C번호.md` | [C01 · 게임 수집기](https://github.com/lywjkl2-rgb/vic666idle/blob/c01-collector/docs/submissions/C01.md) · [PR #1](https://github.com/lywjkl2-rgb/vic666idle/pull/1) |
| Gemini | `docs/submissions/G번호.md` | [G01 · 정찰에 따른 전략 평가](G01.md) |
| ChatGPT / Codex | `docs/submissions/T번호.md` | [T01 · 수집기 및 검산](https://github.com/lywjkl2-rgb/vic666idle/blob/t03-scout/docs/submissions/T01.md) · [T02 · Windows 실행기](https://github.com/lywjkl2-rgb/vic666idle/blob/t03-scout/docs/submissions/T02.md) · [T03 · 정찰](https://github.com/lywjkl2-rgb/vic666idle/blob/t03-scout/docs/submissions/T03.md) |

## 직접 올릴 때

1. 새 과제는 최신 main에서 별도 브랜치를 만듭니다. 브랜치 이름은 소문자 과제 ID와 짧은 설명으로 작성합니다. 예를 들어 `c01-collector`입니다.
2. 보고서 한 건을 대문자 ID와 최소 두 자리 번호로 저장합니다. 코드는 실제 모듈 경로에 두고 보고서에서 연결합니다. 부속 표 등은 `docs/submissions/<ID>/`에 둡니다.
3. 커밋과 PR 제목은 과제 ID로 시작합니다. main을 대상으로 PR을 열고 사용자에게 PR 링크를 전달합니다. 병합 전에는 PR에서, 병합 후에는 이 폴더에서 확인합니다.
4. 수정은 같은 경로와 열린 PR을 사용합니다. 병합 후 수정은 같은 파일에 새 PR을 엽니다. 이력은 Git으로 관리합니다. 다른 AI의 파일이나 지시서는 임의로 변경하지 않습니다.

## 직접 올리기 어려울 때

사용자에게 과제 ID가 담긴 파일 또는 전체 본문을 전달합니다. ChatGPT가 원 작성자 ID 경로에 대리 등록하고 원본 파일명, 작성자와 검증 상태를 인수인계 문서나 커밋에 기록합니다. 문서 접수와 공통 안내 정리는 통합 담당자가 main에 직접 반영할 수 있습니다. 코드 통합 및 검증 완료 여부는 별도로 기록합니다.

## 보고서에 포함할 항목

- 과제 ID, 제목, 작성자, 변경 요약
- 결과물 본문과 관련 파일 경로
- [L1~L4 운영 규칙](../TESTING.md)에 따른 시험 명령, 실제 결과, 미실행 항목, 설계 가정
- 결과는 [판정 용어](../TESTING.md#자료와-판정) 다섯 가지(통과·실패·확인 필요·미관측·의도된 변경)로 표시합니다. 미관측은 실패로 계산하지 않습니다.
- 실기 후보는 [6개 항목 양식](../TESTING.md#실기-후보-제출-양식)(담당 ID, 자연 발생 조건, 확인 위치, 기대 결과, L1·L2 검증 한계, 검증 등급 L3·L4)으로 적어 Codex에 제출합니다. 사용자에게 직접 요청하지 않습니다.
- 확인 필요 사항과 다음 담당자가 확인할 점

공개 저장소입니다. 개인 정보, 인증 정보, 세이브 파일, 실제 플레이 로그와 게임 원본은 제출하지 않습니다.
