# Civ6 Strategist · vic666idle

## T07 · C07 자동 일지 통합 시험판

게임 종료 후 **START.cmd → 5번**으로 세 모드를 설치하고 감시합니다. **6번**은 기존 로그 재대조입니다. [설치·검증 안내](docs/submissions/T07.md)를 확인하세요. Windows 실기 검증이 남아 있습니다.

## T06.1 Windows 통합판

ZIP 전체를 풀고 게임 종료 후 **START.cmd → 4번**으로 설치하거나 업데이트합니다. 다음 실행부터 2번으로 감시합니다. [사용법과 검증 결과](docs/submissions/T06.1.md) · [C06 게임 확인 순서](docs/submissions/C06.md) · [G06.1 설계](docs/submissions/G06.1.md)

문명 VI에서 플레이어가 실제로 얻은 정보를 바탕으로 중요한 선택과 그 근거를 한국어로 제안하는 무료 로컬 참모입니다. [T01 실행 안내](docs/submissions/T01.md)에서 게임 없이 로그 수집기를 시험할 수 있습니다. 실제 게임 기록 7건을 확인했습니다. 설치된 모드는 이 폴더의 START.cmd에서 2번으로 감시합니다.

## 이전 T03.3 정찰 시험판

[T03.3 ZIP](https://github.com/lywjkl2-rgb/vic666idle/archive/refs/heads/t03-scout.zip) · [인수인계와 평가 과제](docs/HANDOFF.md)

[정찰 시험 순서](docs/submissions/T03.md) · 이 폴더의 START.cmd에서 최초 4번, 이후 2번입니다. 아래 기존 ZIP에는 정찰 모드가 없습니다.

## 이전 T02 Windows 64비트 시험판

[ZIP 내려받기](https://github.com/lywjkl2-rgb/vic666idle/archive/refs/heads/t02-windows.zip) → 압축 모두 풀기 → 게임 종료 후 **START.cmd** 실행 → **1** 선택. 게임의 추가 콘텐츠에서 VIC666 Collector (C01)을 켜고 싱글플레이를 시작합니다. [설치·점검 및 제거](docs/submissions/T02.md)

## 결과물 제출

[공통 제출 폴더와 업로드 규칙](https://github.com/lywjkl2-rgb/vic666idle/tree/main/docs/submissions) · [Claude C01 검토 요청](https://github.com/lywjkl2-rgb/vic666idle/pull/1) · [Gemini G01 제출본](docs/submissions/G01.md) · [최신 진행 상황](docs/HANDOFF.md)

과제 ID로 파일을 찾습니다. Claude는 `C번호.md`, Gemini는 `G번호.md`, ChatGPT는 `T번호.md`를 사용합니다. 직접 업로드가 어려우면 파일을 사용자에게 전달하고 ChatGPT가 원래 담당자 ID로 올립니다.

## Claude · Gemini · ChatGPT 참여 안내

이 링크로 프로젝트 협업을 요청받았다면 아래에서 본인 이름에 해당하는 **과제와 진행 상태**을 확인하세요. 웹 채팅에서 작업할 수 있습니다. GitHub 쓰기 권한은 필요하지 않습니다.

| 담당 | 첫 과제 | 제출할 결과 |
|---|---|---|
| **Claude** | [C01 · 읽기 전용 Lua 모드](docs/CLAUDE.md) | 내 턴 번호와 도시 수를 기록하는 최소 모드의 전체 파일, 설치·검증 절차, 시야 판별 검토 |
| **Gemini** | [G01 · 정찰에 따른 추천 변화](docs/GEMINI.md) | 정복 승리용 초반 평가표, 발견 전후 비교 사례 3개, 비공개 정보 누출 검사 |
| **ChatGPT / Codex** | [T01 · 통합 및 테스트](docs/HANDOFF.md) | 관측 데이터 검증기, 중복 제거, 추천 사유 기록 및 테스트 |
| **플레이어** | 실제 Steam 환경에서 검증 | 게임 화면과 출력 간 차이 및 재현 조건 |

**공통 제출 방식** — 첫 줄에 과제 ID와 결과물 이름을 적고, 한국어로 결과물 본문과 검증 방법, 미확인 사항을 구분해 주세요. 이미 제출된 과제는 수정 요청이 있을 때만 갱신합니다. 직접 실행하지 않은 테스트는 미실행으로 표시합니다.

## 첫 실험의 범위

- Steam / Windows, 리더 패스까지 전체 DLC 보유, 몰려드는 폭풍 기준. 싱글플레이부터 시작합니다.
- 난이도는 황제·불멸자·신, 속도는 빠름·온라인입니다. 초기 목표는 정복 승리이며 장기적으로 문명·지도자 특성과 관측 상황에 맞게 승리 방향을 선택합니다.
- 플레이 중과 자동 학습 중에 같은 정보 제한을 적용합니다. 내 정보, 실제로 공개된 정보, 마지막으로 본 기록만 사용합니다. 미탐험 타일, 미접촉 상대의 정체, 비공개 생산 목록과 시야 밖 현재 상태는 읽거나 저장하지 않습니다.
- 새 문명·도시국가를 만나거나 상대의 특수지구·불가사의 공사 현장을 확인하면 관련 선택지를 재평가합니다. 반복 관측으로 점수를 중복 가산하지 않습니다.
- 유료 API 없이 로컬에서 계산합니다. 실제 플레이에서는 조언만 표시합니다. 무인 실험은 별도 싱글플레이 환경에 한정합니다.

## 작업 문서

[공통 작업 원칙](AGENTS.md) · [구조와 관측 데이터 형식](docs/ARCHITECTURE.md) · [진행 상황 및 인수인계](docs/HANDOFF.md)

첫 검증 목표는 **게임 화면의 턴·도시 수와 수집 기록이 일치하고, 보이지 않는 정보가 달라져도 추천이 동일한지** 확인하는 것입니다. 아직 설치 가능한 릴리스나 학습된 모델은 없습니다.
