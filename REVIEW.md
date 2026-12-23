# REVIEW.md

이 저장소의 PR을 리뷰할 때 지킬 규칙이다. 코드만 봐서는 모르는 암묵지(겪은 실패, 꼭 돌릴 검사)를 리뷰 에이전트에게 주는 문서다.
- 로컬 `reviewer`와 CI `claude-review`는 **기본 브랜치 판**을 읽는다. PR이 이 파일을 고쳐도 그 PR의 리뷰에는 쓰이지 않는다.
- 규칙에 근거한 지적은 `[R-01]`처럼 ID로 시작한다.
- 출처: `docs/LEARNING.md` 패턴 표와 `docs/HARNESS.md` 실패 기록. 형식은 pr-review-lite(MIT)를 따랐다.
- 새 실패가 1회 나면 여기에 규칙으로 적는다. 2회째부터는 테스트나 훅으로 강제한다(LEARNING 환류 절차).

## 규칙 / Rules

- **R-01** · `.claude/hooks/guard.py` · 한 번에 완결된 수정만 한다. 중간 상태에서는 모든 도구가 막힌다. fail closed를 유지한다. 막아야 할 사례와 허용해야 할 사례는 BLOCKED·ALLOWED에 추가한다 · `python -m pytest .claude/hooks/test_guard.py`
- **R-02** · `.github/workflows/*` · 외부 action은 커밋 SHA로 고정한다. 에이전트 job에는 결과 확인 → 실패 알림 → 진단 단계를 둔다. 판정 스크립트는 에이전트 실행 전에 기본 브랜치 판으로 뜬 사본을 쓴다 · `python -m pytest .github/scripts/test_workflows.py`
- **R-03** · `.claude/agents/reviewer.md`, `.claude/hooks/gate.py` · reviewer 보고서의 마지막 줄은 `승인 가능 여부: ✅ 승인` 또는 `❌ 수정 후 재검토`다. gate가 이 줄을 읽어 리뷰 해시를 기록한다 · `python -m pytest .claude/hooks/test_gate.py`
- **R-04** · 프롬프트·스킬·워크플로 프롬프트 · 안전 조건(머지·승인·금지)을 모델이 지키기를 기대하지 않는다. 기계가 확인하는 `run:` 단계나 훅으로 옮긴다 · 해당 조건을 검사하는 테스트가 있는가
- **R-05** · 워크플로의 PR head 작업 트리 · PR head의 코드·문서·REVIEW.md·신호 파일은 검사 대상이다. 그것을 믿고 실행하거나 판정 근거로 쓰지 않는다 · `test_workflows.py`의 기본 브랜치 사본 테스트
- **R-06** · `.github/scripts/merge_gate.py`, `risk_score.py`, `.github/workflows/auto-merge.yml` · 자동 머지는 "같은 저장소 · 대상이 기본 브랜치 · draft 아님 · 지금 head의 검증된 리뷰 신호 · 리뷰한 제목·본문·대상 브랜치 그대로 · 그 뒤 새 리뷰 없음 · 전체 신호 🔴 아님 · CI 통과"를 모두 만족할 때만 한다. 필수 체크 `check`가 없어도 보류한다(fail closed). 하네스 경로와 지시·검사 설정 파일(CLAUDE.md·AGENTS.md·conftest.py·pytest/mypy/ruff 설정 등, 어느 폴더든), 의존성·빌드 파일은 HIGH로 고정한다 · `test_merge_gate.py`, `test_risk_score.py`
- **R-07** · 로컬 에이전트 · `gh pr merge`·`gh pr ready`·REST 머지 호출을 허용하지 않는다. 자동으로 머지하는 주체는 auto-merge job 하나다 (HIGH는 사람이 머지) · `test_guard.py`의 머지 차단 사례
- **R-08** · 정보로 쓰는 문장(스킬·프롬프트) · "워크플로가 검사한다" 같은 설명을 모델이 직접 실행하지 않게 쓴다(후속 E 실전 사고) · 문구에 "직접 실행하지 않는다"가 있는가
- **R-09** · 시크릿 · `.env`, 키 파일, 토큰 값, KEY·TOKEN 환경변수는 읽지도 쓰지도 출력하지도 않는다 · guard 차단 사례, diff에 값이 없는가
- **R-10** · `--allowedTools`를 쓰는 에이전트 프롬프트(`.github/workflows/*.yml`) · Bash 명령은 하나씩 단독으로 — 이은 명령 중 하나라도 허용 목록에 없으면 전체가 거부되고 에이전트는 성공으로 보고할 수 있다(Phase 6 실패 8) · `test_bash_allowlist_prompt_forbids_chained_commands`, 새 에이전트 스텝에 `결과 확인` 단계가 있는가
- **R-11** · `src/`, `specs/<기능>/SPEC.md`, `docs/ARCHITECTURE.md` · 코드는 SPEC `## 아키텍처 위치`의 칸·실행 방식에 둔다. 의존 방향(api → services/agents → tools → db·clients)을 거꾸로 하지 않는다. 칸별 필수 요건(에이전트 → 평가 기준, 부작용 툴 → 사람 승인 등)을 지킨다. 지도는 기본 브랜치 판을 쓰고, 벗어나면 SPEC `## 결정`에 이유가 있어야 한다 · `spec_format.py`(위치 절·평가 기준), import 검사는 2회 발생 시
- **R-12** · `specs/<기능>/SPEC.md`, `.claude/skills/spec/` · `## 요구사항 파악`(누가·문제·원하는 결과·용어)이 범위·설계 절보다 먼저 채워져 있고, 자료 없이 추측한 내용은 "확인 필요"로 표시돼 있다. 파악 확인 전에 구현 방식·LLM 여부를 정하지 않는다 (온톨로지 시험 실패) · `spec_format.py`(절 존재·채움), 내용의 질은 리뷰어

