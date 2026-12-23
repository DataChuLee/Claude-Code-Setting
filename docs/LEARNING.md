# LEARNING.md — 실패 패턴과 환류

HARNESS.md는 사건 기록이다. 이 문서는 그 사건들을 **패턴**으로 묶고, 반복되는 패턴을 어떤 장치로 막았는지 적는다.

## 환류 절차
1. **기록**: 실패가 나면 HARNESS.md의 해당 Phase "실패와 해결"에 사실을 적는다. 증상, 원인, 해결을 쓴다.
2. **분류**: 아래 표에서 같은 패턴을 찾아 발생 칸에 추가한다. 맞는 패턴이 없으면 새 줄을 만든다.
3. **두 번째 발생부터 강제 장치로 바꾼다.** 교훈 문장만 남기고 끝내지 않는다. 강제할 수 있는 가장 강한 수단을 고른다.
   - 강한 것부터: **테스트** > **훅·guard** > **워크플로 단계** > REVIEW.md 규칙 > CLAUDE.md·스킬 문장
   - 1회 발생은 `REVIEW.md` 규칙(`R-xx · 경로 · 지킬 것 · 확인 방법`)으로 남긴다. 리뷰 에이전트가 기본 브랜치 판을 읽고 `[R-xx]`로 지적한다 (Phase 6)
   - 테스트는 먼저 실패하는 것을 확인한다. 고치기 전 코드에서 빨간불이 나야 장치가 실제로 그 실패를 잡는다는 증거가 된다.
4. **연결**: 대응 칸에 테스트 이름이나 파일을 적는다. 상태 칸은 `강제됨`, `부분`, `문장만`, `한계` 중 하나로 쓴다.
5. **관측**: Phase가 끝나거나 PR을 몇 개 올리면 숫자를 본다.
   - 로컬: `python .claude/hooks/observe.py`
   - CI: `gh run download <run-id> -n gate-log` → `python .claude/hooks/observe.py gate-log.jsonl`
   - 같은 검사가 반복해서 block되거나 리뷰 거절률이 오르면 그것도 패턴으로 2번부터 진행한다.

