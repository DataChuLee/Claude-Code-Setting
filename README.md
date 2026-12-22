# My Claude Code Setting

AI-Native Development 하네스 템플릿 (Python).
사람은 의도를 말하고 승인만 하며, 작업 흐름은 스킬이, 안전장치는 훅이 맡는다.
전체 로드맵: [docs/PLAN.md](docs/PLAN.md) · 설계 기록: [docs/HARNESS.md](docs/HARNESS.md)

## 구조

```
.claude/
├── CLAUDE.md                 ← 하네스 지도 (작업 흐름·금지 사항)
├── settings.json             ← permissions.deny + PreToolUse 훅 등록
├── hooks/
│   ├── run_guard.py          ← PreToolUse 진입점 (guard 고장 시 guard 수정만 허용)
│   ├── guard.py              ← 위험 명령·시크릿 접근·리뷰 없는 커밋 차단 규칙
│   ├── gate.py               ← 검증 게이트: Stop(재시도 2회)·ruff 즉시 피드백·리뷰 기록
│   └── test_*.py             ← 훅 테스트 (python -m pytest 에 포함)
├── skills/                   ← 자연어로 자동 실행, /이름 으로도 호출 가능
│   ├── spec/                 ← 요구사항·인수조건 → 사람 승인 (SDD)
│   ├── tdd/                  ← Red → Green → Refactor
│   ├── eval/                 ← LLM 기능: 평가셋·채점기 먼저 (Eval-Driven)
│   ├── gate-reset/           ← 사람만 실행: 게이트 재시도 횟수 초기화
│   ├── review/               ← reviewer 에이전트로 리뷰 → TODO.md 기록
│   ├── doc/                  ← docstring·README·API 문서
│   ├── commit/               ← ruff + pytest + 로컬 커밋 (push 안 함)
│   ├── agent-ship/           ← agent/* 브랜치 push → 일반 PR (LOW·MEDIUM은 auto-merge, HIGH는 사람이 머지)
│   ├── github-writing/       ← 이슈 종류·PR 변경 규모에 맞는 설명, 표·증거 작성 기준
│   ├── qa-evidence/          ← 웹 화면 촬영·기능 재현 증거와 GitHub 첨부 절차
│   ├── scaffold/             ← 새 프로젝트 뼈대
│   ├── api-conventions/      ← REST API 규칙 (참고 지식)
│   └── code-quality/         ← ruff 기준 (참고 지식)
├── agents/
│   ├── builder.md            ← 설계 + 테스트 먼저 작성
│   └── reviewer.md           ← 리뷰 + 문서화
└── templates/                ← CLAUDE.md, FEATURE_SPEC/DESIGN/TODO.md
```

## 새 프로젝트 시작

```bash
git clone https://github.com/DataChuLee/Claude-Code-Setting.git my-project
cd my-project
rm -rf .git && git init
```

그 다음 Claude Code에서 평소 말투로:
```
"my-project 프로젝트 세팅해줘"        → scaffold
"문서 검색 기능 만들어줘"             → tdd (SPEC 초안 → 승인 → 테스트 → 구현)
"리뷰해줘" / "문서화해줘" / "커밋해줘" → review / doc / commit
"PR 올려줘"                          → agent-ship (일반 PR, 본문은 .github/pull_request_template.md)
```

## 화면 캡처 증거

`qa-evidence` 스킬은 지정한 웹 동작을 재현하고 오류·수정 후 PNG와 이슈·PR용 로컬 초안을 만든다.
선택 기능 설치·설정·실제 GitHub 첨부 방법은 [화면 증거 사용법](docs/QA_EVIDENCE.md)을 따른다.
촬영 성공과 기능 검사 통과는 별개이며, 테스트 자료는 자동 게시하지 않는다.
직접 조작할 수 있는 [메모 저장 프론트 데모](examples/qa-demo/README.md)에서 오류·수정 버전을 실행하고 캡처 결과를 비교할 수 있다.

## GitHub 루프 (Phase 4)

```
이슈 + 라벨 agent:spec   → SPEC 초안 댓글 (질문마다 제안. 고친 SPEC 재게시가 없으면 제안대로)
SPEC에 👍 + agent:build  → 구현 → 게이트 → draft PR → ci + Claude 리뷰 댓글
                           (봇 SPEC에 소유자 👍가 없으면 build가 멈춤)
PR에 "@claude 반영해줘"  → draft로 되돌림 → 지적 반영 → push → ci + 재리뷰   (최대 2라운드)
사람                     → Ready for review → ci + 리뷰(risk:* 라벨)
                           → LOW·MEDIUM: 🔴 없음 + CI 통과면 auto-merge / HIGH: 사람이 머지
```