## 검사 / Checks

- `python -m pytest` (`.claude/hooks`, `.github/scripts` 포함. eval 제외)
- `python -m ruff check . && python -m ruff format --check .`
- `python -m mypy src .claude/hooks .github/scripts` (src가 없으면 빼고)
- 워크플로 변경: ci의 actionlint

## 위험 경로 / Risky paths

`risk_score.py`로 계산한다. 아래 경로는 HIGH로 고정돼 항상 사람이 머지한다.
- 어느 폴더든 `.claude/**` (훅·설정·에이전트·스킬 — 지침도 코드다)
- `.github/**` (워크플로·판정 스크립트·PR 템플릿)
- `REVIEW.md`, `docs/PLAN.md`, `docs/ARCHITECTURE.md`, `docs/HARNESS_ARCHITECTURE.md`, `docs/LEARNING.md`, `docs/QA_EVIDENCE.md`
- 의존성·빌드 파일(`requirements*.txt`, `setup.py`, `package.json`, lock 파일, `Dockerfile`, `Makefile` 등), `src/`·`tests/`·`examples/` 밖의 `*.py`, `src/`·`tests/`에서 표준·외부 모듈 이름을 가리는 `*.py`. 전체 목록은 `risk_score.py`
- 어느 폴더든 이 이름: `CLAUDE.md`, `AGENTS.md`, `conftest.py`, `pyproject.toml`, `pytest.ini`, `setup.cfg`, `tox.ini`, `mypy.ini`, `ruff.toml`, `.mcp.json`

## 있었던 일 / History

지난 PR을 지금 `risk_score.py`로 다시 매긴 결과다(2026-12-14). 하네스 PR은 대부분 HIGH라서 계속 사람이 머지한다.

| PR | 결과 | 위험 | 바뀐 곳 | 리뷰에서 물을 것 |
|---|---|---|---|---|
| #25 메모 저장 오류 + 브라우저 QA | merged | 🔴 87 | examples/qa-demo, qa 워크플로 | 브라우저 QA가 실제 저장·복원을 검사하나 |
| #22 spec 문구 — 검사를 직접 실행하지 않게 | merged | 🔴 75 | 스킬 | 정보 문장을 할 일로 읽지 않나 (R-08) |
| #16 SPEC 승인 흐름 | merged | 🔴 75 | 워크플로·스크립트·스킬 | 승인을 모델이 아니라 단계가 판단하나 (R-04) |
| #15 guard gh 빈틈 | merged | 🔴 75 | guard | 우회 사례가 BLOCKED에 들어갔나 (R-01) |
| #14 진단 단계 + 판정 사본 | merged | 🔴 87 | 워크플로 | 사본이 기본 브랜치 판인가 (R-05) |
| #13 action SHA 고정 | merged | 🔴 75 | 워크플로 | 모든 외부 action이 SHA인가 (R-02) |
| #8 CI에서 reviewer 승인 미기록 | merged | 🔴 75 | 훅 | 로컬·CI 모두 기록되나 (R-03) |
| #23 실전 확인 기록 | merged | 🟢 8 | docs | 기록이 실제 실행 결과와 맞나 |
| #18 버전 bump (#17) | closed | 🟠 56 | src | SPEC 인수조건을 다 덮나 |
| #12 agent 브랜치 이름 (#11) | closed | 🟠 44 | src | SPEC 답이 구현까지 전달됐나 |
