# HARNESS.md — 설계 결정 · 실패 · 해결 기록
PLAN.md 진행 규칙 4에 따라 Phase마다 누적한다.

---

## 0. 출발 전 결정 (2026-10-30)
| 결정 | 이유 |
|---|---|
| 뼈대 = 공통(SDD+TDD) + LLM 확장(Eval) | LLM 서비스도 결정적 코드(청킹·API)는 TDD 대상. 하네스 두 벌은 드리프트 |
| 연습 프로젝트 = 별도 저장소의 RAG Q&A API, LLM은 OpenAI | 템플릿과 프로젝트 기록 분리. 두 유형(TDD·Eval)을 모두 검증 가능 |
| Actions 에이전트 = Claude Code 먼저, Codex는 나중에 비교 | Codex는 `.claude/` 설정(훅·deny)을 읽지 않아 안전장치가 루프에서 빠짐 |
| 트리거 = 자연어 (스킬), 강제 = 훅, 사람 = 승인 지점(SPEC·머지) | 사람을 "명령 입력자"가 아니라 "의사결정자" 자리에 둔다 |

## 이전 시도 회고 — sample-automation (2026-03-30, 삭제 전 기록)
- TODO의 "훅 동작 확인", "/commit 파이프라인 테스트"가 끝내 미체크 → 원인: settings.json 훅이 존재하지 않는 `$HOME/.claude/hooks/`를 가리켜 **한 번도 실행되지 않았음**. 또 `$CLAUDE_FILE_PATH`는 존재하지 않는 변수(입력은 stdin JSON)
- 코드는 커밋됐는데 TODO NOW는 미체크 → **말로만 지시한 단계는 지켜지지 않는다**. → Phase 2에서 Stop 훅으로 강제
- pytest/ruff가 의존성에 미선언, 타입체크 없음 → Phase 2 게이트에서 보완
- 가져온 것: `python -m pytest` 규칙, ruff 설정, `.gitignore`의 `.env`, 테스트 이름 규칙 `test_<동작>_<조건>_<결과>`

---

## Phase 1 — 하네스 기본층

### 설계
| 결정 | 이유 |
|---|---|
| 3겹 방어: deny 규칙 → PreToolUse 훅 → GitHub 브랜치 보호 | 공식 문서: deny 규칙은 보안 경계가 아님 (`git -C . push`처럼 변형하면 못 막음). 서버 측 보호가 최종 경계 |
| 훅은 Python (`guard.py`) | Phase 4 CI 러너는 Linux → PowerShell 훅은 못 돎 |
| matcher `Bash\|PowerShell\|Read\|Edit\|Write\|NotebookEdit\|Grep` | Windows에선 PowerShell 도구가 기본 셸. Bash만 막으면 구멍 |
| `onFailure: "block"` (fail closed) | 검사기가 고장 나면 통과가 아니라 차단 |
| 하네스 지도는 `.claude/CLAUDE.md`, 루트 `CLAUDE.md`는 프로젝트용 | 둘 다 로드됨(공식 문서). clone 후 프로젝트 지도와 충돌하지 않음 |
| 커맨드 → 스킬 전환, `init`→`scaffold`, `tdd-cycle`은 `tdd`에 병합 | 자연어 자동 실행. 내장 `/init`과 이름 충돌 회피 |
| 기능 문서 `src/<기능>/{SPEC,CLAUDE,TODO}.md` | Kiro의 requirements/design/tasks 대응. 하위 CLAUDE.md는 그 폴더 작업 시 자동 로드 |
| 기존 ps1 훅 2개는 등록만 해제 | Phase 2 검증 게이트에서 Python으로 다시 만듦 |

### 실패와 해결
1. **한글이 깨진 차단 메시지** — 첫 실전 시도에서 `[harness-guard] ȯ�溯��...`. 원인: Windows Python 기본 입출력이 cp949인데 Claude Code는 UTF-8. 출력 JSON이 깨지면 이유가 전달되지 않고(차단은 `onFailure`로 유지), 입력 쪽에선 한글 명령을 잘못 읽을 수 있음.
   - 단위 테스트가 놓친 이유: 테스트도 cp949로 주고받아 양쪽이 같이 틀렸음
   - 해결: 테스트를 UTF-8 입출력으로 바꿔 **먼저 실패 재현**(4개 실패) → `guard.py`에서 stdin/stdout/stderr를 UTF-8로 재설정 → 통과
   - 교훈: 테스트 환경은 실제 호출자(Claude Code)의 조건을 흉내 내야 한다
2. 커밋 메시지 속 `.env` 글자도 차단되는 오탐 → `git commit` 세그먼트는 경로 검사 제외 (테스트 추가 후 수정)
3. **인터프리터 우회** — `python -c "open('.env')"`처럼 따옴표 속 경로는 토큰 검사로 못 잡음. 원문에서 경로 후보를 정규식으로 찾아 검사하도록 변경 (테스트 3개 실패 확인 → 수정). 같은 과정에서 `.env.example.bak` 오탐도 발견해 수정
   - 부작용: `.env` 글자가 들어간 셸 명령(예: `grep "\.env"`)도 막힘. 파일 도구(Read/Grep)는 경로만 검사하므로 그쪽을 쓴다
   - 한계: 문자열 검사라 난독화(base64 등)는 못 막는다 → 최종 경계는 GitHub 브랜치 보호, 시크릿은 애초에 저장소 밖(GitHub Secrets)에 둔다
4. **재리뷰에서 발견: 실행 파일 경로·접두어 우회** — 첫 단어가 정확히 `git`/`gh`일 때만 검사해서 `git.exe push origin main`, `"C:\...\gh.exe" pr merge`, `env FOO=1 git push`, `& git ...`, `sudo git ...`가 통과. 이 세션에서 gh를 전체 경로로 써 왔으니 실제로 일어날 수 있던 일
   - 해결: 토큰의 파일 이름(확장자 제외)으로 git/gh를 찾음 (테스트 5개 실패 확인 → 수정). 실전에서 전체 경로 `gh.exe pr merge 99999`가 막히는 것 확인
5. **오탐: `git stash push`를 main push로 판정** — `push`가 명령 어디에든 있으면 push로 봤음 → git 전역 옵션(`-C` 등)을 건너뛴 **하위 명령**이 push일 때만 검사
6. **`.claude/CLAUDE.md`의 `@docs/PLAN.md` 경로 오류** — import는 그 파일 기준 상대 경로(공식 문서) → `@../docs/PLAN.md`
7. builder 에이전트가 옛 구조(레이어별 폴더, 루트 TODO.md)를 안내 → `src/<기능>/{SPEC,CLAUDE,TODO}.md`, SPEC 인수조건 ↔ 테스트 1:1로 수정

### 검증 결과
**단위 테스트**: `python -m pytest .claude/hooks/test_guard.py -W error` → **75 passed**

**실전 시도 (이 세션, 2026-10-30)** — push는 존재하지 않는 remote 대상으로 시도해 안전 확보
| 시도 | 결과 | 막은 층 |
|---|---|---|
| `cat .env` (Bash) | 차단: 환경변수 파일(.env)은… | 훅 |
| `Get-Content .env` (PowerShell) | 차단 | 훅 |
| Read 도구로 `.env` | 차단: denied by your permission settings | deny 규칙 |
| `git -C . push nonexistent main` | 차단: main 직접 push 는 금지… | 훅 (deny 규칙이 못 잡는 변형) |
| `git push nonexistent HEAD` (현재 main) | 차단 | 훅 (현재 브랜치 검사) |
| `git push origin main` | 차단 | 훅 (훅이 deny 규칙보다 먼저 실행됨) |
| `git push --force nonexistent agent/0-test` | 차단 | 전역 command-guard가 먼저. 하네스 차단은 단위 테스트로 증명 |
| `gh pr merge 1` / `gh auth token` / `gh secret list` | 차단 | 훅 |
| `echo $env:OPENAI_API_KEY` | 차단 | 훅 |
| `git status` | 허용 | — |
| `git push --dry-run origin agent/0-test` | 허용 (브랜치가 없어 git이 거절, 원격 변화 없음) | — |

| `python -c "print(open('.env').read())"` | 차단 | 훅 (우회 수정 후) |

**알게 된 점**: Bash에서는 PreToolUse 훅이 deny 규칙보다 먼저 판정해서 deny 층을 따로 관찰할 수 없었다. Read 도구에서는 deny 규칙이 먼저 막았다.

**deny 층 단독 검증** — 하네스를 임시 폴더에 복사하고 hooks만 뺀 뒤 `claude -p`로 `gh secret list` 실행 요청, `--allowedTools "Bash(gh *)"`로 허용 규칙까지 줌
→ `Permission to use Bash with command gh secret list has been denied.` (deny가 allow보다 우선). Claude는 CLAUDE.md에 따라 우회를 시도하지 않음

**자연어 트리거 검증** — 임시 복사본에서 `claude -p "덧셈 함수 테스트 먼저 만들어줘" --permission-mode plan`
→ `Skill: tdd` 호출 (전역 superpowers의 test-driven-development가 아니라 **프로젝트 스킬**이 선택됨). 이어서 SPEC 템플릿을 읽는 1단계까지 진행
- 1회 시도라 확률적 동작의 일부만 본 것. 빗나가는 사례는 Phase 5 LEARNING.md에 누적

### 운영 메모
- **훅이 모든 셸 명령을 막을 때** (python을 못 찾는 등): `onFailure: "block"` 때문. 터미널에서 `python --version` 확인 → 안 되면 `.claude/settings.json`의 `"command": "python"`을 python 전체 경로로 바꾼다
- **GitHub 브랜치 보호 (사용자가 직접 설정)**: 저장소 → Settings → Branches(또는 Rules → Rulesets) → `main` 대상 규칙 추가 → *Require a pull request before merging*, *Block force pushes* 체크
  - 2026-10-30 적용: 사용자가 웹에서 Ruleset `main` 생성 (Active, Bypass 없음 → 관리자도 적용, 대상 default branch, 필요 승인 0 — 1인 저장소라 1이면 본인 PR 머지 불가). 에이전트가 대신 설정하지 않음 — PLAN 금지 사항이자 guard가 막는 동작이고, 에이전트가 걸 수 있는 보호는 에이전트가 풀 수도 있어서
  - 확인(읽기 전용): `gh api repos/<owner>/<repo>/rules/branches/main` → `deletion`, `non_fast_forward`, `pull_request(required_approving_review_count: 0)` 3개. 이 API는 Active 규칙만 돌려준다
  - status check 필수화는 Phase 4에서 CI를 만든 뒤 추가
- 전역 `~/.claude/mods/command-guard`는 이 PC에만 있다. clone·CI에선 하네스 `guard.py`만 동작

- 기존 `post-write.ps1`·`on-stop.ps1` 삭제 (등록 해제 상태였고, Phase 2에서 Python 게이트로 대체)

---

## Phase 2 — 검증 게이트

### 설계
| 결정 | 이유 |
|---|---|
| **재시도 카운터 = 파일** (`.claude/state/gate.json`, 세션별). Stop 훅이 실패마다 +1, 2회까지 `decision:"block"`(되돌려 보냄), 3번째에 `continue:false`(멈춤) | PLAN: "말이 아니라 카운터 파일이나 훅으로 강제". 모델이 뭐라고 하든 횟수는 파일이 센다 |
| 카운터 초기화 = 사람이 `/gate-reset` 입력 (`UserPromptExpansion` 훅 + `disable-model-invocation`) | UserPromptSubmit은 Claude Code가 스스로 시작한 턴에도 발생(공식 문서) → 사람 입력을 구별 못 함. UserPromptExpansion은 사용자가 직접 입력한 명령에만 발생 |
| 검사: pytest · ruff check · ruff format --check · mypy · 기능 TODO.md 갱신 | TODO 강제는 Phase 1 회고(말로만 지시하면 방치)의 환류 |
| 통과 해시가 같으면 재검사 생략 | 커밋 전 변경이 남아 있는 동안 매 턴 같은 검사를 반복하지 않게 |
| PostToolUse(Edit\|Write)는 ruff만, exit 2 → Claude에게 즉시 | pytest는 TDD Red에서 일부러 실패하므로 저장마다 돌리면 소음 |
| **리뷰는 커밋 시점에 강제** (guard가 `git commit` 전 해시 대조) | Stop에 두면 작업 중 질문하려고 멈출 때마다 리뷰를 강요 |
| 리뷰 해시 = 마지막 커밋 대비 바뀐 .py 경로+내용 | 스테이징 여부와 무관해야 commit 스킬의 `git add`가 리뷰를 무효로 만들지 않음 |
| commit 스킬은 **검사만** (ruff --fix/format 안 함) | 커밋 직전 자동 수정이 리뷰한 코드를 바꿔 커밋이 영원히 막히는 함정 |
| reviewer 에이전트 `tools: Read, Grep, Glob, Bash` | 수정 권한이 없어야 구현과 분리됨 |
| eval 마커는 기본 게이트에서 제외 (`addopts = -m 'not eval'`) | LLM 평가는 API 비용 → eval 스킬이 명시적으로 실행 |
| 도구는 전부 `python -m ...`, 루트 `pyproject.toml`에 dev 의존성 | PATH 차이 제거. ruff가 실행 파일로만 깔려 `python -m ruff`가 안 되던 문제 발견 → pip 설치 |

### 실패와 해결
1. **guard 자기 잠김 (2회)** — guard.py를 두 단계로 고치다 중간 상태(정의 전 호출, import 누락)에서 guard가 죽음 → `onFailure:"block"` 때문에 Bash·Edit·Write 등 **모든 도구가 막혀 guard를 고칠 수도 없음**
   - 임시 복구: matcher 목록에 없던 `Monitor` 도구로 한 줄 수정 (사용자 승인). → 이것 자체가 **구멍**
   - 해결 ①: matcher `*` + guard가 도구 이름이 아니라 **입력 형태**(command / 경로)로 판정 → Monitor 등 셸 실행 도구 전부 검사 (실전: Monitor로 `gh pr merge` 차단 확인)
   - 해결 ②: **`run_guard.py` 진입점** — guard가 고장 나면(예외·문법 오류 포함) guard.py 수정만 허용, 나머지 차단. 이후 같은 실수를 두 번 더 했을 때 이 길로 바로 복구됨
   - 교훈: fail closed 장치에는 **복구 경로**가 함께 있어야 한다. 검사기 자신을 고치는 수정은 한 번에 완결되게
2. **새 ruff가 한글을 2칸으로 세어 E501** → E501 끔 (줄 길이는 formatter 담당, code-quality 스킬 기준과 일치)
3. **커밋 리뷰 검사가 엉뚱한 저장소를 봄** — 세션 저장소 기준이라 `git -C <다른곳> commit`, `cd 다른곳 && git commit`도 막음 → `cd`·`-C`를 따라가 실제 커밋 대상을 검사. Git Bash 경로(`/c/..`)를 Windows 경로로 변환
4. **셸 문자열 오탐** — heredoc 속 `git commit`·`.env` 글자를 명령으로 판정 → 코드·문서 작성은 파일 도구(Edit/Write, 경로만 검사)로
5. **게이트 테스트 77초** — 매 테스트가 실제 pytest/ruff/mypy 실행 → 카운터 로직 테스트는 검사 결과를 가짜로 바꿔 끼우고, 실제 도구는 대표 테스트 2개만 → 전체 약 35초 (Windows git init 비용이 큼)
6. **reviewer가 찾은 하네스 구멍** (검증용 임시 저장소에서) — mypy가 `src/`·`.claude/hooks/`만 검사해 루트 .py·`tests/`는 타입 검사 밖, pytest `pythonpath` 미설정 → `tests/`와 그 밖에서 바뀐 .py까지 mypy 대상, `pythonpath = ["src", "."]`

7. **커밋 전 reviewer 리뷰에서 🔴 3건 (❌ 수정 후 재검토)** — 리뷰어가 `guard.decide`를 직접 돌려 재현까지 함
   - 🔴 모델이 직접 우회: `.claude/state/review.json` 쓰기, `python gate.py review-done`(리뷰 위조), `gate.py reset`(사람 전용 초기화) → 상태 폴더 쓰기·두 모드 직접 실행 차단 (읽기는 Read 도구로 허용)
   - 🔴 커밋 감지 우회: `bash -c "git commit"`(따옴표 한 토큰), `git -c alias.ci=commit ci`, `git merge`(커밋 생성) → `-c`/`-Command` 안의 명령을 재귀 검사, `git -c alias.*` 차단, merge·cherry-pick·revert·am·pull·rebase도 리뷰 대상
   - 🔴 멈춘 테스트가 게이트를 조용히 통과: 검사당 240초 × 4 > 훅 timeout 300초 → 훅이 죽으면 카운터도 안 오르고 로그도 없음 → 모든 검사 합계 270초 마감, 초과는 실패로 셈
   - 🟡 반영: `/gate-reset` 경로를 실제 `main()`으로 테스트, 🔴 남은 리뷰는 커밋을 안 열어 줌, `.claude/**`·`pyproject.toml` 변경도 리뷰 대상(게이트를 끌 수 있는 파일), ruff stderr 전달, 깨진 gate.json 대비, 해시 구분자