처음 한 번 설정 (저장소 소유자가 직접):
1. `gh auth refresh -s workflow` (워크플로 파일 push 권한)
2. `claude setup-token` → Settings → Secrets and variables → Actions → `CLAUDE_CODE_OAUTH_TOKEN`
3. 라벨 만들기: `gh label create agent:spec` · `gh label create agent:build`
4. Settings → Actions → General → Workflow permissions → **Allow GitHub Actions to create and approve pull requests** 켜기 (agent-build의 `gh pr create`에 필요)
5. **Ruleset → Require status checks → `check` 추가 (필수)** — 에이전트 토큰의 이벤트로는 `check`가 생기지 않으므로, 사람이 Ready로 바꿔야 CI가 돌고 그 결과가 머지 조건이 된다. 이게 없으면 프롬프트 주입된 에이전트가 머지 API를 부르는 것을 GitHub 쪽에서 막을 장치가 없다
   - 같은 Ruleset(대상 main)에 **Require a pull request before merging**, **Block force pushes**, **Restrict deletions**도 켠다. guard 훅은 에이전트 셸 명령만 보므로, 코드 안의 subprocess로 하는 push는 이 규칙만 막는다
   - 트리거는 `sender == 저장소 소유자`로 묶여 있어 **개인 저장소 전제**다 (조직 저장소면 조건을 바꿔야 한다)

머지 흐름 (전체 구조는 [하네스 아키텍처](docs/HARNESS_ARCHITECTURE.md)):
- 로컬에서 올린 일반 PR → ci·claude-review → auto-merge 판정
- 이슈 라벨로 만든 draft PR → 사람이 **Ready for review** → ci·claude-review → auto-merge 판정

판정과 멈춤:
- `merge_gate.py`가 머지한다: 같은 저장소 · draft 아님 · 지금 head의 검증된 리뷰 신호 · 리뷰한 제목·본문·대상 브랜치 그대로 · 그 뒤 새 리뷰 없음 · 대상이 기본 브랜치 · 전체 신호 🔴 아님(HIGH 위험은 🔴) · CI 통과. 하나라도 어긋나면 보류하고 이유를 job 요약에 남긴다
- `.claude/`·`.github/`·`REVIEW.md`·`docs/PLAN.md`·`docs/ARCHITECTURE.md`, 그리고 어느 폴더든 `CLAUDE.md`·`AGENTS.md`·`conftest.py`·pytest/mypy/ruff 설정·의존성·빌드 파일을 바꾼 PR은 HIGH로 고정 → 항상 사람이 머지 (전체 목록은 `risk_score.py`)
- CI가 일시 오류로 실패해 멈췄으면(PR에 댓글이 달린다) CI를 다시 통과시킨 뒤 그 auto-merge 실행을 Re-run 한다. 새 커밋을 올리면 저절로 다시 판정한다
- 자동 머지를 멈추려면 PR을 draft로 바꾼다 (Convert to draft)
- `@claude` 수정을 돌리면 agent-fix가 PR을 draft로 되돌린다. 수정분을 보고 다시 Ready
- 저장소 설정(직접): Ruleset의 **Require a pull request before merging**에서 필요한 승인 수가 1 이상이면 `GITHUB_TOKEN` 머지가 막힌다(자동 머지를 쓰려면 0). 필수 체크 `check`는 위 5번대로 켜 둔다 — merge_gate도 `check`가 없으면 보류하지만 GitHub 쪽 마지막 방어선이다. `GITHUB_TOKEN`으로 한 머지는 main의 push 워크플로를 새로 시작하지 않는다

## 기능 문서와 코드 위치

```
specs/<기능>/
├── SPEC.md    ← 요구사항·인수조건·아키텍처 위치 (사람이 승인)
├── DESIGN.md  ← 기능 지도 (CLAUDE.md가 아님 — 지침 파일은 위험 등급 HIGH 고정)
└── TODO.md    ← 작업 체크리스트·리뷰 기록
src/           ← 층별 (api · services/agents · tools · db · clients · core), 규칙은 docs/ARCHITECTURE.md
```

## 검증 게이트

| 언제 | 무엇 | 실패하면 |
|---|---|---|
| .py 저장 직후 | ruff | 즉시 Claude에게 오류 전달 |
| 응답 종료 시 | pytest · ruff · mypy · `src/` 변경 시 `specs/<기능>/TODO.md` 갱신 | 2회까지 되돌려 고치게 함, 3번째엔 멈추고 사람 호출 (`/gate-reset`) |
| 커밋 시 | reviewer가 본 코드 = 지금 코드 | 커밋 차단 |
| push·PR 시 | 대상이 `agent/*` 브랜치, 머지·Ready 전환은 불가 | 차단 |

## 안전장치

| 층 | 무엇 | 막는 것 |
|---|---|---|
| 1 | `settings.json` deny | 흔한 형태의 위험 명령, 시크릿 파일 |
| 2 | `guard.py` (PreToolUse) | 변형된 명령까지 문자열·현재 브랜치로 검사 |
| 3 | GitHub 브랜치 보호 | 서버 측 최종 경계 (사용자가 직접 설정) |

## 기술 스택
Python 3.11+ · pytest · ruff · FastAPI(선택)