## 패턴 표
| 패턴 | 발생 (HARNESS) | 대응 | 상태 |
|---|---|---|---|
| **멈춘 이유가 로그에 없음**: 결과가 없다는 건 알지만 무엇이 거부·실패했는지 모름 | P4 실패 10 2차(build), P5 실패 3(fix 실전) | `.github/scripts/agent_diagnose.py` + 구조 테스트 `test_agent_job_diagnoses_why_it_stopped`가 모든 에이전트 job에 진단 단계를 강제 | 강제됨 (2회째에 환류). 실전: fix 2라운드(run 41194987623)에서 거부 6건을 출력 |
| **성공인데 조용히 끝남**: 에이전트가 success로 끝났지만 결과물(PR·댓글)이 없음 | P4 실패 5(review), 실패 10(build 2차·3차), P6 실패 8(review, PR #28 — `결과 확인`이 잡음) | 모든 claude-code-action job 뒤에 `결과 확인` 단계와 `failure()` 알림. `.github/scripts/test_workflows.py`가 구조를 강제하고, `expect_comment.py`가 새 댓글을 확인 | 강제됨 (Phase 5) |
| **guard 문자열 우회·오탐**: 명령줄을 글자로 읽어 생기는 구멍과 오탐 | P1 3·4·5, P2 4, P3 1·2·4, P3 리뷰 3~5차, P4 9 | 우회 사례마다 `test_guard.py`의 BLOCKED·ALLOWED에 추가 (회귀 테스트) | 강제됨. 원리적 한계(임의 Python, 설정으로 push 대상 바꾸기)는 Ruleset과 사람 머지가 최종 경계 |
| **로컬과 CI의 차이**: 권한 모드, 보호 경로, OS가 달라 로컬에서만 동작 | P4 실패 8·10(보호 경로 `.claude/`), 실패 10 4차(`SubagentHandback`은 auto 모드 전용), 실패 5(샌드박스 런타임) | 훅을 도구 이름 하나에만 걸지 않는다 (`SubagentStop` 병행, `test_gate.py`). ci가 Linux에서 전체 테스트 | 부분: 실제 CI 실행으로만 드러나는 것이 남음 |
| **guard 자기 잠김·중간 상태**: guard를 고치다 생긴 중간 상태에서 모든 도구가 막히거나 테스트가 깨짐 | P2 실패 1(2회), P4 실패 9 교훈(일괄 치환), 후속 B(정의 전 사용 — 지연 조회라 잠기진 않음) | CLAUDE.md 규칙 "guard.py는 한 번에 완결된 수정으로", "정의 먼저, 연결은 나중"(P2 실패 9). 중간 상태가 남으면 `test_guard.py`가 잡는다(P4 9에서 실제로 잡음). **PostToolUse ruff가 정의 안 된 이름(F821)을 저장 즉시 잡는다**(후속 B에서 실제로 잡음) | **한계**: 잠기는 순간 모든 도구가 막히므로 그 뒤에 도는 검사 훅으로는 풀 수 없다. 사전 검사 훅도 guard와 같은 PreToolUse 경로에 있어 같은 위험을 진다. fail closed(`onFailure: block`)를 유지하는 대가 |
| **리뷰 기록 장치의 구멍**: 승인 기록이 없거나 위조되거나 덮어써짐 | P2 실패 7·8·10, P4 실패 10 4차 | `test_gate.py` (빈 보고서, 맺음말 덮어쓰기, 판정 줄) | 강제됨. 임의 Python 위조는 한계 |
| **안전 조건을 모델의 순종에 맡김**: 프롬프트에 쓴 금지·확인을 모델이 지킬 때만 동작 | P4 실패 2(자동 머지 금지), 실패 4(모델이 확인할 수단이 없는 조건), 실패 10 교훈("멈추면 댓글") | 판단을 기계로 옮김: Ruleset required check, 워크플로 `run:` 단계의 SPEC 검증, 이번 `결과 확인` 단계 | 강제됨. 원칙: 프롬프트에 안전 조건을 쓰기 전에 기계가 확인할 수 있는지부터 본다 |
| **지시문이 의도치 않은 행동을 유발**: 정보로 쓴 문장을 모델이 할 일로 읽음 | 후속 E 실전(이슈 #21: "워크플로가 검사한다" → 에이전트가 검사를 직접 실행하려다 턴 초과 — 거부 7건 중 5건이 주원인) | spec 스킬 문구를 "직접 실행하지 않는다"로 | 문장만 (1회). 재발하면 지시문 변경도 실전 1회를 거치는 절차로 |
| **SPEC 답이 build까지 전달되지 않음** | P4 실패 10 1차, P5 실전 확인(이슈 #11, 질문 5개 — 소유자 재게시로 우회) | spec 스킬 CI 모드: 질문마다 `제안:` 필수, tdd CI 모드: 제안 있는 질문은 결정으로 (후속 C). **spec 결과 확인 단계가 `.github/scripts/spec_format.py`로 질문마다 제안·맺음 문구를 기계 검사** (후속 E, 테스트 8개 + 구조 테스트, 실제 SPEC #5·#11은 실패·#17은 통과) | 강제됨 — 경보(spec 단계 실패 알림, build 차단은 👍를 누르는 사람 몫). 2회째에 환류 — Phase 5 최종 점검에서 "문장만"이 절차 3번 위반으로 지적됨 |
| **파이프 뒤 실패가 사라짐**: `shell:` 없는 run 단계(`bash -e`, pipefail 없음)에서 `cmd \| tee`가 cmd 실패를 삼켜 실패 알림·판정이 동작하지 않음 | P6 리뷰 2차 (auto-merge 판정, claude-review 위험 등급) | 해당 단계 `shell: bash` + `test_workflows.py`의 `test_piped_steps_fail_on_any_command` | 강제됨 (auto-merge). 기존 워크플로의 파이프는 1회 기록만 |
| **이은 명령이 허용 목록에 거부됨**: Claude Code는 이은 명령을 하나씩 허용 목록에 맞춰 본다. `gh pr comment … && rm f`처럼 허용되지 않은 명령(`rm`)이 하나라도 끼면 전체가 거부되고, 에이전트는 성공했다고 보고함 | P6 실패 8(claude-review, PR #28) — 1회 | 에이전트 프롬프트 4곳(spec·build·fix·review)에 "Bash 명령은 하나씩 단독으로" + `test_bash_allowlist_prompt_forbids_chained_commands` | 문장만 (1회). REVIEW.md R-10, 문장이 있는지는 테스트로 확인. 안전망은 `결과 확인` 단계 |
| **검사 일부만 돌고 통과로 보고**: 로컬 actionlint는 shellcheck가 없으면 그 검사만 조용히 건너뛰어 "clean"으로 끝남. ci 러너에는 shellcheck가 있어 같은 파일이 실패 | P4 후속 한계로 기록(HARNESS "러너에 shellcheck가 빠지면"), P6 PR #26 `check` 실패(SC2016) — 2회 | `test_workflows.py`의 `test_actionlint_with_shellcheck_passes_locally`: actionlint가 있으면 shellcheck까지 갖춰 실제로 돌리고, shellcheck가 없으면 실패 | 강제됨 (actionlint가 있는 환경. 없으면 skip하고 ci가 본다) |
| **예외 표시가 검사 전체를 덮음 (fail open)**: 절 안 어딘가의 "해당 없음" 표시가 같은 절의 다른 증거까지 무시하게 만듦 | Phase 7 reviewer 1차 🔴(절 어디든 "해당 없음"이면 평가 기준 검사 건너뜀), Phase 7 후속 reviewer 1차 🔴(하네스 표시 줄 하나가 다른 줄의 agents 칸을 덮음) — 2회 | 원칙: 예외는 **그 줄의 증거만 지우고** 나머지로 판정한다. `test_spec_format.py`의 `test_agent_cell_fail_open_paths_are_closed`·`test_not_applicable_under_other_label_is_not_an_exception`이 두 사례 계열을 고정 | 강제됨 (2회째, 테스트). 새 예외를 넣을 때는 "예외 줄 + 다른 줄의 위반" 사례를 먼저 실패시킨다 |
| **요구사항 파악 전에 구현 결정·도메인 추측**: 상대가 원하는 것과 용어를 확인하지 않고 주제·구현 방식·LLM 여부를 고르게 하고 도메인을 추측으로 채움 | 후속 — spec 요구사항 파악 단계(온톨로지 시험) — 1회 | `spec` 1단계 "요구사항 파악 → 사람 확인", 템플릿 `## 요구사항 파악`, `spec_format.py`가 절 존재·채움을 검사(`test_spec_format.py`의 discovery 테스트 9개 — fail open·순서 포함), REVIEW.md R-12 | 부분: CI는 형식만 강제(파악과 SPEC을 한 댓글·한 👍로 승인), 로컬 순서는 문장만. 재발하면 CI 2라운드나 상태 검사로 |
| **Windows 인코딩·경로** | P1 실패 1(cp949), P2 실패 3(Git Bash 경로) | 훅 입출력 UTF-8 고정, 경로 변환 테스트 | 강제됨 |
| **문서와 실제 구조 불일치** | P1 실패 6(import 경로)·7(builder 안내) | reviewer가 문서 diff도 본다 | 문장만. 2회지만 같은 Phase 1 정리 중에 한꺼번에 발견됐고 원인도 서로 달라 독립된 재발로 보지 않음. 다음 Phase에서 다시 나오면 강제 장치로 |

## 관측 메모
- 2026-10-31 로컬 gate-log 42줄: pass 17, reset 1, review-approved 20, review-rejected 4 (거절률 17%), **block·escalate 0**. Stop 게이트가 되돌려 보낸 기록이 없다. 검사 실패는 대부분 응답이 끝나기 전에 고쳐졌다는 뜻이다. 따라서 게이트 카운터보다 리뷰 거절이 실패 신호로서 더 유용하다.
- 2026-10-31 Phase 5 종료 시점 갱신: pass 30, reset 1, review-approved 30, review-rejected 8 (거절률 21%), block·escalate 0. 거절이 늘어난 구간은 후속 B·D(guard·워크플로 보안) — 보안 경계 변경은 리뷰 라운드가 많다