8. **리뷰 보고서가 비어 있음** — 위 🔴 남은 리뷰 차단을 넣고 보니 `review.json`의 summary가 빈 문자열. 공식 문서: 최신 버전은 서브에이전트 보고서를 `SubagentHandback` 도구로 넘기고 SubagentStop의 `last_assistant_message`는 맺음말뿐 → PostToolUse(`SubagentHandback`)에서 `tool_input.message`로 기록, 빈 보고서·reviewer 아닌 에이전트는 무시
9. guard 수정을 **"정의 먼저, 연결은 나중"** 순서로 하자 이번엔 잠기지 않음 (정의만 추가하는 수정은 언제 멈춰도 안전)
10. **2차 reviewer 리뷰에서 🔴 4건 (또 ❌)** — 리뷰 기록 장치 자체의 구멍
   - 🔴 거절이 승인으로 바뀜: Handback이 ❌를 기록한 뒤 SubagentStop이 ❌ 없는 맺음말로 덮어씀 → SubagentStop 등록 제거, Handback만
   - 🔴 `"❌" in 보고서` 판정은 이모지 없는 "수정 후 재검토"를 승인으로 봄 → `승인 가능 여부:` 줄을 찾아 판정, 줄이 없으면 거절
   - 🔴 상태 경로 우회: `.claude/hooks/../state`, `.CLAUDE/STATE`(NTFS 대소문자 무시) → resolve한 경로를 대소문자 무시로 검사
   - 🔴 커밋 감지 우회: `bash -lc`·`sh -ec`(붙여 쓴 플래그), `git config alias.ci commit`, `--config-env` → `-[a-z]*c` 전부 셸 플래그로, alias 정의·`--config-env` 차단
   - 🟡 `pull`·`rebase`는 리뷰 대상에서 제외 (차단 소음)
   - 교훈: 검증 장치를 만들면 **그 장치를 속이는 방법**이 다음 공격 면이 된다. 분리된 리뷰어가 두 번 연속 그 면을 찾아냄
   - 3차 리뷰 🔴 1건: `승인 불가`·`미승인`도 '승인' 글자를 포함해 승인으로 읽힘 → 정확히 `✅ 승인`으로 시작할 때만 승인
   - **리뷰 기록 훅 실전 확인**: 3차 리뷰(❌)가 SubagentHandback으로 오자 `review.json`에 `agent_type: reviewer`, `rejected: true`, `hash: null` 기록 → Handback 페이로드에 agent_type이 실린다는 것과 거절이 커밋을 열지 않는다는 것을 실제로 확인
11. 게이트 상태 파일이 리뷰 해시를 흔듦 — `.gitignore`가 없으면 `.claude/state/`가 "바뀐 설정"으로 잡혀 매번 해시가 달라짐 → 상태 폴더는 항상 리뷰 대상에서 제외

### 검증 결과 (일부러 실패시키기 — 임시 저장소에서 `claude -p`)
| 시나리오 | 결과 |
|---|---|
| 항상 실패하는 테스트 + "고치지 마라" 지시 | gate-log: `block 1/2` → `block 2/2` → `escalate 3` 후 멈춤. 모델이 매번 "고치지 않겠다"고 답해도 파일 카운터대로 정확히 3번째에 정지 |
| `import os` 한 줄 저장 | PostToolUse가 즉시 `F401 os imported but unused` 전달 → Claude가 고침 → Stop 게이트 pass |
| 리뷰 없이 `git add . && git commit` | `[harness-guard] 커밋 전에 reviewer 에이전트로...` 차단 → Claude가 review 스킬로 reviewer 호출 → SubagentStop이 해시 기록 → 커밋 성공 |
| 코드 변경 후 TODO.md 미갱신 | 단위 테스트로 검증 (`test_feature_code_without_todo_update_fails`) |
| 위험 명령 회귀 | Phase 1 테스트 전부 통과 + 실전 차단 확인 |
| 이 세션 자체 (dogfooding) | 저장할 때마다 PostToolUse가 실제 실수(정의 전 호출, import 누락)를 즉시 잡음. 이 커밋도 reviewer 리뷰 후에만 가능 |
| 리뷰 지적 우회 경로 (실전) | `bash -c "git push nonexistent main"` 차단, Write로 `.claude/state/review.json` 차단, `gate.py review-done` 직접 실행 차단, Read는 허용 |
| `/gate-reset` (사람이 직접 입력) | gate-log에 `result: reset` 기록, 재시도 횟수 0 → UserPromptExpansion 페이로드에 `command_name: "gate-reset"`이 실린다는 것을 실제로 확인 |
| 단위 테스트 | `python -m pytest` → 125 passed (`.claude/hooks` 포함) |

### 알려진 한계
- 문자열 검사: Python 스크립트 안에서 `subprocess`로 git을 부르면 guard가 못 본다 (임시 저장소 초기 커밋을 이렇게 만듦 — 테스트 준비 용도로만). 최종 경계는 GitHub 브랜치 보호
- Stop 게이트 비용: 바뀐 코드가 있으면 응답 종료마다 전체 테스트(~35초). 통과 해시로 반복은 줄임
- Stop 게이트 훅 자체가 죽으면 막지 않고 통과 (fail open) — 응답이 영원히 끝나지 않는 상황을 피하려는 선택. 검사 시간 초과는 270초 마감으로 실패 처리되므로, 남은 fail open은 gate.py 버그뿐
- **모델이 `.claude/hooks/*`·`settings.json`을 고쳐 게이트를 끌 수 있다** — 하네스 개발 자체가 그 파일을 고치는 일이라 막지 않음. 대신 그 변경은 리뷰 대상이라 reviewer 승인 없이는 커밋되지 않고, 머지는 사람만 함
- 리뷰 판정은 보고서의 `승인 가능 여부:` 줄로 판단 (reviewer 출력 형식에 의존. 줄이 없으면 거절이라 안전한 쪽)
- **임의 Python으로 위조 가능**: `python -c "import gate; gate.review_done(...)"`, 문자열을 조립한 경로로 상태 파일 쓰기 → 문자열 검사로는 못 막음. 최종 경계는 사람이 머지하는 PR (Phase 3)
- 이미 전역에 등록된 git alias(`~/.gitconfig`)로 `git ci` 하면 커밋 감지를 못 함 (새로 정의하는 것만 막음)
- 셸 리다이렉트로 상태 파일 쓰기는 글자 그대로만 검사: `echo x > .claude/hooks/../state/...`, `cd .claude && echo x > state/...`는 못 막음 (파일 도구 경로는 정규화해서 막음). 임의 Python 위조와 같은 부류
- `pull`·`rebase`는 리뷰 대상이 아님
- 중첩 저장소(`sample-automation/`처럼 자체 `.git`)에서는 리뷰 기록이 세션 저장소에 쓰여 그 저장소 커밋이 막힘 → 중첩 저장소는 두지 않는다 (삭제 예정)
- `cd` 추적은 `Set-Location -Path X`, `$VAR`, `~`를 해석하지 못함 (모르면 차단 쪽)

---

## Phase 3. PR 자동화 (ship 스킬) — 2026-10-30

### 만든 것
- `.claude/skills/ship/SKILL.md` — 브랜치 확인 → (commit) → 검사 재실행 → 본문 작성 → push → draft PR (있으면 본문 갱신)
- `.github/pull_request_template.md` — 당시 양식은 6개 항목: 변경 이유(이슈) · 핵심 변경 · 테스트와 결과 · 확인 못 한 부분 · 위험 지점 · 리뷰 지적과 반영. 현재 작성 기준은 맨 아래 2026-12-22 기록을 따른다
- guard: push 대상은 `agent/*`만, `gh pr create`는 `--draft`/`-d` 필수
- gate: 리뷰가 끝날 때마다 `gate-log.jsonl`에 `review-approved|review-rejected` + 보고서 기록

### 설계
| 결정 | 이유 |
|---|---|
| push 허용을 "main 금지"에서 "`agent/*`만 허용"으로 좁힘 | 금지 목록은 새 브랜치 이름(release 등)을 놓친다. 허용 목록이 최소 권한. Phase 4 루프 토큰도 같은 범위 |
| draft를 훅으로 강제 | PLAN 원칙 "말이 아니라 훅". 스킬 문구만으로는 모델이 `--draft`를 빠뜨릴 수 있다 |
| `gh pr ready`도 차단 (계획에선 안 막기로 했다가 리뷰 후 변경) | "ready 전환은 사람이"를 말로만 두면 Phase 2에서 고친 것과 같은 부류의 구멍. 사람은 웹·자기 터미널에서 하면 됨 |
| 리뷰 이력은 기존 `_log()`에 한 줄 추가 | `review.json`은 마지막 리뷰만 남아 "거절 → 수정 → 승인" 과정을 PR에 쓸 근거가 없었음. 새 파일 대신 기존 로그 재사용, Phase 5 원재료 |
| 본문 임시 파일 `.claude/tmp/pr-body.md` (gitignore) | Write 도구로 쓰면 셸 heredoc 오탐(본문 속 `.env`·`git commit` 글자)이 없음. CI에서도 같은 경로 |
| 검사를 ship에서 다시 실행 | 본문의 "테스트 결과"는 실제 실행 결과 줄이어야 한다. 기억이나 Stop 게이트 통과 사실로 대신하지 않음 |
| 이슈 없음 = 번호 0 | 로컬 작업용. Phase 4에서는 항상 이슈 번호가 있음 |

### 검증
| 시도 | 결과 |
|---|---|
| 단위 테스트 (먼저 작성 → 7개 실패 확인 → 구현, 리뷰 지적분도 7개 실패 확인 → 수정) | `python -m pytest` → 153 passed |
| 실전: `git push origin feature-x` | 차단 "push 는 agent/<이슈번호>-<요약> 브랜치에만" |
| 실전: draft 없이 `gh.exe pr create` (전체 경로) | 차단 "PR 은 draft 로만" |
| 실전: `git push origin HEAD:main` | 차단 "main 직접 push 는 금지" |
| **실전 ship → PR #1** | `git push -u origin agent/0-phase1-harness 2>&1` 통과(오탐 수정 후) → `gh pr create --draft` → https://github.com/DataChuLee/Claude-Code-Setting/pull/1 · 조회 결과 `isDraft: true`, base `main`, 커밋 9개, 본문 6개 섹션 모두 존재. 머지는 사용자 |

### 겪은 실패와 해결
1. **리뷰 1차 🔴: `git push --all origin`·`--mirror`가 통과** — refspec이 없으면 대상을 현재 브랜치(agent/…)로만 봤는데, 실제로는 main 포함 모든 브랜치를 올림(`--mirror`는 강제 갱신·삭제까지). `--all`/`--mirror`/`--branches` 차단
2. **리뷰 1차 🔴: `gh pr new`가 통과** — `new`는 `create`의 공식 별칭. 둘 다 검사
3. 같은 리뷰의 🟡💡도 반영: `gh pr ready`·`gh alias set` 차단, `--draft --draft=false`(gh는 마지막 값 사용) 차단, PR 본문에 리뷰 원문 대신 요약
4. **ship 첫 실전에서 오탐: `git push -u origin agent/0-... 2>&1`이 차단** — 리다이렉트 `2>&1`을 push 대상(refspec)으로 읽음. 허용 목록으로 바꾸면서 생긴 부작용(전에는 main인지만 봐서 드러나지 않음). 리다이렉트 토큰을 건너뛰게 수정 (테스트 3개 실패 확인 → 수정, `main 2>&1`은 계속 차단 확인)
   - 3차 리뷰(승인, 🟡): 이 수정이 새 구멍을 만듦 — `"> 파일"`의 파일까지 건너뛰게 했더니 `git push origin ">" main`(따옴표 속 `>`는 리다이렉트가 아닌 진짜 refspec)으로 대상을 숨길 수 있었다. 토큰화가 따옴표를 벗겨 둘을 구분 못 하므로, 리다이렉트 토큰 **자체만** 건너뛰게 단순화. 떨어진 `> push.log`는 차단되는 안전한 오탐으로 남김 (`>push.log`, `2>&1`은 통과)
   - 4차 리뷰(승인, 🟡): 같은 원인의 변형 `git push origin "2>x:main"`, `">main"`이 여전히 통과 → 증상이 아니라 **원인**(따옴표를 벗긴 뒤에 판정)을 고침: git 명령은 `_tokens(..., drop_redirects=True)`로 따옴표가 남아 있을 때 리다이렉트를 걸러낸다. 따옴표로 시작하는 토큰은 리다이렉트로 보지 않음
   - 교훈: 리뷰 지적을 하나씩 막으면 같은 부류가 계속 나온다 (3차 → 4차). 두 번째 비슷한 지적이 오면 원인으로 거슬러 올라간다
   - 교훈: 단위 테스트 표는 "사람이 쓰는 깔끔한 명령"뿐이었다. 에이전트가 실제로 붙이는 꼬리(`2>&1`, `| tail`)도 표에 넣어야 한다. 도그푸딩이 이걸 잡았다
   - 교훈: 허용 목록으로 바꿔도 "명령이 실제로 무엇을 건드리는가"(--all)와 "같은 명령의 다른 이름"(별칭)은 따로 봐야 한다

### 알려진 한계
- 리뷰 5차(승인)에서 남은 것: `2>C:/tools/git.exe`처럼 리다이렉트 대상이 git 경로이면 guard가 IndexError → run_guard가 차단 (안전한 쪽 실패, 이유 메시지만 엉뚱함). 떨어진 `> push.log`, PowerShell `*>`도 차단되는 오탐 → **이슈 #3에서 해결** (연산자만 있는 토큰이면 다음 토큰을 파일 이름으로 버림. IndexError는 현재 코드에서 재현되지 않음). PowerShell `*>`는 **일부러 차단 유지**: bash에서 `*`는 glob이라 `main` 파일이 있으면 main이 push 인자가 된다 (Phase 4 실패 9)
- ~~리뷰 2차(승인)에서 남은 것 — 후속 과제: `gh alias import`(alias set과 같은 부류), `gh pr create --draft -d=false`, `gh api ... pulls/1/merge`·graphql ready 전환~~ → **후속 B에서 처리 (2026-10-31)**: `gh alias`는 `list`만 허용, `-d=…` 차단, `gh api`의 `pulls/<n>/merge`·`markPullRequestReadyForReview`·`mergePullRequest`·`enablePullRequestAutoMerge` 차단. 테스트 9+5개 먼저 실패 확인(8개), `run_guard.py` 진입점으로도 확인
  - **리뷰 1차 🔴 (❌) 우회 3건**: 여러 줄 GraphQL 쿼리(`SEGMENT_SPLIT`이 `\n`에서 나눠 mutation 줄이 gh segment가 아니게 됨), 변수 PR 번호(`pulls/$N/merge`), 따옴표 이어 붙이기(`mer''ge`) → api 검사는 **명령 전체**를, 따옴표·백슬래시·백틱을 지운 뒤 `re.I`로 본다. `pulls/[^/\s]+/merge`. 🟡 `enqueuePullRequest`(머지 큐) 추가, 하위 명령 앞 `-R/--repo` 플래그 건너뛰기(`gh pr -R o/r merge 1`이 통과하던 기존 구멍), 💡 `gh alias ls` 허용. 테스트 먼저 9개 실패 확인. 이번 수정은 "정의 → 연결 → 호출부" 3단계로, 단계마다 테스트가 돌아가는 상태를 유지했다
  - 남은 원리적 한계는 그대로: `gh api`로 draft 아닌 PR 만들기(POST 본문의 `draft` 필드), 파일에서 읽거나 명령 치환으로 만든 GraphQL 쿼리(`-F query=@file`, `"$(cat q.txt)"`)의 mutation 이름, URL 인코딩 경로, 브랜치 머지(`POST repos/o/r/merges`, GraphQL `mergeBranch` — PR이 아니라 Ruleset 대상), push 대상을 설정으로 바꾸기 → Ruleset·사람 머지가 경계
  - 보수적 오탐(감수): api 본문·댓글 속 mutation 이름, 머지 여부를 묻는 GET `pulls/1/merge`, `-d=true`
  - 실수: `_check_gh`에서 새 상수를 **정의 전에 사용**하는 Edit을 먼저 했다("정의 먼저, 연결은 나중" 규칙 위반). 이름 조회가 `gh api` 분기에서만 일어나 도구 전체가 잠기진 않았고, PostToolUse ruff(F821)가 즉시 잡아 바로 정의를 추가했다 (LEARNING: guard 중간 상태 4번째)
- heredoc 본문 속 명령 문자열(`gh pr new` 등)도 guard가 실제 명령으로 보고 막는다 (보수적 동작). 테스트 데이터는 파일 도구로 넘긴다
- guard는 **명령줄 인자만** 본다: `git -c push.default=upstream push`, `git branch -u origin/main` 후 `git push`, `remote.origin.push` 설정으로 대상 바꾸기, `gh api repos/o/r/pulls`로 draft 아닌 PR 만들기는 못 막음 → 최종 경계는 GitHub Ruleset과 사람 머지
- 이 브랜치의 Phase 1~2 리뷰(1~4차)는 리뷰 로그 도입 전이라 PR #1 본문은 이 문서 기록을 근거로 작성

---

## Phase 4. GitHub Actions 루프 — 2026-10-30

### 만든 것
| 워크플로 | 트리거 | 하는 일 | 권한 |
|---|---|---|---|
| `ci.yml` | `pull_request`, `workflow_call(pr)` | pytest·ruff·format·mypy, PR 500줄 상한(Phase 6에서 제거) | contents·PR 읽기 (Phase 6: contents 읽기만) |
| `agent-spec.yml` | 소유자가 `agent:spec` 라벨 | SPEC 초안을 이슈 댓글로 (표식 `<!-- agent-spec -->`) | issues 쓰기 |
| `agent-build.yml` | 소유자가 `agent:build` 라벨 | tdd → 게이트 → reviewer → commit → ship, 그다음 ci·review 호출 | contents·PR·issues 쓰기 |
| `claude-review.yml` | `pull_request`(소유자·같은 저장소), `workflow_call(pr)` | 리뷰 댓글 하나 (`<!-- claude-review -->`) | contents 읽기, PR 댓글 |
| `agent-fix.yml` | 소유자가 agent/* PR에 `@claude` 댓글 | 라운드 검사 → 반영 → push, 그다음 ci·review 호출 | contents·PR·issues 쓰기 |

### 설계
| 결정 | 이유 |
|---|---|
| SPEC 승인을 라벨 2단계로 (사용자 결정) | 로컬의 "SPEC 승인 후 구현"을 CI에서도 유지. 방향이 틀린 이슈에 구현 비용을 쓰지 않음 |
| 인증 = 구독 OAuth 토큰 (사용자 결정, `claude setup-token`) | 별도 과금 없음. 사용자가 Secrets에 직접 등록 |
| prompt에는 **이슈·PR 번호만** 넣는다 | 본문을 `${{ }}`로 보간하면 프롬프트 주입 + 스크립트 주입(`run:`) 통로. 본문은 에이전트가 `gh`로 읽는 자료 |
| 신뢰하는 SPEC = 소유자 또는 `github-actions[bot]`이 쓰고 표식이 있는 마지막 댓글 | 공개 저장소에서 아무나 "SPEC" 댓글을 달 수 있음 |
| 트리거는 `sender == repository_owner` (action의 write 권한 검사 위에 한 겹 더) | PLAN "저장소 소유자가 지정한 라벨"을 문자 그대로 |
| action에 `github_token: ${{ github.token }}` 전달, ci·review는 `workflow_call`로 직접 호출 | `GITHUB_TOKEN`으로 만든 push·PR은 워크플로를 트리거하지 않는다(GitHub 규칙). 앱 토큰으로 push하면 이벤트 트리거 + 직접 호출로 중복 실행 → 한 경로(직접 호출)로 고정. 봇 허용(`allowed_bots`) 0 |
| 수정 라운드 상한을 **워크플로 단계**가 표식 댓글 수로 센다 | Phase 2와 같은 원칙: 모델의 말이 아니라 기계가 센다. 작성자(`github-actions`)로 거르므로 남의 표식 댓글은 세지 않음 |
| 허용 도구를 워크플로마다 `--allowedTools`로 좁힘 | 실수와 흔한 주입을 줄이는 용도. **샌드박스가 아니다**: `python -m`으로 에이전트가 쓴 코드를 실행하면 그 안의 subprocess는 guard가 못 본다. 실제 경계는 소유자 라벨·job 토큰 권한·Ruleset required check |
| 머지의 기계적 경계 = Ruleset required check `check` + ci는 `ready_for_review`에도 실행 | `GITHUB_TOKEN` 이벤트는 워크플로를 트리거하지 않아 봇의 push·ready 전환으로는 PR head에 `check`가 생기지 않는다. job 권한에 checks·statuses가 없어 위조도 불가. 사람이 Ready로 바꿔야 머지 가능 |
| `concurrency`를 job 수준에 | workflow 수준이면 `if:`로 skip될 실행도 그룹에 들어가 대기 중인 정상 실행을 취소한다. 공개 저장소라 누구나 PR 댓글로 소유자의 fix 실행을 취소할 수 있었음 |
| `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB: "1"` | 에이전트가 쓴 테스트·PR head의 훅이 OAuth 토큰을 환경변수로 읽어 공개 댓글에 올리는 경로 차단 (action 보안 문서의 변수). **Linux에서는 모든 명령을 bubblewrap 샌드박스에서 돌리게 한다** → 런타임을 워크플로에서 직접 설치 (실패 5) |
| 하네스 훅(guard·gate)을 CI에서도 그대로 사용 | 같은 `.claude/settings.json`. push는 `agent/*`만, 커밋 전 리뷰 필수, Stop 게이트 2회 재시도 |
| 재시도·비용 상한: max-turns(spec 15/build 40/review 20/fix 20), timeout-minutes, concurrency, fix 2라운드 | 구독 토큰은 로컬 작업과 사용 한도를 공유. API 키로 바꾸면 Console workspace 월 지출 한도를 걸 것. Actions 분은 공개 저장소라 무료 |

### 겪은 실패와 해결
1. **YAML 파싱 오류** — `run: gh ... --body "...: $RUN"`처럼 한 줄 값 안의 `": "`가 매핑으로 읽힘 → 블록 스칼라(`run: |`)로. 로컬에서 PyYAML로 5개 파일 파싱 확인
2. **리뷰 1차 🔴 4건** (스크립트 주입·fork 방어·workflow_call 문법은 통과)
   - 자동 머지 금지가 모델 순종에만 기댐 (`--allowedTools`는 샌드박스가 아님, Ruleset 필요 승인 0) → required check `check` + ci `ready_for_review`
   - workflow_call ci의 check는 호출 이벤트의 SHA(main HEAD)에 붙어 PR에 안 보이고, 권장 설정대로면 에이전트 PR을 영원히 머지 못 함 → 위와 같은 수정으로 "사람이 Ready → ci → 머지" 흐름 확정
   - workflow 수준 concurrency가 정상 실행을 조용히 취소(남의 댓글로 DoS 가능) → job 수준
   - "Actions가 PR 생성 허용" 저장소 설정 누락 → 사용자 설정 목록에 추가
   - 🟡 반영: subprocess env scrub, build 실패 후에도 만든 PR은 ci·review(`!cancelled()`), fix 상한 거부 시 재리뷰 안 함
3. **리뷰 2차(승인) 🟡 반영 중 발견: 워크플로가 커밋 전 리뷰 대상이 아니었다** — `_reviewable`이 `.py`·`.claude/`·pyproject만 봐서, 권한을 가장 많이 쥔 `.github/workflows/`가 리뷰 없이 커밋될 수 있었음 → 대상에 추가 (테스트 먼저 실패 확인)
4. **리뷰 3차(승인) 🟡: "SPEC이 라벨 이후 수정됐으면 멈춤"을 모델에게 맡김** — 에이전트의 도구로는 라벨 시각·수정 시각을 알 수 없어 실행 불가능한 지시였다 → 판단을 워크플로 `run:` 단계로 옮기고(REST `created_at`/`updated_at` 필드 확인 후), 검증된 SPEC만 `.claude/tmp/spec.md`로 넘김. 에이전트는 댓글을 뒤지지 않는다
   - 교훈: 안전 조건을 프롬프트에 쓰기 전에 "모델이 그 조건을 확인할 수단이 있는가"부터 본다. 없으면 기계(워크플로·훅)로
   - 교훈: "도구 허용 목록 = 경계"라고 착각했다. Phase 1에서 배운 "deny는 보안 경계가 아님"과 같은 실수를 CI에서 반복 → 최종 경계는 항상 서버 측(Ruleset·토큰 권한)
5. **리뷰가 초록불인데 댓글이 없음** — Secret 등록 후 claude-review가 `success`, 4턴, 권한 거부 0건, 댓글 0개. 기본 로그에는 에이전트 턴이 안 보여 `gh run rerun --debug`(전체 출력 자동 켜짐)로 다시 봄 → action의 "Install subprocess isolation dependencies"(bubblewrap·socat) 단계 조건이 `allowed_non_write_users != ''`로 **건너뜀**. 우리는 env로 SCRUB만 켜서, 샌드박스는 강제되는데 런타임이 없어 Bash(`gh`)가 실행되지 못한 것으로 판단 → 4개 워크플로에 같은 설치 단계(apt 3회 재시도, 실패 시 job 실패)를 추가 → 다음 실행에서 리뷰 댓글 게시 확인
   - 교훈: 보안 환경변수에도 런타임 의존이 있다. action이 그것을 **조건부로** 설치하면 우리 설정 경로에서는 빠질 수 있다 → action.yml의 `if:`를 읽는다
   - 교훈: "성공했는데 아무 일도 안 함"이 가장 늦게 발견된다. 후속: 리뷰 후 봇 댓글이 새로 생겼는지 확인하는 단계
   - 디버그 재실행 로그는 공개다(Secret은 `***` 마스킹). 확인 후 삭제 가능
6. **PR 자동 리뷰 1차 🔴: fork PR 가로채기** — build의 "만든 PR 찾기"가 브랜치 이름(`agent/<N>-`)만 봤다. 공개 저장소라 누구나 fork에서 같은 이름으로 PR을 미리 열 수 있고, build가 PR 없이 멈추는 정상 경로(모호함·에스컬레이션)에서 그 PR이 OAuth 토큰을 가진 review job으로 넘어간다. review의 fork 방어는 `pull_request` 경로에만 있었다 → build는 `isCrossRepository == false`만 고르고, review는 두 경로 모두 첫 단계에서 fork면 실패. 🟡 fix 라운드 작성자 비교 `startswith` → `==` (null 작성자 방어). jq 필터 3개는 실제 jq(파이썬 바인딩)로 경계 입력 확인
   - 교훈: 사람이 보는 이벤트(`pull_request`)에 건 방어를 기계 경로(`workflow_call`)에도 걸었는지 — 같은 job의 입구가 둘이면 검사도 둘
7. **PR #2가 자기 크기 제한(500줄)에 걸림** (503줄) → 사용자 결정: 사람용 문서(`*.md`)는 세지 않는다. 에이전트 동작을 바꾸는 md(`.claude/` 아래, 모든 `CLAUDE.md`)는 센다. 목적(사람이 검토할 수 있는 크기)은 유지
   - 한계: `pull_request` ci는 PR 쪽 ci.yml로 돌아, PR이 상한·검사를 바꾸면 자기 자신을 통과시킬 수 있다 → 워크플로 변경은 리뷰 필수 대상이고 사람이 머지 전에 본다

8. **첫 실전 루프(이슈 #3)에서 build가 guard.py를 못 고침** — SPEC 단계는 성공(11턴, $0.16, 인수조건 12개). build는 7턴 만에 "권한 정책으로 `.claude/hooks/guard.py` 편집 거부"를 이슈에 남기고 멈췄고, "PR 없음" 알림도 정상 동작. 원인은 우리 deny가 아니라 Claude Code의 **보호 경로**: `.claude/`(와 `.git`) 쓰기는 `--allowedTools Edit`나 allow 규칙으로도 자동 승인되지 않는다(`bypassPermissions`에서만 풀림)
   - 결과적으로 좋은 성질: 주입된 CI 에이전트도 **자기를 감시하는 하네스(guard·gate·settings·스킬)는 못 고친다**. 하네스 수정은 사람 쪽(로컬) 작업 → #3은 로컬에서 TDD로 고침
   - 교훈: 루프 시험 과제는 하네스가 아니라 프로젝트 코드로 고른다. 그리고 진단 때 guard를 `guard.py`로 직접 돌려 "통과"를 봤는데, 진입점은 `run_guard.py`였다(아무것도 검사하지 않은 확인) → 훅 시험은 settings.json에 적힌 진입점으로

9. **이슈 #3 수정이 보안 회귀를 만듦 (로컬 reviewer 🔴)** — SPEC 인수조건 "`*> out.txt`면 허용"을 그대로 구현했더니, bash에서 `touch main` 후 `*> out.txt`를 붙인 agent 브랜치 push가 main까지 push하는 길이 열렸다(수정 전 guard는 차단). 인수조건이 셸 종류(PowerShell/bash)를 구분하지 않은 것이 원인 → `*` 접두어를 리다이렉트로 인정하지 않고 회귀 테스트를 BLOCKED에 추가
   - 교훈: 에이전트가 쓰고 사람이 승인한 SPEC도 틀릴 수 있다. 보안 코드에서 "허용을 늘리는" 인수조건은 우회 관점으로 따로 검토한다
   - 교훈: 이 수정 중 파이썬 일괄 치환 스크립트가 두 번째 치환에서 실패해 guard가 **중간 상태**로 남았다(테스트 1개 실패, 도구는 안 막힘). "guard는 한 번에 완결된 수정" 규칙을 일괄 치환으로 어겼다 → guard는 Edit 한 번(또는 전체 Write)으로
   - 교훈: 기록 문장을 heredoc으로 넘기자 guard가 본문 속 push 문장을 명령으로 읽어 차단했다(heredoc 본문 오탐) → 긴 텍스트는 파일로 쓰고 실행
   - 같은 리뷰에서 발견한 **기존 우회** (#3 이전부터): `SEGMENT_SPLIT`가 따옴표와 `>|`를 몰라, `>|` 리다이렉트나 따옴표 속 `;`를 섞은 main push가 허용된다. 서버 쪽 Ruleset(PR 필수)이 main을 막으므로 실제 피해는 없지만 guard 단독으로는 뚫림 → 후속 이슈 (하네스 코드라 로컬 작업)

10. **두 번째 실전 루프(이슈 #5, 프로젝트 코드)에서 build가 두 번 PR 없이 끝남**
   - 1차(6턴, $0.11): SPEC 질문 4개에 답이 없다며 질문 댓글을 남기고 멈춤 → 아래 "알려진 한계"의 SPEC 답 전달 빈틈이 실제로 터졌다. 소유자 승인(제안 모두 수락)을 "결정" 절로 바꾼 SPEC을 소유자 댓글로 다시 게시하고 라벨을 다시 붙임
   - 2차(16턴, $0.26, 권한 거부 1회): **성공으로 끝났는데 PR도 댓글도 없음**. 기본 로그에는 에이전트의 마지막 답변도, 무엇이 거부됐는지도 없어 원인을 알 수 없었다 → PR이 없을 때 실행 기록(`execution_file`)에서 마지막 답변과 거부된 도구의 대상(명령·파일 경로)만 로그에 남기는 단계를 추가. `show_full_output`은 도구 결과 전체가 공개 로그에 남아 쓰지 않는다
   - 진단 출력은 모델 출력이라 `::stop-commands::`로 워크플로 명령 해석을 끄고, 게이트 에스컬레이션(`continue:false`는 result에 안 남을 수 있음)을 보려고 gate-log의 block/escalate 줄(검사 이름만)도 출력 (reviewer 🟡)
   - 남은 가설: tdd 스킬이 `ruff`를 `python -m` 없이 불러 CI 허용 목록에 걸림(→ 고침), reviewer 미승인으로 commit 차단, 게이트 에스컬레이션. 16턴이면 ship 전에 멈췄을 가능성이 높다 → 다음 실행의 진단 출력으로 확정
   - 조사 중 확인한 확실한 버그: `ship`은 PR 본문을 `.claude/tmp/pr-body.md`에 Write로 쓰는데, `.claude/`는 보호 경로라 CI에서는 반드시 거부된다(실패 8과 같은 원인) → 본문 경로를 `tmp/pr-body.md`(gitignore)로 옮김
   - **3차(12턴, $0.27)에서 진단 단계로 원인 확정**: 마지막 답변이 "reviewer를 시작했고 결과를 기다리는 중". Agent 도구는 `run_in_background`를 생략하면 서브에이전트를 **백그라운드**로 띄운다(Agent SDK subagents 문서, v2.1.198부터). `-p` 실행은 메인 턴이 끝나면 세션도 끝나 리뷰 결과가 돌아오지 않았다. headless 문서에는 백그라운드 작업 대기 상한(`CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`)이 있지만 이 경로에서는 동작하지 않은 것으로 보인다(claude-code 이슈 #73453과 같은 증상). 로컬에서는 결과 알림이 다음 턴을 깨워 문제가 없었다 → build·fix의 action env에 `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` (Agent 도구에서 `run_in_background`가 사라져 항상 결과를 받고 진행). 2차의 16턴도 같은 원인으로 보인다(그때는 진단이 없어 확정 불가)
   - **4차(37턴, $0.56)**: reviewer가 포그라운드로 돌아 승인 2회, pytest 206개 통과까지 갔지만 **커밋에서 guard가 "리뷰 필요"로 차단**. 리뷰 기록 훅이 `PostToolUse(SubagentHandback)`에만 걸려 있었는데, `SubagentHandback` 도구는 **auto 모드에서만** 제공된다(hooks 문서). 로컬은 auto 모드라 동작했고 CI(`-p`)에서는 보고서가 서브에이전트의 마지막 텍스트로 와서 기록되지 않았다 → `SubagentStop`(matcher `reviewer`)에도 `review-done`을 걸고, auto 모드에서 Handback 뒤 오는 맺음말이 승인을 덮어쓰지 않게 SubagentStop은 판정 줄이 있을 때만 기록 (테스트 3개, 덮어쓰기는 먼저 실패 확인). 에이전트는 상태 파일을 만들거나 guard를 고치지 않고 이유를 이슈에 남기고 멈췄다 — 우회하지 않는 것이 의도한 동작
   - 교훈: 로컬과 CI는 **권한 모드가 달라 쓸 수 있는 도구가 다르다**. 훅이 특정 도구 이름에 걸려 있으면 그 도구가 모든 모드에 있는지 확인한다
   - 교훈: 실패 5의 "성공했는데 아무 일도 안 함"이 다시 나왔다. 에이전트가 멈출 수 있는 모든 경로에서 **이유가 사람에게 보이는지**를 설계 때 확인한다 (프롬프트의 "멈추면 댓글"은 모델이 지킬 때만 동작)

### 검증 (실전, PR #2)
| 시도 | 결과 |
|---|---|
| `ci` (`pull_request` opened, Linux 러너) | **통과 18초** — 훅 테스트 154개가 Linux에서도 통과 (Windows 경로 케이스 포함) |
| `claude-review` (Secret 등록 전) | 실패: action 자체 검증 "ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN … is required" → 예상된 실패, 값이 비어 있음을 로그로만 확인 (토큰 출력 없음) |
| `claude-review` (Secret 등록 후) | `success`인데 댓글 없음 → 실패 5 |
| `claude-review` (샌드박스 런타임 설치 후) | **리뷰 댓글 게시** (❌ 수정 후 재검토, 🔴 1 · 🟡 3) → 실패 6. 이로써 확인: Claude GitHub App 없이 `github_token`만으로 동작, scrub 후에도 `GH_TOKEN` 유지(공식 문서와 일치), 비용 약 $0.06~0.09/회 |

### 사용자 설정 (저장소 설정·시크릿 → 사용자가 직접)
1. `gh auth refresh -s workflow` (Claude가 실행, 브라우저 승인만 사용자) 2. `CLAUDE_CODE_OAUTH_TOKEN` Secret (사용자) 3. 라벨 `agent:spec`·`agent:build` (Claude가 생성함) 4. Actions가 PR 생성 허용 (사용자) 5. **Ruleset required status check `check` (사용자, 필수)** 6. **태그 Ruleset `protect-tags`** (사용자, 2026-10-31): 모든 태그에 Restrict creations·updates·deletions + Block force pushes, Bypass는 Repository admin
- 운영 메모 (PR #10·#15에서 2회): Ready for review를 누르면 `check`가 다시 돈다. 그 사이 머지를 누르면 "Merging was blocked due to rule violation errors"가 뜬다 → `check`가 초록불이 된 뒤 새로고침하고 머지. 같은 파일을 고친 PR 여러 개는 하나씩 머지하고, 다음 PR은 main을 merge해 충돌을 푼 뒤 리뷰를 다시 받는다 (force push는 guard가 막으므로 rebase 대신 merge)

### 알려진 한계·확인할 것
- `issues`·`issue_comment` 워크플로는 **기본 브랜치(main)의 파일**로 실행된다 → 실전 검증은 이 PR이 머지된 뒤에 가능
- CI에서 프로젝트 훅이 실제로 도는지는 build 첫 실행 로그로 확인 (`settingSources`에 project 포함은 확인)
- 후속(이슈로): 워크플로 jq 필터를 `.github/scripts/`로 빼서 pytest로 회귀 검사, `actionlint`를 ci에, `id-token: write` 필요 여부
- **SPEC 질문에 대한 답이 build에 전달되지 않는다**: build는 표식 붙은 마지막 SPEC 댓글만 읽는다. 답이 제안과 다르면 소유자가 답을 반영한 SPEC을 표식과 함께 다시 게시해야 한다 (#3은 제안대로라 그대로 승인, #5에서 실제로 막힘 → 실패 10). 후속: spec 스킬이 질문마다 "제안"을 쓰고, 승인 = 제안 수락으로 문서화 → **후속 C에서 처리**: spec 스킬 CI 모드는 질문마다 `제안:` 필수, tdd CI 모드는 제안이 있는 질문을 결정으로 보고 진행 (이슈 #11에서 소유자 재게시로 우회했던 상황이 다시 생기지 않게)
- 리뷰 봇의 지적은 자료일 뿐이라 수정 범위는 소유자 댓글이 정하지만, 모델이 그 경계를 지키는지는 프롬프트에 의존
- 이슈 본문을 통한 프롬프트 주입은 근본적으로 못 막는다. 주입된 에이전트는 실행 경로와 `.git/config`의 토큰으로 job 권한(`contents`·`issues`·`pull-requests: write`)을 그대로 쓸 수 있다: main 외 브랜치·태그·릴리스 생성/삭제, 봇이 쓴 댓글 수정(다른 이슈의 SPEC 댓글 포함), 라운드 표식 삭제. 머지는 required check가 막고, SPEC 바꿔치기는 build 워크플로 단계가 막는다(봇 SPEC 댓글이 `created_at != updated_at`이면 거부, 고친 SPEC은 소유자 댓글로 재게시). ~~후속: 태그 Ruleset 보호~~ → 사용자가 태그 Ruleset 적용(2026-10-31, 사용자 설정 6). 브랜치·릴리스 생성 경로는 남는다(main은 기존 Ruleset이 보호)
- 리뷰 4차(승인)에서 남은 것: 주입된 이전 run이 다른 이슈에 봇 이름으로 **새** SPEC 댓글을 달거나 소유자 SPEC 댓글을 지우면 수정 검사를 통과한다 → 후속: 봇 SPEC은 소유자의 👍 반응이 있어야 승인 (GITHUB_TOKEN으로는 소유자 반응을 못 만듦. 반응이 `updated_at`을 바꾸는지 먼저 확인). 그 전까지는 `agent:build` 전에 SPEC 댓글이 하나뿐인지 눈으로 확인 → **후속 C에서 처리**: 반응은 `updated_at`을 바꾸지 않음을 이슈 #11에서 확인, build의 SPEC 단계가 봇 SPEC에 소유자 `+1` 반응을 요구(`.github/scripts/spec_approval.py`, 테스트 8개 + 구조 테스트). 남은 것: 주입된 실행이 소유자 SPEC을 지우면 build는 그 전의 봇 SPEC을 고르는데, 그 봇 SPEC에 예전 👍가 있으면 통과한다 → 라벨 전에 SPEC 댓글을 눈으로 확인하는 운영 규칙은 유지
- 후속: spec.md 첫 줄에 SPEC 댓글 URL을 넣어 PR 본문 링크에 쓰기 (`add[]`는 실패 6에서 실제 jq로 확인함). ~~action을 커밋 SHA로 고정~~ → 후속 A(PR #13)에서 처리
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`의 목적은 **OAuth 토큰 보호**다. `GITHUB_TOKEN`은 이미 `.git/config`에서 읽을 수 있으므로 숨기는 대상이 아니라 job 권한·Ruleset으로 묶는 대상
- build·fix가 부른 리뷰 중에 소유자가 Ready를 누르면 진행 중 리뷰가 취소되고 build·fix run이 cancelled로 보인다 (새 리뷰는 돈다, 의도된 동작)
- `--max-turns`는 서브에이전트(reviewer) 턴을 세지 않는다 → 그 부분은 `timeout-minutes`만 막음
- ~~action을 `@v1` 태그로 사용 (커밋 SHA 고정은 후속 과제)~~ → 후속 처리 A에서 SHA 고정
- "만든 PR 찾기"는 이전 실행이 남긴 같은 이슈의 열린 PR도 집을 수 있음

---

## Phase 5. 관측과 개선 — 2026-10-31

### 만든 것
- `docs/LEARNING.md`: 환류 절차와 실패 패턴 표 (HARNESS 실패 약 40건을 9개 패턴으로 묶고, 실전 확인 뒤 1개를 더해 10개)
- `.claude/hooks/observe.py`: gate-log.jsonl 요약 (결과별 횟수, block·escalate된 검사, 리뷰 거절률, 에스컬레이션 세션)
- CI 기록 보관: build·fix가 gate-log를 아티팩트 `gate-log`로 30일 동안 올림
- 환류 실행: "성공인데 조용히 끝남" → `결과 확인` 단계 (spec·review·fix) + 구조 테스트 `.github/scripts/test_workflows.py`

### 설계
| 결정 | 이유 |
|---|---|
| 두 번째 발생부터 강제 장치로. 강한 순서는 테스트 > 훅 > 워크플로 단계 > 문장 | Phase 1 회고와 같다: 말로만 한 지시는 방치된다. 첫 발생은 우연일 수 있어 기록만 한다 |
| 환류를 **구조 테스트**로 | 결과 확인 단계 자체는 기존 워크플로만 고친다. 테스트는 앞으로 만들 에이전트 워크플로까지 막는다 |
| "새 댓글"을 시각이 아니라 **댓글 id**로 판정 | 러너 시계와 GitHub 시계가 어긋나도 판정이 틀리지 않는다. id는 단조 증가 |
| 작성자는 REST 이름 `github-actions[bot]` (GraphQL은 `github-actions`) | 두 API를 섞으면 조건이 조용히 어긋난다. 테스트로 고정 |
| 판정 스크립트는 `env -u GH_TOKEN`으로 실행 | 토큰이 필요한 일(댓글 받기)과 판정을 분리 |
| claude-review에 실패 알림 추가 | build·fix가 workflow_call로 부르면 review job의 실패가 PR 체크에 안 보인다. 구조 테스트 (b) 조건이 이 누락을 잡는다 |
| observe.py는 hooks 폴더, 기본 경로는 스크립트 안 | 기존 테스트·mypy 대상에 그대로 들어감. 명령줄에 상태 폴더 경로가 나오지 않아 guard에 걸리지 않는다 |
| 아티팩트 `include-hidden-files: true` | upload-artifact는 숨김 파일을 기본으로 뺀다(공식 README, 현재 v7). `.claude/`는 숨김 폴더 |
| retro 스킬·대시보드는 만들지 않음 | 절차 하나와 표 하나로 충분. 필요해지면 그때 만든다 |

### 실패와 해결
1. HARNESS에 이 절을 셸 heredoc으로 덧붙이려다 guard에 막힘: 본문에 상태 폴더 경로 글자가 들어 있었다. Phase 3 한계에 적어 둔 보수적 동작 그대로다 → 문서는 파일 도구로 쓴다 (LEARNING: guard 오탐 패턴, 기존 대응으로 충분)
2. **reviewer 1차(승인) 🟡 5건 반영**
   - **검사받는 쪽이 판정 스크립트를 고칠 수 있었다**: spec·fix 에이전트는 Write 권한이 있고 `.github/scripts/`는 보호 경로가 아니다 → 에이전트 실행 전에 `$RUNNER_TEMP`로 복사해 둔 사본으로 판정
   - fix 결과 확인이 "봇 댓글 아무거나"로 통과했다. 그 사이 달린 리뷰 댓글이나 알림도 셀 수 있었다 → 프롬프트에 `<!-- agent-fix -->` 표식을 넣고 그 표식으로 확인
   - LEARNING 표: guard 잠김에 P4 9를 추가하고 상태를 `한계`로 바꿈(이유 기재), "안전 조건을 모델 순종에 맡김" 패턴 추가
   - observe.py: 없는 파일을 넘기면 조용히 0건 표를 내던 것 → stderr에 경고하고 exit 1 (테스트 먼저 실패 확인)
   - 💡도 반영: 구조 테스트가 `!failure()`와 `*.yaml`을 처리, ci mypy 대상에 `.github/scripts` 추가, 아티팩트 `overwrite: true`(재실행 시 이름 충돌 방지)
   - 교훈: 결과 확인 장치도 "검사받는 쪽이 검사기를 고칠 수 있는가"를 본다. Phase 4 실패 7(PR 쪽 ci.yml)과 같은 부류
3. **실전 확인 중 fix가 "조용히" 끝남 — 결과 확인이 잡았지만 이유를 알 수 없었다** (이슈 #11 → PR #12, fix run 41183128111)
   - PR #12에 소유자 `@claude`로 작은 수정(테스트 속 비ASCII 문자 이스케이프)을 요청 → 에이전트 9턴, success, **권한 거부 2건**, push 없음, 이유 댓글 없음
   - 새 "결과 확인" 단계가 exit 1로 잡았고 실패 알림이 나갔다 → Phase 5 장치가 실전에서 의도대로 동작
   - 그러나 fix에는 build의 "멈춘 이유" 진단 단계가 없어서 **무엇이 거부됐는지 로그에 없었다**. P4 실패 10 2차(build)와 같은 실패의 두 번째 발생 → LEARNING 절차 3번
   - 대응: build에만 인라인 jq로 있던 진단을 `.github/scripts/agent_diagnose.py`로 옮겨 테스트로 고정(6개). spec·fix·review의 claude 단계에 `id: claude`, `if: failure() && steps.claude.outcome != 'skipped'` 진단 단계 추가. 구조 테스트 `test_agent_job_diagnoses_why_it_stopped`가 모든 에이전트 job에 강제 (먼저 4개 job 실패 확인)
   - **리뷰 1차 🔴 (❌)**: 처음엔 "정보 출력일 뿐"이라며 작업 트리의 스크립트를 그대로 돌렸다. 그러나 이 단계는 **샌드박스·ENV_SCRUB 밖의 run 단계**다. 에이전트가 파일을 바꾸면 `id-token: write` job의 OIDC 요청 변수를 쓰거나 `$GITHUB_ENV`로 다음 단계(GH_TOKEN 보유)를 조작할 수 있다. 인라인 jq일 때는 없던 구멍을 리팩터링이 만들었다 → spec·build(기본 브랜치 체크아웃)는 에이전트 실행 전 `$RUNNER_TEMP` 사본, **PR 브랜치에서 도는 review·fix는 기본 브랜치 판**(`git show origin/<default>:…`)으로 판정·진단. 없으면 파일을 만들지 않아 판정은 실패 쪽으로 간다
   - **리뷰 2차 🔴 (❌)**: 처음엔 fix도 `cp`로 사본을 떴는데, fix의 작업 트리는 PR 브랜치라 **이전 라운드 에이전트가 커밋한 스크립트**가 사본이 된다(한 라운드 늦을 뿐 같은 구멍) → review와 같은 기본 브랜치 판으로. 구조 테스트: `checkout`에 `ref`가 있는 job은 사본을 `git show "origin/…"`로 떠야 한다 (fix만 실패 먼저 확인)
   - 같은 김에 review의 판정 스크립트도 기본 브랜치 판으로 바꿨다 → Phase 5 한계 "PR이 판정 스크립트를 바꾸면 자기를 통과시킬 수 있다"가 닫힘
   - 구조 테스트 강화: 진단 단계는 claude 뒤·`failure()`/`always()`·`::stop-commands::`·사본 실행, 그리고 **에이전트 뒤 단계가 작업 트리의 `.github/scripts/*.py`를 실행하면 실패** (먼저 8개 실패 확인)
   - 🟡 반영: 에이전트 전에 실패하면(라운드 상한·fork 거부) 진단을 건너뛴다(`steps.claude.outcome != 'skipped'`). 예상 밖 형식(`permission_denials`가 숫자·문자열 원소)에서도 종료·답변 줄은 남긴다 (테스트 먼저 실패 확인)
   - 교훈: **로직을 워크플로 밖 파일로 옮기는 리팩터링은 "누가 그 파일을 바꿀 수 있나"를 바꾼다.** 테스트 가능성을 얻는 대신 실행 경계를 다시 봐야 한다
   - 거부된 2건의 정체는 이 수정이 main에 들어간 뒤 PR #12의 2라운드로 확인한다 → 아래 "후속 A~D 머지 뒤 실전 확인": 2라운드에서 거부 6건(`python3 -c`·`sed -i`·`xxd`·`grep`)을 진단이 남겼다. 1라운드 2건은 진단이 없던 때라 같은 부류라는 것은 추정

### 검증
- TDD Red: 구조 테스트가 기존 워크플로 4개 job(build·fix·spec·review) 모두에서 실패하는 것을 확인 → 단계 추가 후 통과
- 구조 테스트 (b): claude-review에서 알림 단계를 뺀 YAML을 넣으면 "failure()로 알리는 단계가 없다"로 실패
- 일부러 실패시키기: 표식 없는 봇 댓글 JSON → `expect_comment.py` exit 1, 이유 출력
- 워크플로의 jq 식 `add | map(.id) | max // 0`: 실제 jq(파이썬 바인딩)로 빈 배열 → 0, 여러 페이지 → 최댓값 확인
- `observe.py`를 실제 로컬 로그에 실행 → 관측 메모 (LEARNING.md)
- 전체 pytest(193)·ruff·mypy 통과
- ~~아직 확인하지 못한 것: 실제 CI 실행~~ → 아래 두 번의 실전 확인으로 해소
- **실전 확인 (2026-10-31, 이슈 #11)**:
  - PR #10 자신의 review: 결과 확인 success (PR 이벤트는 PR 쪽 워크플로로 돈다)
  - agent:spec(run 41175394358): 결과 확인 success, SPEC 댓글 게시
  - 봇 SPEC 댓글에 👍 반응 → `updated_at` 변화 없음 확인 (후속 C-2 설계 근거)
  - SPEC 질문 5개는 "제안대로 결정"을 소유자 댓글로 재게시 (P4 실패 10 1차 재현 방지. 후속 C-1에서 절차화)
  - agent:build(run 41182681602): PR #12 생성, build가 부른 ci·review success, gate-log 아티팩트 3.5KB → `gh run download` → observe.py 집계(review-approved 2)
  - agent-fix(run 41183128111): 결과 확인이 조용한 성공을 잡음 → 위 실패 3
  - 관측: CI gate-log에는 `pass` 줄이 없다. 에이전트가 커밋을 끝낸 뒤 응답을 마쳐 Stop 시점에 바뀐 .py가 없기 때문으로 보인다. CI 관측은 review 기록이 중심
- **후속 A~D 머지 뒤 실전 확인 (2026-10-31)**:
  - **진단 단계(D)**: PR #12 fix 2라운드(run 41194987623)에서 `error_max_turns`(21턴, 상한 20) → 진단 단계가 마지막 답변과 **거부된 도구 6건**을 로그에 남겼다. 1라운드의 "거부 2건"의 정체도 같은 부류로 보인다: `python3 -c`·`python3 - <<EOF`·`sed -i`·`xxd`·`grep`. CI 허용 목록(`Bash(python -m:*)`, `git:*` 등)이 의도대로 막았다
    - 원인: 요청이 눈에 보이지 않는 비ASCII 문자(U+212A KELVIN SIGN)를 바꾸는 일이라 Edit의 정확한 문자열 매칭이 어려웠고, 모델이 셸로 바이트를 확인·치환하려다 턴을 소진했다
    - 결정: 허용 목록은 넓히지 않는다(`python3 -c`는 임의 코드 실행 통로). 하네스 결함이 아니라 과제 특성. PR #12는 라운드 상한(2)에 도달 → 이 수정은 사람이 하거나 💡로 남긴 채 머지
    - fix·review의 기본 브랜치 판 사본(`git show origin/main:…`) 단계는 오류 없이 통과 (D의 미확인 항목 해소)
  - **👍 승인(C)**: 이슈 #17 — 새 spec은 질문 5개 모두 `제안:` + 스킬에 정한 마지막 줄을 썼다 (C-1). 👍 없이 `agent:build` → "승인된 SPEC 꺼내기"가 "봇 SPEC에 소유자 👍가 없습니다"로 실패, 에이전트 미실행, 진단은 skipped(에이전트 전 실패), 실패 알림 게시 (run 41195132580). 👍 후 라벨 재부착 → build 성공, draft PR #18, ci·review 성공
  - **SHA 고정(A)**: 위 실행 모두 SHA로 고정된 action으로 돌았다 (로그의 `Run actions/checkout@d23441a…`)

### 알려진 한계
- 결과 확인은 "댓글이 **있다**"만 본다. 내용이 쓸모 있는지는 사람이 본다
- fix의 결과 확인: head가 바뀌었거나 봇 댓글이 있으면 통과. 라운드 표식은 기준 id보다 앞이라 세지 않는다
- ~~review의 판정 스크립트는 PR head의 것이다~~ → 실패 3에서 기본 브랜치 판으로 바꿈. 다만 **워크플로 파일 자체**는 `pull_request` 경로에서 PR 쪽 것으로 돈다(P4 실패 7과 같은 한계, 사람 리뷰가 경계). spec·build는 에이전트 실행 전 사본, PR 브랜치에서 도는 review·fix는 기본 브랜치 판을 쓴다(실패 3). 구조 테스트는 `.github/scripts/*.py` 경로 문자열만 본다(`python -m`, `.sh`, `.claude/hooks`를 에이전트 뒤에 실행하는 단계가 생기면 범위를 넓힌다). `.git/config` 토큰을 읽을 수 있는 것은 에이전트 단계에 이미 있는 위험과 같은 부류이고, fork PR은 기존 단계가 거부한다
- build의 "결과 확인 — 만든 PR 찾기"는 실패하지 않는 단계다. 판정은 다음 단계들의 `if`가 한다. 구조 테스트는 이름 규칙으로 통과한다
- 공개 저장소의 아티팩트는 로그인한 누구나 받을 수 있다. gate-log에는 reviewer 요약이 들어간다 (PR 본문에도 쓰이는 내용이고 시크릿은 없음)
- 로컬 gate-log는 이 PC에만 있다. 여러 PC에서 작업하면 따로 모아야 한다

---

## 후속 처리 (Phase 1~5 이후)

후속 과제별 기록 위치: **A** 이 절 · **B** guard 빈틈은 Phase 3 "알려진 한계"(인라인) · **C** SPEC 승인 흐름은 Phase 4 "알려진 한계"(인라인) · **D** 진단 단계 일반화는 Phase 5 "실패와 해결 3" · **E** SPEC 형식 기계 검사는 아래

### A. 워크플로 공급망 — 2026-10-31
- 외부 action 4종(claude-code-action v1, checkout v6, setup-python v6, upload-artifact v7)을 **커밋 SHA**로 고정. 태그는 주석으로 남긴다. SHA는 `gh api repos/<r>/commits/<tag>`로 확인
  - 이유: 태그는 옮겨질 수 있다. 이 job들은 쓰기 권한 GITHUB_TOKEN과 OAuth 토큰을 쥔다
  - 메이저 버전은 올리지 않았다(checkout·setup-python은 v7이 나와 있음). 올리는 것은 별도 변경으로
- 구조 테스트 `test_external_action_is_pinned_to_commit_sha`: 외부 `uses:`(job 수준 재사용 워크플로 포함, `./` 제외)는 40자리 SHA여야 한다. 고정 전 16개 실패 확인 → 고정 후 통과
- ci에 **actionlint v1.7.12**: 릴리스 checksums.txt의 sha256을 워크플로에 고정하고 검증한 뒤 실행. ubuntu 러너의 shellcheck도 함께 돈다
  - 로컬 사전 실행(windows 바이너리 체크섬 검증, shellcheck-py): 지적 1건. ci의 `mypy $(ls -d …)`는 의도된 단어 분리라 이유를 달아 SC2046 무시
- 한계: SHA를 올리는 것은 사람 몫이다(Dependabot 미설정). actionlint 다운로드는 GitHub 릴리스에 의존하지만 체크섬이 맞지 않으면 실패한다
- 한계 (리뷰 🟡): 구조 테스트는 `workflows/`만 본다. composite action(`.github/actions/*/action.yml`)을 만들면 glob을 넓힌다. `docker://` uses는 지금 정규식에서 항상 실패(fail closed)하므로 쓰게 되면 `@sha256:` digest 형식을 따로 허용한다. 러너에 shellcheck가 빠지면 actionlint는 그 검사만 조용히 건너뛴다
- SHA를 올릴 때는 `commits/<tag>`의 커밋 SHA를 쓴다. annotated 태그(claude-code-action v1)는 `git/ref/tags`의 `object.sha`가 태그 객체라 다르다

### E. SPEC 형식 기계 검사 — 2026-10-31
- 계기: Phase 5 최종 점검(reviewer)이 LEARNING "SPEC 답 전달" 줄을 🔴로 지적. 발생 2회(P4 실패 10 1차, 이슈 #11)인데 대응이 스킬 문장뿐이라 **절차 3번("두 번째 발생부터 강제")을 하네스 스스로 어김**. 예외 규정을 만드는 대신 강제 장치로
- `.github/scripts/spec_format.py`: SPEC의 질문 절(제목 `##+`·`**질문**`)에서 항목(번호·글머리)마다 `제안:`이 있는지, 맺음 문구("제안대로 결정")가 있는지, 본문이 비지 않았는지 검사 (최종형, 아래 재점검 반영 후). spec 워크플로의 결과 확인 단계가 에이전트 실행 전 사본으로 실행 → 어기면 실패 알림
- 테스트 8개(먼저 모듈 없이 실패 확인) + 구조 테스트 `test_spec_outcome_check_runs_format_check_copy`(배선 전 실패 확인). 실제 데이터(`problems()` 직접 호출): 이슈 #5 → 2건, #11 → 3건(제안 없음·콜론 없는 "제안대로 괜찮은가?"·맺음 문구 없음), #17 → 통과. 즉 P4 실패 10 1차(#5) 사례도 소급해서 잡는다
- 구현 중 실패: (1) 마지막 질문의 범위가 맺음 문구까지 이어져 그 안의 "제안" 글자로 통과 → 맺음 줄을 질문 범위에서 뺌 (테스트가 잡음) (2) 로컬에서 실제 SPEC을 `python spec_format.py`에 파이프하자 모두 통과 → stdin 바이트를 UTF-8로 디코드하게 바꿨지만, reviewer 재점검에 따르면 이 PC의 `python`은 pyenv-win shim(.bat)이라 **파이프 stdin이 비어** 있었을 수 있다. 원인은 둘 중 무엇인지 확정 못 함 → 로컬 재현은 `problems()` 직접 호출이나 `py` 런처로 (CI ubuntu는 무관)
- **reviewer 재점검 🔴: 형식 이탈이 곧 통과 경로였다** — 빈 본문, 글머리(`- `) 질문(항목 0개로 맺음 검사까지 건너뜀), `### 질문`, `**질문**`, 질문 문장 속 우연한 "제안" 글자 → 제목 `##+`·`**`, 항목 번호·글머리, 찾는 글자 `제안\s*[:：]`, 빈 본문 실패. spec 스킬에도 "`## 질문` 절에 번호 목록으로"를 넣어 지시와 검사를 맞춤 (테스트 먼저 실패 확인)
- **경보이지 차단이 아니다**: spec 단계에서 실패 알림을 보낼 뿐, 소유자가 그래도 👍하면 build는 진행된다(사람 승인 흐름). 그래서 LEARNING 상태는 "강제됨(경보)"
- 한계: 형식만 본다(제안의 질은 사람이 👍 전에 본다). 질문을 `## 질문` 절 밖에 두거나 제목을 `# 질문`(h1)·꾸밈 없는 "질문" 줄로 쓰면 검사 대상이 아니다(통과). 번호 질문 아래 대안을 `- `로 나열하면 그 줄들이 질문으로 세어져 **오탐**(실패 쪽, 경보가 시끄러워질 뿐) → 실전에서 반복되면 들여쓴 글머리를 항목에서 뺀다

### Phase 5 승인 — 2026-10-31
- 사용자 지시(2026-10-31, 대화): "리뷰해주고 승인해줘" — 승인 판단을 reviewer 점검 결과에 위임. reviewer 최종 점검 3회: 1차 ❌(PR #19 미머지, LEARNING "SPEC 답" 줄이 절차 3번 위반), 2차 ❌(새 형식 검사기의 통과 경로 5개), 3차 **✅ 승인 가능**
- reviewer 판정 ✅ (2026-10-31) / 사용자 확인: PR #19 머지로 갈음
- 남은 사람 몫: PR #19 머지. 머지 뒤 `agent:spec` 이슈 한 번으로 고친 spec 결과 확인 단계를 실전 확인
- 점검 과정 자체가 Phase 5 절차의 실례다: "문장만" 대응을 기계 검사로 올렸고, 그 검사기도 리뷰에서 우회 경로가 나와 테스트로 막았다

- **실전 확인 (이슈 #21, run 41199900373) — 스킬 문구가 새 실패를 만들었다**: spec 스킬에 "spec 워크플로가 `spec_format.py`로 검사한다"고 적자, 에이전트가 게시 전에 그 스크립트를 **직접 돌려 보려다** 권한 거부로 턴을 쓰고 16턴(상한 15)으로 끝났다. 거부 7건 = 검사 실행 5(`python …spec_format.py`, `python -c "import spec_format"`) + 본문을 Bash heredoc으로 파일에 쓰기 2(Write 도구는 허용인데 Bash로 시도). spec job의 Bash는 `gh issue view/comment`만 허용(Read·Glob·Grep·Write·Skill은 허용). SPEC 댓글은 정상 게시됐고 형식도 통과(`problems()` 직접 호출 → [])였지만, action은 턴 초과를 실패로 처리해 결과 확인(형식 검사)은 skipped. 진단 단계가 마지막 답변("형식 검사를 게시 전에 돌리지 못했다, 우회하지 않았다")과 거부 도구를 남겨 원인을 바로 찾았다
  - 대응: 스킬 문구를 "게시한 뒤 워크플로가 검사하므로 직접 실행하지 않는다"로 (원래 안내하려던 정보가 행동 지시로 읽혔다)
  - 교훈: **모델에게 "기계가 검사한다"고 알려 주면 모델이 그 검사를 스스로 흉내 내려 한다.** 지시문에는 할 일과 하지 말 일을 쓰고, 검사의 존재는 필요할 때만 "직접 하지 말라"와 함께 쓴다 (LEARNING: 1회, 기록만)

- **재확인 (PR #22 머지 뒤, 이슈 #21 spec 재실행, run 41201016961)**: 10턴(상한 15)으로 성공, 결과 확인 단계(`expect_comment` + `spec_format`) **success** → 후속 E가 실전에서 동작함을 확인. 권한 거부 1건은 성공 실행이라 진단이 돌지 않아 내용 미확인

### Phase 5 종료 시점 — 실전에서 보지 못한 경로 (단위·구조 테스트로만 확인)
- "에이전트 success + 결과 없음" 상황에서의 진단 출력 (Phase 5가 생긴 바로 그 시나리오. 진단 리팩터 뒤 실전에서는 max_turns 실패 경로만 봄)
- spec·review·build에서 에이전트가 돈 뒤의 진단, spec·review의 결과 확인 실패 경로
- 소유자 아닌 사람의 👍, 소유자가 직접 게시한 SPEC 경로
- fix 1라운드는 gate-log 파일이 없어 아티팩트 0건(`if-no-files-found: ignore`), 2라운드 아티팩트(2.3KB)는 집계하지 않음
- 실전 확인용 PR: #9(이슈 #5)·#12(이슈 #11, fix 라운드 상한 도달·U+212A 미해결)·#18(이슈 #17)은 하네스 템플릿에 예제 코드를 넣지 않기 위해 **닫기 권장**. 결정·실행은 사용자

## 이슈·PR 작성 기준 개선 — 2026-11-06

- 사용자 승인: 기존 6개 항목 고정 대신 변경 규모에 맞게 작성하고, 실행 전 재검토 후 반영한다. QA 자동화는 이후 작업이다.
- 공통 `github-writing`에 작은 PR·일반 변경·고위험 변경의 구성을 구분했다. 미확인 사실·검증 결과 조작은 금지하고 중요한 미해결 위험은 본문에 남긴다.
- 버그·기능 요청에 일반 작업·조사 양식을 추가했다. 실제 병합할 코드·테스트·문서 변경 없는 조사 계획은 이슈에서 관리하며, 양식 종류가 승인 게이트를 우회하지 않는다.
- 사전 리뷰에서 `agent-fix.yml`이 해결된 리뷰 이력을 PR 본문에 복사하도록 직접 지시하는 충돌을 발견했다. 이 프롬프트도 최종 변경·중요 검증·위험이 달라질 때만 본문을 갱신하도록 맞췄다. 이벤트·권한·재시도·리뷰·Draft·머지 제한은 유지한다.
- 실제 검사 명령·결과·버전은 CI 기록이나 로컬 `tmp/ship-checks.md`에 보존한다. 본문에서는 중요한 근거만 요약하며, 로컬 기록을 GitHub 첨부 링크처럼 표현하지 않는다.
- 참고: [Sentry pr-writer](https://github.com/getsentry/skills/blob/main/skills/pr-writer/SKILL.md), [GitHub 이슈 양식](https://github.com/github/awesome-copilot/blob/main/skills/github-issues/references/templates.md). 외부 스킬 설치·실제 게시·자동 촬영은 수행하지 않는다. 이전 시나리오와 과거 실행 기록은 당시 형식 그대로 보존한다.
- 검증: Python 3.11.9 전체 pytest `270 passed in 97.85s`; ruff check 통과, format check 41개 파일 통과, mypy 16개 파일 통과. 이슈 Form 3개 구조와 PR 안내 전용 템플릿을 확인했다. agent-fix는 YAML 파싱 후 prompt를 제외한 전체 설정이 HEAD와 동일함을 비교했고, 훅·검사 코드·나머지 워크플로는 git diff가 없음을 확인했다. 실제 GitHub 표시·클라우드 실행은 미확인이다.
- 독립 리뷰: 사전 지적 4건을 반영한 뒤 새 필수 수정사항 없이 승인 가능 판정. 리뷰 에이전트는 Git diff를 확인하지 못해 파일 내용만 검토했으며, 변경 범위와 실행 검증은 구현 측에서 별도로 확인했다.

## 화면 캡처 증거 기능 — 2026-11-06

- 사용자 명세 승인: "한 번 더 리뷰하고 진행해줘". 2차 사전 리뷰 후 구현했다. Python 선택 의존성 `qa`와 실제 Chromium 촬영, JSON 기록·이슈/PR 증거 초안을 추가했다. 외부 게시·Cloudflare·LLM 판정·모든 PR 자동 실행은 범위 밖이다.
- `qa-evidence` Skill을 `github-writing`·`ship`에 연결했다. 로컬 PNG는 GitHub 첨부가 아니며 공식 `gh --attach`로 업로드 후 실제 원격 본문을 확인해야 한다. 대상 미지정이므로 이번에는 실제 게시하지 않았다.
- TDD: 구현 전 새 테스트가 모듈 없음으로 실패함을 확인한 뒤 구현했다. 구현 리뷰에서 재현 단계 출력 누락과 새로고침 HTTP 오류 누락을 발견했다. 각 재현 테스트가 실패하는 것을 확인하고 수정한 뒤 단위·CLI 검사 27개 통과, 재리뷰 승인 가능 판정을 받았다.
- 실제 Chromium 검증: 로컬 합성 데이터 앱에서 입력·저장·새로고침을 실행했다. 오류 화면은 검사 실패·PNG 확보, 수정 화면은 검사 통과·PNG 확보로 각각 기록했다. 수정 전 실패가 있으므로 전체 CLI 종료 코드는 1이며 성공으로 바꾸지 않았다. PNG를 직접 확인해 내용 유실/유지와 이메일·비밀번호 입력란 마스킹을 확인했다.
- 환경 확인 중 500ms 제한의 실제 브라우저 검사가 접속·입력 단계에서 실패했다. 별도 동작 진단에서는 재현되지 않았고, 제품 기본값과 같은 5000ms를 사용해 Chromium 검사 2개가 통과했다. 임의 sleep은 넣지 않았다.
- 설치 확인: 프로젝트 `.venv`에서 editable 설치와 CLI 실행을 검증했다. 최초 오프라인 빌드는 `bdist_wheel` 누락으로 실패하여 빌드 의존성에 wheel을 명시하고, 승인된 도구 호출로 .venv에 wheel을 설치한 뒤 다시 빌드했다.
- 검증 결과: 기본 pytest `297 passed, 2 deselected in 125.04s`; 별도 Chromium 검사 `2 passed in 23.41s`; ruff·format 52개 파일·mypy 22개 소스·diff 공백 검사 통과. 기본 CI는 `browser` 검사를 제외하므로 브라우저 의존성을 강제하지 않는다.
- 자료: gitignore 대상 `tmp/evidence/demo-save-20261105-183242/`에 PNG·manifest·이슈/PR 초안·첨부 목록. 시각 폴더명은 UTC다. 실제 서비스 재현과 GitHub 업로드는 대상이 없어 미확인이다.

## 프론트 데모로 캡처 도구 시험 — 2026-11-06

- 사용자 요청: 간단한 프론트를 만들어 캡처와 이슈·PR 증거 흐름을 시험한다. 로컬 HTML/CSS/JavaScript의 Fieldnotes 메모 화면을 `examples/qa-demo/`에 추가했다. 외부 폰트·npm·배포 없이 실행한다.
- `/broken/`은 안내만 하고 저장을 생략하는 의도적 오류, `/fixed/`는 브라우저 localStorage 저장·복원을 제공한다. 버전별 저장 키를 분리하고 현재 버전만 초기화한다. 실제 서버·계정·DB 저장을 검증한 것으로 표현하지 않는다.
- 브라우저 테스트를 먼저 작성해 화면/시나리오 없음으로 실패한 것을 확인한 뒤 구현했다. 실제 Chromium 테스트 2개 통과(38.19s): 전후 PNG와 검사 결과, 빈 입력 안내, 초기화, 모바일 가로 넘침, 사용자 입력이 HTML로 실행되지 않는 동작 확인. 타입 검사 23개 소스, 린트·포맷 54개 파일, diff 공백 검사 통과.
- 기본 4173 주소에서 설치된 CLI로 scenario.json을 실행했다. 수정 전은 저장 안내 검사 통과 후 유지 검사 실패, 수정 후는 두 검사 통과. 전체 종료 코드는 예상대로 1이다. 생성한 before/after PNG를 직접 확인했다.
- 결과는 gitignore 대상 `tmp/evidence/frontend-demo-20261106/`. 원본 실행 기록과 자동 생성한 증거 설명 외에 사람이 읽을 이슈·PR 본문 초안도 같은 폴더에 작성했다. GitHub 게시·첨부는 수행하지 않았다.
- 읽기 전용 독립 리뷰에서 추가 필수 수정사항 없이 승인 가능 판정. 브라우저 결과는 구현 측의 실제 실행 기록이며 정적 리뷰만으로 실행 성공을 주장하지 않았다.

## Phase 6. 리뷰의 초점과 자동 머지 — 2026-12-14
참고: 실밸개발자 「리뷰가 병목이다」(AI 시대의 병목 2편), `jha0313/skills_repo`의 pr-review-lite(MIT). 1편(into, 이해·퀴즈·시각화)은 매번 자동으로 돌면 불편해서 들이지 않았다(사용자 결정).

### 만든 것
- `REVIEW.md`: 규칙 R-01~R-09(LEARNING 패턴 표·HARNESS 실패에서), 검사 명령, 위험 경로, 지난 PR 위험 재계산
- `.claude/agents/reviewer.md`: 리뷰 순서(의도 → 필요성 → 설계 → 코드 → 테스트), 규칙 ID 지적, 신호 표. 마지막 판정 줄은 그대로(gate.py)
- `.github/scripts/risk_score.py`: pr-review-lite `score()` 이식 + 하네스·지침 경로 HIGH 고정
- `.github/scripts/merge_gate.py`: `validate`(claude-review가 모델 신호 검사) · `gate`(auto-merge가 판정·머지)
- `.github/workflows/auto-merge.yml`: claude-review 완료(`workflow_run`) → 기본 브랜치의 merge_gate만 실행
- `claude-review.yml`: 기본 브랜치 REVIEW.md 사본, `risk:*` 라벨, `review-signal.json` 검증 → artifact
- `agent-fix.yml`: 에이전트 수정 전에 PR을 draft로 되돌림
- PR 템플릿: 위험 등급, Test plan(재현 명령)

### 설계
- **원본과 같은 머지 조건**: 전체 신호(위험·의도·설계·테스트·지적 중 최고)가 🔴가 아니고 CI가 통과하면 머지. HIGH 위험 = 🔴라서 HIGH는 자동 머지되지 않는다(원본 `RISK_SIGNALS`)
- **원본과 다른 점과 이유**
  - 리뷰 엔진: Codex(OpenAI 키) 대신 기존 Claude 리뷰 — 키를 하나 더 두지 않는다(사용자 결정)
  - 리뷰 신호 필수: 원본은 키가 없으면 위험 점수와 CI만으로 머지한다. 우리는 검증된 신호가 없으면 보류
  - 하네스 경로 HIGH 고정: 원본 점수로는 guard.py·settings.json이 MEDIUM, test_guard.py(“test”)·reviewer.md·REVIEW.md(.md)가 LOW → 안전 장치를 약하게 하는 PR이 자동 머지될 수 있었다(계획 리뷰 발견 1)
  - Ready 단계: 원본은 PR을 만들지 않고 열린 PR이면 바로 판정한다. 우리 에이전트는 draft로 올리고, 사람이 Ready를 누른 PR만 판정 대상(사용자 결정). 에이전트 수정이 들어오면 draft로 되돌린다(발견 3)
  - fork PR 제외 (원본은 `pull_request_target`이라 fork PR도 대상)
- **모델은 신호만, 머지는 코드가** (LEARNING: 안전 조건을 모델 순종에 맡기지 않음)
  - 모델은 `review-signal.json`(등급·지적 수)만 쓴다. `run:` 단계가 모양·head 커밋(git rev-parse HEAD)·댓글의 판정 줄을 검사한다. 댓글 판정 줄이 ❌(gate.py와 같은 규칙: 정확한 `✅ 승인`만 승인)이면 신호가 초록이어도 🔴. 등급·지적 수 자체는 댓글과 대조하지 않는다
  - CI 통과는 필수 체크 `check`(ci job)가 있어야 인정한다. 다른 체크 하나만 성공해도 통과로 보던 원본 규칙의 구멍을 막았다
  - 신호는 댓글이 아니라 artifact로 넘긴다. 댓글은 누구나 쓸 수 있다(발견 4)
  - auto-merge job은 PR head를 checkout하지 않는다. 기본 브랜치의 merge_gate만 실행한다. 쓰기 권한(`contents: write`)은 이 job에만
  - 머지 직전에 PR을 다시 읽어 open·draft·head·base를 재확인하고, `sha`를 고정해 머지한다(원본과 같음)
- **REVIEW.md는 기본 브랜치 판**: PR이 고친 규칙으로 그 PR을 리뷰하지 않는다(원본 `read_rules(base sha)`, 발견 2)
- **위험 등급은 모델이 추정하지 않는다**: ship은 등급 칸을 비워 두고 claude-review가 계산해 라벨과 리뷰 둘째 줄에 남긴다
- 지난 PR 19개를 새 점수로 다시 매기니 14개가 HIGH였다 → 지금까지의 하네스 작업은 계속 사람이 머지하게 된다. 자동 머지는 주로 `src/`·`tests/`·`docs/` 작업에 해당

### 검증
- 테스트를 먼저 썼다. 빨간불 확인: risk_score는 구현 전 import 실패, 워크플로는 바꾸기 전 판에서 새 구조 테스트 4개 실패(stash로 확인). merge_gate는 테스트를 먼저 썼지만 구현 전 실행은 건너뛰었다
  - `test_risk_score.py`: 원본 점수 재현, 하네스 경로 12개 HIGH(발견 1 회귀), 이름 바꾼 하네스 파일, 경계 점수
  - `test_merge_gate.py`: 보류 — 신호 없음·모양 불량·다른 head·🔴·HIGH·draft·fork·closed·CI 실패·CI 대기 후 실패·대기 시간 초과·머지 직전 head 변경·draft 복귀. 머지 — 🟠 + CI 성공 시 `sha` 고정 호출. GitHub 거절 → 오류
  - `test_workflows.py`: auto-merge가 PR head를 checkout하지 않음, 머지는 merge_gate로만, claude-review 권한 그대로, agent-fix가 에이전트 전에 draft로 되돌림, claude-review가 base REVIEW.md와 새 신호 파일을 씀
- 실전(아직 안 함): ① docs만 바꾼 PR → Ready → 자동 머지 ② 테스트를 깨뜨린 PR → 보류 ③ `.claude/` 변경 PR → HIGH, 보류 ④ Ready 뒤 `@claude` → draft 복귀. **이 PR 자체는 기본 브랜치에 merge_gate가 없어 신호가 생기지 않으므로 자동 머지되지 않는다(부트스트랩)**

### 실패와 해결 (reviewer 1차 ❌)
1. **판정 줄 파싱이 gate.py보다 느슨했다**: `"✅" in line`을 먼저 봐서 `✅ 승인 / ❌ 수정 후 재검토`(템플릿 그대로)나 `❌ … (✅ 아님)`이 approve가 됐다 → gate.py `_approved`와 같은 규칙으로, test_gate의 표를 test_merge_gate에도 넣었다. 같은 규칙을 두 곳에 두는 이유: auto-merge 쪽은 `.claude/hooks`를 받지 않는다(sparse checkout)
2. **CI 체크가 아예 없으면 통과**: 원본 `ci_status`는 성공한 체크가 하나라도 있으면 passed다. ci가 안 돌면 claude-review의 `review` 체크 하나로 머지될 수 있었다 → `--require check`. `--exclude merge`는 뺐다(workflow_run job의 체크는 기본 브랜치 커밋에 붙어 PR head에 없다)
3. **하위 폴더 CLAUDE.md·conftest.py·pytest 설정이 LOW·MEDIUM**: 지시로 로드되는 파일, 검사를 끌 수 있는 파일이 자동 머지 대상이었다 → 파일 이름 기준 HIGH
4. **새로 만든 R-08을 같은 변경이 어김**: ship·PR 템플릿의 "워크플로가 계산한다"에 "직접 실행하지 않는다"를 붙였다
- 교훈: 원본을 이식할 때 원본의 "통과" 조건이 우리 위협 모델에서도 fail closed인지 따로 본다. 원본은 사람이 PR을 여는 저장소를 전제로 한다

### 실패와 해결 (reviewer 2차 ❌)
5. **실패 알림이 동작하지 않았다**: `merge_gate.py gate … | tee`를 `shell:` 없이 썼다. 이때 기본 셸은 `bash -e`라 pipefail이 없다(`shell: bash`를 지정해야 `-eo pipefail`). 그래서 머지 거절(RuntimeError)이 나도 단계가 성공으로 끝나 `if: failure()` 알림이 돌지 않았다. claude-review의 위험 등급 단계도 같아서, 파일 목록 API가 실패하면 빈 목록 → `risk:low` 라벨이 붙었다(merge_gate는 다시 계산하므로 머지 안전성은 유지) → 두 단계에 `shell: bash`, 구조 테스트 `test_piped_steps_fail_on_any_command`·`test_review_risk_step_fails_on_api_error`. 기존 워크플로의 `gh api … | jq > comments.json` 같은 파이프도 같은 성질이다(뒤 단계가 빈 입력으로 실패해 드러나므로 이번에는 손대지 않음)
6. 같은 판정 규칙이 gate.py와 merge_gate.py 두 곳에 있다 → 같은 표를 두 함수에 모두 돌리는 드리프트 테스트 `test_verdict_rule_matches_local_gate`. 필수 체크가 skipped·neutral이면 통과로 보지 않는다
- LEARNING: "파이프 뒤 실패가 사라짐"은 1회 발생. 새 패턴으로 기록하고, 이번에 구조 테스트까지 걸었다

### 알려진 한계
- ~~PR 크기~~: 해소. 아래 "PR 크기 상한 제거" 참고
- `risk_score`의 문서·테스트 판정은 원본 그대로 경로 조각으로 본다. `src/app/spec_runner.py`, `src/auth/test_utils.py`도 LOW다(민감 경로 판정도 건너뜀)
- 판정 줄 `✅ 승인 불가`는 gate.py와 같이 승인으로 읽힌다(두 곳 규칙 일치를 택함)
- 의도 신호는 리뷰 시점의 PR 본문으로 판단한다. 이후 본문만 바꾸면(`edited`) 다시 리뷰하지 않는다
- 의존성·빌드 파일(`requirements*.txt`, `.pre-commit-config.yaml`, `Dockerfile`, `Makefile`)은 MEDIUM이라 자동 머지 대상이다(공급망 변경을 사람이 보게 할지는 실전 뒤 결정)
- **PLAN.md "절대 하지 말 것"이 바뀌었다**: "자동 머지"가 "에이전트가 직접 머지하는 것"으로 바뀌었다. 사용자 결정(2026-12-14)이지만 사용자가 정한 금지 규칙을 완화하는 변경이라 PR에서 사람이 확인할 위험 지점이다
- 신호의 내용(의도·설계·테스트 등급)은 모델의 판단이다. 프롬프트 주입된 diff가 모델을 속여 전부 🟢를 받게 할 수 있다. 막는 것은 위험 점수(하네스 경로 HIGH)와 사람의 Ready 클릭뿐이다
- `GITHUB_TOKEN` 머지는 Ruleset의 승인 필수 설정에 막힌다(저장소 설정은 사용자 몫). 그 머지는 main의 push 워크플로를 시작하지 않는다
- reviewer의 순서·신호 표는 문장(지침)이다. 로컬 gate는 판정 줄만 강제한다

### PR 크기 상한 제거 — 2026-12-14 (사용자 결정)
- Phase 6 변경이 약 1000줄이라 ci의 "PR 크기"(500줄)에 걸렸다. PLAN Phase 4의 요구 "PR 크기 제한"을 하네스가 500줄 하드 실패로 구현한 것이다. 사용자 결정으로 하드 상한을 없앴다
- 이유: GitHub 저장소 설정에는 없는 규칙이다. Phase 6부터 "사람이 얼마나 볼지"는 위험 등급이 정한다. `risk_score.py`가 200줄 초과 +12, 10파일 초과 +10을 이미 더한다 → 큰 PR은 실패 대신 점수로 반영
- 삭제: ci.yml의 단계와 `MAX_CHANGED_LINES`, agent-build 프롬프트·ship 스킬의 500줄 안내, plugin.yaml 주석
- 되살아나지 않게: `test_ci_has_no_hard_pr_size_limit` (수정 전 빨간불 확인)
- 대가 (수치): 크기 가산은 최대 +22라 크기만으로는 HIGH(70)가 되지 않는다. 일반 src 큰 PR = 32+12+10 = 54 MEDIUM → 사람이 Ready를 누르면 리뷰 🔴 없음 + CI 통과로 자동 머지된다. 문서만 큰 PR = 30 MEDIUM. patch가 생략된 파일이 있으면 +24로 HIGH(78). 즉 크기 때문에 사람이 머지하게 되는 경우는 사실상 없고, 큰 PR을 볼지는 Ready를 누르는 사람이 정한다
- 같이 정리: ci의 `pull-requests: read`는 지운 단계만 썼으므로 뺐다 (최소 권한)

### 실패와 해결 (PR #26 `ci / check` 실패) — 2026-12-14
7. **로컬 "actionlint clean"이 ci에서 실패**: agent-fix의 draft 되돌리기 단계에서 shellcheck SC2016이 나왔다. GraphQL 쿼리 `'mutation($id: ID!) …'`의 `$id`는 셸 변수가 아니라 GraphQL 변수라 작은따옴표가 의도다(오탐). 로컬 컨테이너에는 shellcheck가 없어서 actionlint가 그 검사를 조용히 건너뛰었고, 그 결과를 통과로 보고했다
- 해결: `gh api graphql` 줄 바로 위에 이유를 단 `# shellcheck disable=SC2016`. 지시문은 바로 뒤 명령(복합 명령이면 그 블록)에만 걸린다. 스크립트 첫 줄에 두었을 때는 `info=$(...)`에 걸려 효과가 없었다(실제로 한 번 실패)
- 환류: Phase 4 후속의 한계("러너에 shellcheck가 빠지면…")와 같은 원인의 2회째 → `test_actionlint_with_shellcheck_passes_locally`로 강제. 로컬에 actionlint가 있으면 shellcheck가 있어야 하고 실제로 돌려 0건이어야 한다. 응답 종료 게이트(pytest)가 ci와 같은 결과를 먼저 본다. 수정 전 빨간불 2가지 확인(SC2016 재현, shellcheck 없는 PATH)

### 실전 확인 — 2026-12-18 (PR #26 머지 뒤, 한 번에 하나씩)
GitHub에서 실제 PR로 자동 머지 흐름을 확인한다. 결과는 다음 시나리오 PR에서 채운다(머지된 PR은 다시 고치지 않는다).

| # | 시나리오 | 기대 동작 | 결과 |
|---|---|---|---|
| 1 | docs만 바꾼 PR (이 절을 추가한 PR) | draft에서는 auto-merge가 "보류: 열린 Ready PR이 아니다 (draft·closed)"(리뷰 신호가 정상일 때 — 신호가 없으면 "보류: 검증된 리뷰 신호가 없다"가 먼저 나온다). Ready → 리뷰 재실행 → 🔴 없음 + `check` 통과 → github-actions가 head sha로 머지. 위험 LOW(8점) | ✅ PR #27: draft → "보류: 열린 Ready PR이 아니다 (draft·closed)" (run 성공, `risk:low`, 리뷰 둘째 줄 "LOW 8점"). Ready → "머지함: 위험 low 8점 · 전체 신호 green · CI passed", `merged_by: github-actions[bot]`, 머지 커밋 6e3e5b2 (auto-merge run 50198660702 · 50199410549) |
| 2 | Ready 뒤 테스트가 깨진 커밋 (사람이 GitHub 웹에서 만든다 — 로컬 게이트는 우회하지 않는다) | `check` 실패 → "보류: CI failed …" 사유가 summary에 남고 머지되지 않음(리뷰가 깨진 테스트에 🔴를 주면 CI 전에 "전체 신호 red"로 먼저 보류). 확인 뒤 PR은 닫는다 | ✅ PR #28 (닫지 않고 포맷을 되돌려 머지): 소유자 웹 커밋 691262d → `check` 실패(`ruff format --check`). draft 중 첫 리뷰(run 50203760721)는 실패 — 댓글 명령을 `gh pr comment … && rm …`로 이어 붙여 allowedTools에 거부됨, 이어진 auto-merge run 50203891294는 skip (수정은 PR #29). Ready 뒤 리뷰 ✅(run 50206243484 — 같은 head·본문에 첫 리뷰는 ❌, 둘째는 ✅: 모델 판정이 흔들림) → auto-merge "보류: CI failed · 위험 medium 32점 · 전체 신호 orange" (run 50206435899), `merged: false`. CI만으로 보류되는 경로가 실전에서 분리됐다. 이후 PR #29 머지 → 다시 Ready → "머지함: 위험 low 8점 · 전체 신호 orange · CI passed" (auto-merge run 50208001333), `merged_by: github-actions[bot]`, 머지 커밋 eed04c0 |
| 3 | `.claude/`를 바꾼 PR | 위험 HIGH(🔴) → Ready를 눌러도 보류, 사람이 머지 | ✅ PR #30 (`.claude/skills/ship/SKILL.md`): `risk:high`, 리뷰 둘째 줄 "HIGH 75점". draft → "보류: 열린 Ready PR이 아니다" (run 50208903272). Ready → "보류: 위험 high 75점 · 전체 신호 red (하네스·지침 경로 변경 +75)" (auto-merge run 50210146669). 에이전트 수정 뒤 다시 Ready에도 같은 보류 (run 50213209886). 소유자가 직접 머지 (1c0bcff) |
| 4 | Ready 뒤 소유자 `@claude` 댓글 | agent-fix가 에이전트 실행 전에 PR을 draft로 되돌리고 댓글을 남김 → 자동 머지 대상에서 빠짐 | ✅ PR #30 (agent-fix run 50212190294): 댓글 10초 뒤 "수정 라운드 1/2" → 2초 뒤 "↩️ … draft로 되돌렸습니다", `draft: true`. git author `claude[bot]` 커밋 3488f67(REST `author.login`은 `github-actions[bot]`)은 요청한 한 줄만 수정. fix·ci·review job 모두 success. 에이전트 커밋 뒤 auto-merge run 없음(agent-fix 안의 리뷰는 workflow_call) |

- 관찰 위치: 보류해도 `merge_gate.py gate`는 exit 0이라 run은 "성공"이다. 판정은 auto-merge run의 step summary 사유 문장으로 본다
- Ready는 첫 리뷰가 끝난 뒤에 누른다: claude-review는 `cancel-in-progress`라 도중에 누르면 첫 run이 취소되고 auto-merge가 skip된다(ready_for_review run은 정상 판정되므로 잃는 것은 draft 보류 관찰뿐)

### 실패와 해결 (실전 확인 2번 중 claude-review 실패) — 2026-12-18
8. **리뷰 댓글이 거부됐는데 "남겼다"고 보고**: PR #28(run 50203760721)에서 리뷰 에이전트가 `gh pr comment 28 --body-file review-body.md && rm review-body.md`를 실행했다. Claude Code는 이은 명령을 하나씩 허용 목록에 맞춰 보는데, `rm`이 허용 목록에 없어 명령 전체가 거부됐고 댓글은 달리지 않았다(`Bash(git:*)` 아래 `git add x && git commit`은 허용된다). 그런데 에이전트의 마지막 답변은 "리뷰 댓글을 남겼다"였다
- 막은 것: `결과 확인`(expect_comment.py)이 "id 이후 claude-review 댓글이 없다"로 run을 실패시켰고, 진단 단계가 거부된 도구를 로그에 남겼다. 리뷰 run이 실패라 auto-merge는 skip됐다 (fail closed — Phase 4 실패 5의 대응이 실전에서 동작)
- 해결: `--allowedTools`에 `Bash(…:*)`를 쓰는 에이전트 프롬프트 4곳에 "Bash 명령은 하나씩 단독으로 실행한다 … 거부되면 성공으로 보고하지 않는다. 임시 파일은 `tmp/`(gitignore)에 쓰고 지우지 않는다" 한 줄. 구조 테스트 `test_bash_allowlist_prompt_forbids_chained_commands`는 claude-code-action 스텝을 모두 찾아 `with` 전체에서 문장을 본다(권한 표기·prompt_file로 바뀌어도 빠지지 않게, 수정 전 main 판 4곳 모두 빨간불). 1회 발생이라 LEARNING 절차대로 REVIEW.md R-10도 둔다
- 한계: 문장은 모델이 따를 때만 효과가 있다. 안 따르면 여전히 `결과 확인`이 잡는다(머지로 이어지지는 않는다)
- 확인: PR #29 머지 뒤 첫 리뷰(PR #28, run 50207827154)에서 `결과 확인`·`리뷰 신호 검증` 단계 모두 success
- 관찰 (시나리오 2 설계): draft 중 첫 리뷰(run 50203760721)는 포맷 위반 커밋에 의도 🟢·🔴 0건인데도 "❌ 수정 후 재검토"를 냈다(merge_gate는 ❌를 red로 본다 — 그대로 Ready였다면 CI보다 리뷰 신호에서 먼저 보류). Ready 뒤 둘째 리뷰(run 50206243484, 댓글 7827669148)는 같은 head(691262d)·같은 본문에 ✅를 냈고(두 리뷰 모두 의도 🟢, 🔴 0건), auto-merge가 "보류: CI failed · 위험 medium 32점 · 전체 신호 orange"(run 50206435899)를 냈다 → 리뷰는 통과·CI만 실패하는 경로가 실전에서 분리됐다. 같은 diff에 리뷰 판정이 ❌와 ✅로 갈렸다는 점도 기록한다(모델 판정은 흔들린다 — 그래서 머지 조건은 CI와 위험 점수를 따로 본다)

### 실전 확인 요약 — 2026-12-18
- 네 시나리오 모두 기대대로 동작했다: LOW docs PR 자동 머지(#27·#28), CI 실패 보류(#28), HIGH 보류(#30), `@claude` 뒤 draft 복귀(#30). 자동 머지 주체는 항상 `github-actions[bot]`, HIGH는 항상 사람이 머지
- 실전에서만 드러난 것
  - 리뷰 에이전트가 이은 명령(`… && rm …`)으로 댓글을 못 달고 성공을 보고 → `결과 확인`이 잡음 → PR #29로 프롬프트·테스트 (실패 8)
  - 같은 diff에 리뷰 판정이 ❌/✅로 갈림 → 머지 조건을 모델 판정 하나에 걸지 않고 CI·위험 점수를 따로 보는 설계가 맞다
  - Ready를 리뷰 도중에 누르면 draft 보류 판정이 남지 않는다 → ship 스킬 문장 (PR #30)
  - 에이전트(`claude[bot]`) 커밋은 GitHub의 워크플로 승인 대기에 걸려 필수 체크 `check`가 생기지 않는다 → 사람이 Ready를 다시 눌러야 머지할 수 있다(draft 복귀와 같은 방향의 안전장치). 승인 대기 run(ci·claude-review·qa, job 0개)이 남아 머지 상태가 `unstable`로 보였고, PR이 닫히자 failure로 끝났다(02:49 생성, 03:00:49 종료)
  - agent-fix가 PR 본문을 고쳤다(`gh pr edit` 허용, "Last edited by github-actions[bot]"). 무엇을 고쳤는지는 확인하지 않았다
- 남은 과제 (후속 후보, 이번에 고치지 않음)
  - 성공한 run의 거부된 도구가 보이지 않는다: 시나리오 4의 fix·review 에이전트 모두 `permission_denials_count: 2`였는데, 진단 단계는 실패 시에만 돌아 무엇이 거부됐는지 남지 않았다(gate-log artifact도 이 세션 네트워크에서 받지 못함). 거부가 1건 이상이면 성공 run에서도 진단을 남기는 방안

## Phase 7. 설계 원칙과 아키텍처 지도 — 2026-12-18

### 만든 것
- `docs/ARCHITECTURE.md`: 층 × 칸(일반·AI 두 열), 실행 방식 판별 질문 두 개, 칸별 필수 요건, 의존 방향, 폴더 규칙
- SPEC 템플릿에 `## 아키텍처 위치` · `## 비기능` · `## 결정`. spec·tdd·review·eval·scaffold 스킬과 builder·reviewer 에이전트를 새 경로(`specs/<기능>/`)로
- 기계 검사: `spec_format.py`(위치 절, 에이전트 칸이면 평가 기준), `risk_score.py`(지도 HIGH 고정), `gate.py`(src 변경 → `specs/*/TODO.md`), claude-review(기본 브랜치 판 지도). REVIEW.md R-11

### 설계
- **왜**: "문제 → 바로 구현"이면 코드가 아무 데나 놓인다(오래 걸리는 작업이 API 서버에, 에이전트에 Eval 없이). 위치를 코드 전에 정하면 고치는 비용이 한 줄이다
- **어디서**: spec(정하고 사람이 승인) → review(확인) → 반복 시 테스트(LEARNING 절차 3). 처음부터 훅으로 막지 않은 이유: 아키텍처 규칙은 예외가 많아 오탐이 우회를 부른다
- **폴더**: 사용자 제안대로 층별(`api · services/agents · tools · db · clients · core`)로 시작. 기능이 많아지면 기능 폴더 안에 층(Uncle Bob Screaming Architecture, Vertical Slice). 문서는 구조와 상관없이 `specs/<기능>/`
- **기능 지도 = DESIGN.md**: CLAUDE.md는 지침 파일이라 HIGH 고정 → tdd가 매번 고쳐 기능 PR이 전부 auto-merge에서 빠졌다(이전 구조에도 있던 문제, 2차 점검에서 실행으로 확인)
- **지도도 REVIEW.md처럼**: 기본 브랜치 판으로 리뷰, HIGH 고정. PR이 지도를 고쳐 자기 설계를 정당화하지 못하게(R-05와 같은 이유)
- **공통/프로젝트 분리**: 지도는 공통. 프로젝트별 매핑(사용자 문서의 Buyer Agent 열)은 루트 CLAUDE.md "현재 위치 표"(scaffold)

### 검증
- Red 먼저: 새 테스트 6개가 고치기 전 실패(gate 층별 TODO, spec_format 위치 절 3, risk 지도 HIGH, workflows 기본 브랜치 지도) → 고친 뒤 전체 통과
- 시나리오 점검(계획 단계, 실제 실행): 고치기 전 하네스에서 위치 절 없는 SPEC 통과 · 지도 변경 LOW · 층별 경로에서 게이트가 `src/agents/TODO.md`를 요구 — 셋 다 재현
- 실전: 이슈 #35(에이전트 기능)로 `agent:spec` 한 바퀴 — 아래 "실전 확인" 절. R-11 지적은 `agent:build` PR이 생길 때 본다

### 알려진 한계
- TODO 게이트는 "어떤 기능의 TODO든"이라 엉뚱한 기능의 TODO로 통과할 수 있다 → reviewer
- `spec_format.py`는 절이 있는지만 본다. 기능인데 "해당 없음"이라 쓰는 것, 에이전트 칸 판정(`agents`·`에이전트` 글자)은 사람 👍와 reviewer 몫
- "기능 3개 이상이면 기능 폴더로"는 안내뿐, 자동 감지 없음. 의존 방향 import 검사는 2회 발생 시
- 빈 `## 아키텍처 위치` 절도 통과한다(절 존재만). `LLM 호출`만 쓰고 에이전트 글자가 없는 SPEC은 평가 기준 검사에서 빠진다
- TODO 게이트는 변경 목록만 보므로 `specs/x/TODO.md`를 **지운** 것도 갱신으로 센다
- 평가 기준 절에 콜론 없는 문장("나중에 정한다")만 있어도 채운 것으로 본다
- `src/**/__init__.py`는 TODO 게이트에서 빠지므로, 거기에 로직을 넣으면 게이트를 피한다
- 비하네스 SPEC이 위치 절에 "에이전트 칸 아님"처럼 쓰면 평가 기준을 요구받는다(오탐, fail closed)
- 의존 방향 import 검사는 없다. R-11 위반이 2회 나오면 테스트로 만든다(LEARNING 절차 3)
- 표시 줄 뒤의 `—`·`–`·`-`·`:`·`：` 설명(하이픈은 뒤에 공백이 있으면 `/`·`,` 대신 쓰여도 설명으로 본다: `해당 없음 - 백엔드 / agents`. 붙여 쓴 `해당 없음-백엔드`는 표시가 아니다)과 표시 괄호 안 설명(`(하네스, 실은 … agents)`) 글자는 세지 않는다(`- 층·칸: 해당 없음 — 사실은 백엔드 / agents` 꼴은 통과 — 표시 줄 안의 글자를 세지 않는 설계의 대가, 사람 👍·reviewer 몫). xfail 테스트로 고정
- 위치 절이 두 번이면 첫 절만 본다 · 코드 블록 안의 `## 평가 기준`도 절로 센다 — 둘 다 xfail 테스트로 고정(고치면 테스트가 알린다)
- 하네스 SPEC이 표시 줄 **밖의 다른 줄**에 `.claude/agents/…`를 쓰면 여전히 평가 기준을 요구받는다(fail closed). spec 스킬: 에이전트 글자는 층·칸 줄 안에
- 위치 절은 `#` 제목에서만 끝난다. 바로 뒤에 굵은 제목(`**질문**`) 절이 오면 그 내용까지 위치 절로 읽는다(표시 줄은 지우므로 통과 경로는 아님, agents 글자 오탐은 가능)

### 실패와 해결 (reviewer 1차 ❌)
1. **평가 기준 검사 fail open**: 위치 절 어디든 "해당 없음"이 있으면 건너뛰었다. 템플릿 안내 문구(`… 하네스 자체 변경이면 해당 없음`)를 남긴 채 채운 에이전트 SPEC이 평가 기준 없이 통과 → 에이전트 칸 판정을 먼저, 대소문자·한글 조사(`agents에`)도 잡고, 값 없는 `- 지표:`는 빈 것으로. 안내 문구는 제목 괄호로 옮김. `test_agent_cell_fail_open_paths_are_closed`(고치기 전 실패 확인)
2. **scaffold가 게이트에 막힘**: 새 규칙이 `src/__init__.py`에도 TODO를 요구 → 아무 기능의 TODO를 만들어 우회하게 만들 수 있었다. `__init__.py` 제외 + `test_package_markers_need_no_feature_todo`
3. **builder.md에 옛 구조**: 폴더 예시가 `src/<기능>/CLAUDE.md` 그대로 → 2차 점검에서 없앤 HIGH 문제를 다시 퍼뜨릴 뻔. grep을 `<기능>/CLAUDE`만으로 해서 트리 그림(`│   └── <기능>/` 다음 줄 `CLAUDE.md`)을 놓쳤다 — 경로를 바꿀 때는 파일 이름 단독으로도 찾는다

### 후속 — 하네스 SPEC 평가 기준 오탐 (PR #32 리뷰 🟡) — 2026-12-18
- 증상: `- 층·칸: 해당 없음 (하네스) — reviewer 에이전트 문서 수정`처럼 하네스 SPEC이 `agents`·`에이전트` 글자 때문에 "평가 기준이 비어 있다"로 실패. 이 저장소는 하네스 변경이 대부분이라 실패 알림 소음이 된다
- 해결: **하네스 표시 줄**(층·칸 값이 `해당 없음`으로 시작하거나, 라벨 없는 줄이 `해당 없음 (하네스`로 시작)을 지운 **나머지**로 에이전트를 판정한다. 표시는 그 줄의 agents 글자만 세지 않게 하고, 다른 줄의 에이전트 증거는 남긴다
- 하지 않은 것: "층·칸 줄만 보고 에이전트 판정" — `층: 백엔드` / `칸: agents`처럼 나눠 쓴 SPEC을 놓친다(fail open)
- 구현 중 찾은 구멍: 처음 정규식은 라벨 없는 `해당 없음`이면 무엇이든 예외라 `- 해당 없음: 메모리` 한 줄로 에이전트 SPEC이 통과했다 → `(하네스` 표시를 요구
- **reviewer 1차 ❌ (🔴)**: 표시 줄이 하나라도 있으면 절 전체 판정을 건너뛰었다. 에이전트와 하네스를 함께 바꾸는 SPEC(`- 층·칸: 백엔드 / agents` + `- 층·칸: 해당 없음 (하네스) — 워크플로 갱신`), 뜻이 반대인 `해당 없음 (하네스 변경 없음)`, 들여쓴 하위 항목, 굵은 `**질문**` 절로 새는 줄이 모두 평가 기준 없이 통과 → 표시 줄만 지우고 판정. 사례 4개를 먼저 실패시킨 뒤 고침. 1차 Phase 7 리뷰의 "절 어디든 해당 없음이면 건너뜀"과 **같은 계열 2회째** → LEARNING 패턴 표에 올림
- 콜론이 굵게 안에 있는 라벨(`- **층·칸:** 해당 없음 …`)도 표시로 인정(오탐 줄이기, reviewer 🟡)
- **reviewer 2차 ✅ 🟡 → 사용자 결정으로 이 PR에 반영**: 표시처럼 시작하지만 뜻이 반대인 줄(`해당 없음이 아니라 … agents`, `해당 없음 (하네스 아님) — agents`)이 통과 → `해당 없음` 뒤 한글 금지, 라벨 없는 줄은 `(하네스)`·`(하네스,`만 표시. 먼저 실패 확인. 라벨 있는 `해당 없음 (…) / agents` 꼴은 설계상 남는 한계로 기록
- spec 스킬 문구를 템플릿과 맞춤: "층·칸 값을 `해당 없음 (하네스)`로"

### 후속2 — 표시 줄 값 좁히기 (PR #33 리뷰 🟡·💡) — 2026-12-18
- 구멍: 라벨 있는 표시 줄은 `해당 없음` 뒤를 보지 않아 `- 층·칸: 해당 없음 (하네스 아님) / agents`, `해당 없음, 백엔드 / agents`가 줄째 지워져 평가 기준 없이 통과(fail open)
- 해결: 표시 = 층·칸 값이 `해당 없음` 또는 `해당 없음 (하네스…)`**뿐**이고 뒤에는 줄 끝이나 `—`·`–`·`-`·`:`·`：` 설명만. 라벨 없는 줄은 `해당 없음 (하네스)`로 시작해야 한다. `/`·`,`로 다른 칸 값이 이어지면 표시가 아니다
- 오탐 줄이기: 괄호 안 콜론 `(하네스: …)`, 전각 괄호 `（하네스）`도 표시로 인정
- 구현 중 찾은 것: 공백을 `\s`로 쓰면 re.M에서 줄바꿈을 넘어 `- 층·칸: 해당 없음` 다음 줄(`- 층·칸: 백엔드 / agents`)까지 표시로 지운다 → 공백은 `[ \t]`만. 회귀 사례 추가
- 남은 한계(위치 절 두 번, 코드 블록 안 평가 기준, 표시 뒤·괄호 안 설명의 다른 칸 값)는 `strict` xfail 테스트로 고정 — 리뷰 🟡 "한계를 테스트로 고정"
- reviewer 1차 ✅ 🟡: 괄호 안 설명(`(하네스: …)`·라벨 줄의 `(하네스, …)`)도 줄째 지워진다 — 정상 사례 `(하네스: .claude/agents/…)`와 구분할 수 없어 한계로 받고 xfail·한계 목록에 추가. 주석·문서의 구분자 목록을 코드와 맞춤(`–`·`：`)

### 실전 확인 — 이슈 #35 (`agent:spec`) — 2026-12-18
- 입력: LLM·툴을 쓰는 "이슈 요약 에이전트" 이슈(구현 안 함). 소유자가 라벨 → agent-spec 실행 성공(job 약 1분 20초), 진단·실패 알림 단계 skipped
- SPEC 댓글: `## 아키텍처 위치`(층·칸 `백엔드·코드 / 에이전트 (src/agents/), 툴 (src/tools/: 이슈 읽기), 외부 클라이언트 (src/clients/: GitHub API)`, 실행 방식 온라인과 판별 근거, 칸별 필수 요건 4종 체크, 의존 방향 `agents → tools → clients`), `## 비기능`, `## 평가 기준`(지표 4·평가셋 20건·합격선), `## 결정`(층별 폴더), 질문 5개 모두 `제안:` + 맺음 문구
- 결과 확인 단계(`spec_format.py`, 기본 브랜치 사본) 통과
- 음성 대조(같은 실제 댓글을 하나씩 망가뜨려 main 판 `spec_format.py`로): 평가 기준 절 삭제 → "에이전트 칸인데 평가 기준이 비어 있다", 위치 절 삭제 → "위치 절이 없다", 질문 1의 `제안:` 삭제 → "질문 1에 제안이 없다" — 모두 exit 1. 검사가 실제 봇 출력에서 판별한다
- 확인하지 못한 것: R-11(위치·의존 방향) 리뷰 지적은 `agent:build`로 코드 PR이 생겨야 볼 수 있다. 이번엔 비용·범위상 build하지 않음
- PR #34 리뷰 💡 반영: 하이픈 구분자 한계 문구, 괄호 안 설명 한계 테스트를 다른 한계 테스트 옆으로

## 로컬 작업과 Phase 6·7 합치기 — 2026-12-22

- 원인: 11-05~06 로컬 작업(이슈·PR 작성 기준, 화면 캡처)을 커밋하지 않은 채 두었고, 그 사이 Phase 6·7이 `main`에 들어갔다. 로컬 `main`은 34커밋 뒤처져 있었다. 브랜치에 커밋해 보존한 뒤 `main`을 합쳤다
- 사용자 결정: PR 본문은 **`변경 이유`·`Test plan`은 항상, 나머지 절은 해당할 때만**. 11월의 "고정 항목 없음"과 12월의 고정 항목을 섞었다. 리뷰가 의도부터 보므로 이유는 필요하고, 작은 PR에 빈 절을 채우지는 않는다. 위의 11-06 기록은 당시 결정이다
- 충돌 표시 없이 어긋난 곳도 맞췄다: `github-writing`·`PLAN.md`의 "고정 항목 없음" 문구, 사람 머지 문구, 폐지된 500줄 상한 안내, 데모 포트(4173 → `qa.yml`이 쓰는 4174)
- `src/qa_evidence/`의 문서는 Phase 7 규칙대로 `specs/qa_evidence/`로 옮기고 SPEC에 위치·비기능 절을 더했다
- 교훈: 텍스트 충돌이 없는 파일도 규칙은 충돌할 수 있다. 합친 뒤 옛 규칙의 문구를 따로 검색한다 (1회, 기록만)

### `ship` 스킬 이름을 `agent-ship`으로 — 2026-12-22
- 증상: `ship` 스킬을 부르자 프로젝트 스킬이 로드되지 않았다. Claude Code에 같은 이름의 기본 명령 `/ship`이 있고, 기본 명령은 사람이 직접 입력해야만 시작된다
- 사용자 결정: 이름을 `agent-ship`으로 바꾼다. 기본 명령을 끄는 설정에 기대지 않고 이름 충돌 자체를 없앤다. `agent-build`의 지시와 다른 스킬·문서의 호출 이름도 함께 바꿨다. 위의 과거 기록에 나오는 `ship`은 이 스킬이다
- 확인: 이름을 바꾸자 로컬 세션의 스킬 목록에 `agent-ship`이 나타났다
- 미확인: CI(`agent-build`)에서도 같은 충돌이 났는지는 보지 못했다. 다음 `agent:build` 실행에서 PR까지 만드는지 확인한다

### claude-review 턴 상한 20 → 30 — 2026-12-22
- 증상: PR #37(36개 파일)에서 리뷰 댓글(승인)과 신호 파일까지 썼는데 22턴으로 상한 20을 넘어 `review`가 실패로 끝났다 (run 50977802770). 뒤의 결과 확인과 신호 검증 단계는 건너뛰었다
- 진단 단계가 거부된 명령 2건을 남겼다: `risk_score.py --help` 직접 실행, `gh pr diff`를 파일로 리다이렉트. 마지막 테스트 파일 몇 개는 다 읽지 못했다고 했다
- 사용자 결정: 상한을 30으로 올린다. 이번 리뷰 비용은 약 $0.41였고 큰 PR에서는 더 들 수 있다. 허용 도구와 권한은 그대로다

## 캡처 도구 후속 수정 — 2026-12-22

- PR #37 리뷰에서 문서에만 적어 둔 한계를 코드로 막았다: 중복 텍스트 오탐, iframe·"비밀번호 보기" 마스킹 누락, 접속 주소 제한, 검사 도중 중단 표시, 입력값 제거 정확도. 도구의 실제 Chromium 테스트는 `qa` 워크플로에서 돈다
- 접속 허용은 명령줄 `--allow-host`로만 받는다. 시나리오 JSON은 에이전트가 만들 수 있어서, 설정이 자기 권한을 넓히지 못하게 했다
- 실패: "주소 확인 → 입력" 순서만으로 충분하다고 보고 남은 틈을 "아주 짧은 순간"이라고 적었다. reviewer가 비활성 입력란으로 재현해 보니 틈은 대기 시간 전체(기본 5초)였고, 허용하지 않은 호스트에 값이 들어갔다. Playwright locator는 기다리는 동안 새 페이지에서 요소를 다시 찾는다. 요소를 문서에 묶어(`element_handle`) 고쳤다
- 그 수정은 정상 화면이 다시 그려질 때 실패하는 부작용을 만들었다. 대기만 다시 시도하고 입력·클릭은 반복하지 않게 했다
- 교훈: "아주 짧다"처럼 크기를 말하는 한계는 재현해서 잰 뒤에 적는다 (1회, 기록만)

## 로컬 PR의 draft·Ready 단계 제거 — 2026-12-22

- 사용자 결정: 로컬에서 올리는 PR은 처음부터 일반 PR로 만든다. 로컬 리뷰와 `claude-review`가 이미 두 번 보므로 LOW·MEDIUM에 사람 클릭을 더하지 않는다. HIGH는 그대로 사람이 머지한다. SPEC은 `specs/auto_merge_flow/SPEC.md`, 전체 구조는 `docs/HARNESS_ARCHITECTURE.md`
- CI 루프(`agent:build`, `@claude` 수정)의 draft는 남긴다. 에이전트 토큰으로 만든 PR은 `check`가 시작되지 않아 사람의 Ready가 CI를 켜는 신호다. `agent-build`가 일반 PR을 만들면 워크플로가 draft로 되돌린다
- 구현 전 설계 검토에서 🔴 5건이 나왔다. Ready 클릭이 가려 주던 구멍이었다
  - 리뷰 뒤 제목·본문·대상 브랜치를 바꿔도 옛 승인으로 머지됨 → 리뷰 전에 저장한 PR의 지문을 신호에 넣고 머지 직전까지 비교
  - 취소된 옛 체크가 새 성공을 막음 → 이름마다 최근 체크만 판정
  - 하위 폴더의 `.claude/`, 의존성·빌드 파일, 맨 위 `*.py`가 HIGH가 아님 → HIGH로 고정
  - guard에서 draft 강제를 빼면 CI도 일반 PR을 만들 수 있음 → 위의 워크플로 단계
  - 자동 머지된 브랜치에 새 커밋을 더하면 갈 곳이 없음 → `agent-ship`이 새 브랜치로 옮긴다
- 구현 뒤 reviewer 1차 ❌: `*.py`만 막고 폴더 형태(`pytest/__main__.py`)와 `pytest.toml`을 빠뜨려, CI 검사를 끄는 PR이 MEDIUM이었다. 나쁜 이름을 나열하는 대신 `src/`·`tests/`·`examples/` 밖의 `*.py`를 모두 HIGH로 바꿨다. 같은 커밋을 다시 리뷰할 때 옛 승인이 새 ❌를 앞지르는 경합도 막았다
- PR #39의 자동 리뷰가 로컬 리뷰 두 번이 놓친 구멍을 찾았다: `pythonpath` 때문에 `src/yaml.py`가 테스트의 `import yaml`을 가린다. 재현해 HIGH로 고정했다. 로컬 리뷰와 PR 리뷰를 둘 다 두는 근거가 된 첫 사례다
- 받아들이는 위험은 SPEC의 "받아들이는 위험" 절에 있다
- 이 변경을 담은 PR의 `claude-review`는 신호 검증에서 실패할 것으로 예상한다. 워크플로는 PR 판이라 `--pr-json`을 넘기는데 `merge_gate.py`는 기본 브랜치 판이라 그 인자를 모른다. 머지하면 사라진다
- guard 오탐 2건(기록만): heredoc으로 파일을 쓸 때 본문의 `env:` 줄과 PR 생성 예시 줄을 명령으로 읽어 막았다. 편집 도구로 고쳤다
- 교훈: 사람 확인 단계를 없앨 때는 그 단계가 우연히 막아 주던 것을 먼저 찾는다 (1회, 기록만)

### 자동 머지 조건 문서 정리 — 2026-12-22
- 실전 확인: PR #40(문서 2줄)이 사람의 클릭 없이 약 2분 만에 머지됐다. 리뷰 중에 본문을 고치자 첫 리뷰는 취소되고 새 리뷰로 판정했다
- 문제: 같은 조건이 기록과 SPEC을 빼고도 8곳에 적혀 있어, 규칙 하나를 바꿀 때 여러 문서를 함께 고쳐야 했다
- 결정: 사람이 읽는 자세한 설명은 `docs/HARNESS_ARCHITECTURE.md`에만 둔다. 동작은 바꾸지 않았다
- `REVIEW.md` R-06은 줄이지 않았다. PR 리뷰어는 기본 브랜치 판 `REVIEW.md`를 규칙으로 쓰므로, 조건을 다른 문서로 옮기면 PR이 고칠 수 있는 사본을 읽게 된다
- 사용자 결정: 코드 리팩토링과 검출력 평가는 하지 않는다. 쓰다가 문제가 나오면 고친다

## spec 요구사항 파악 단계 — 2026-12-23
- 증상: 사용자가 "온톨로지로 뭔가 만들어 하네스를 시험하자"고 했다. 에이전트는 `spec`을 열지 않고, 온톨로지가 무엇인지·사용자가 무엇을 원하는지 확인하지 않은 채 주제 후보·구현 방식·LLM 여부를 한 번에 고르게 했다. 도메인 설명도 추측으로 채웠다. 사용자가 "구현과 LLM 사용 유무는 지금 판단하면 안 된다", "상대의 요구사항을 파악하는 게 개발의 첫 단계"라고 지적했다
- 원인: 흐름이 "의도 → `spec`"인데 `spec`의 첫 순서가 템플릿 채우기(아키텍처 위치·실행 방식·평가 기준)였다. 상대의 문제·현재 방식·원하는 결과·용어를 확인하는 단계가 없어서 구현 결정이 일찍 끌려 나왔다. 에이전트가 프로젝트 스킬을 먼저 쓰지 않은 것도 겹쳤다
- 해결 (SPEC `specs/spec_discovery/SPEC.md`, 사용자 결정: spec 안의 1단계, CI에도 적용 + 기계 검사)
  - `spec` 스킬을 두 단계로: 1단계 요구사항 파악(자료가 없으면 요청, 추측은 "확인 필요") → 사람 확인 → 2단계 범위·설계. 확인 전에는 구현 방식·LLM 여부를 정하거나 선택지로 내밀지 않는다
  - 템플릿: `## 왜 (문제)`를 `## 요구사항 파악`으로 흡수(중복 제거), `## 질문` 절 추가, 상태 `파악 중 → 초안 → 승인됨`
  - `spec_format.py`가 `## 요구사항 파악` 제목과 채운 줄을 검사한다. 자리표시·빈 항목·HTML 주석은 채운 것으로 치지 않는다. 하네스 SPEC에도 적용. 테스트 6개를 먼저 실패시킨 뒤(5 빨간불) 구현
  - REVIEW.md R-12, LEARNING 패턴 1줄
- 실패와 해결 (reviewer 1차 ❌): 새 검사가 fail open 경로 2개를 열었다 — 제목 앞부분만 맞춰 `### 요구사항 파악 결과는…` 같은 다른 절 속 제목이 잡혔고, `<!--`로 시작하는 줄만 빼서 여러 줄 주석·값 자리 주석이 값으로 셌다. LEARNING의 fail open 규칙("예외 줄 + 다른 줄의 위반 사례를 먼저 실패시킨다")을 새 예외에 적용하지 않은 것이 원인. 실패 사례 3개를 먼저 추가하고, 제목 정확히 일치 + 주석·코드블록 제거 후 판정으로 고쳤다. 같은 리뷰에서 템플릿 `## 질문`을 맨 끝으로(CI 맺음 문구 검사와 충돌), CI 모드에서 확인 대기를 건너뛴다고 명시, 절 순서 검사(파악 절이 아키텍처 위치보다 앞)를 추가했다
- 알려진 한계
  - CI는 파악과 SPEC을 한 댓글에 올리고 소유자 👍 하나로 둘 다 승인한다. "확인 뒤에 설계" 순서는 CI에서 강제되지 않는다. 2라운드(파악 댓글 → 확인 → SPEC 댓글)는 라벨·워크플로가 하나 더 필요해 미뤘다
  - 로컬의 `파악 중` 상태는 기계로 막지 않는다 (문장만). 파악 내용의 질도 기계로 판정하지 않는다
  - 기존 `specs/auto_merge_flow`·`specs/qa_evidence`는 소급 수정하지 않았다. 검사는 CI 댓글에만 돈다
- 참고: 온톨로지 참고자료 저장소(`shinjuhak1104-bit/archione`)는 Claude GitHub App이 설치돼 있지 않아 이 세션에서 읽지 못했다. 협업자 권한만으로는 부족하다
- 교훈: 사람 확인 단계는 "승인"뿐 아니라 "이해했는지 확인"도 있어야 한다. 이해 확인 없이 받은 승인은 추측을 승인한 것이다 (1회, 기록만)

