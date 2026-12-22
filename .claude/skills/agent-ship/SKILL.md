---
name: agent-ship
description: "리뷰·커밋이 끝난 작업을 agent/<이슈번호>-<요약> 브랜치로 push하고 PR을 만든다 (로컬은 일반 PR, CI는 draft). 본문은 변경 이유·Test plan 필수, 나머지는 해당할 때만. 머지는 하지 않는다 (LOW·MEDIUM은 auto-merge 워크플로, HIGH는 사람)."
when_to_use: "'PR 올려줘', '올려줘', 'PR 만들어줘', 'ship', '푸시해줘', 이슈 작업이 끝나 사람에게 넘길 때. 예: '이슈 12 끝났으면 PR 올려줘'"
argument-hint: "[이슈번호]"
---

# Agent Ship

본문 작성 전에 `github-writing` 스킬(`../github-writing/SKILL.md`)을 읽고 적용한다.

이슈: $ARGUMENTS (없으면 브랜치 이름의 번호, 그것도 없으면 0 = 이슈 없음)
`gh`가 PATH에 없으면 `C:\Program Files\GitHub CLI\gh.exe` (Windows)

기본 브랜치 대비 병합할 코드·테스트·문서 등 실제 변경이 없는 조사·계획은 이슈에 남기고 종료한다. 작업만 설명하는 PR을 만들지 않는다.

## 순서
1. **브랜치** — 현재 브랜치가 `agent/`로 시작하지 않으면 `git switch -c agent/<이슈번호>-<영문-요약>`
2. **커밋** — 커밋 안 된 변경이 있으면 `commit` 스킬 먼저 (리뷰 필수는 guard가 강제)
3. **검사를 새로 실행** — `python -m pytest` · `python -m ruff check .` · `python -m ruff format --check .` · `python -m mypy <src·tests·.claude/hooks 중 있는 것>`
   - 하나라도 실패하면 멈추고 보고한다. 실패한 상태로 PR을 올리지 않는다
   - 전체 검사 명령·실제 결과 줄·검사한 커밋을 CI 실행 기록 또는 로컬 `tmp/ship-checks.md`에 보존한다 (파일은 Write 도구로 작성). 결과를 만들거나 이전 실행을 이번 실행으로 쓰지 않는다
4. **본문** — `.github/pull_request_template.md`를 `github-writing` 기준으로 채워 `tmp/pr-body.md`에 Write 도구로 쓴다 (`.claude/`는 보호 경로라 CI에서 쓰기가 거부됨)
   - **항상 쓰는 절**: `변경 이유`, `Test plan`. 나머지 절은 해당할 때만 쓰고, 해당 없으면 제목까지 지운다
   - 변경 이유: 완전히 해결하면 `Closes #<번호>`, 부분 작업·참고는 `Refs #<번호>` (확인된 이슈만. 0이면 배경 한 줄)
   - Test plan: 검토자가 그대로 복사해 다시 돌릴 수 있는 명령과 실제 결과 줄(예: `136 passed`)
   - 위험 등급: 쓰지 않는다. claude-review 워크플로가 계산해 `risk:*` 라벨과 리뷰 둘째 줄에 남긴다. 직접 실행하지도 추정하지도 않는다 (R-08)
   - 핵심 변경: `git fetch origin main` 뒤 `git log origin/main..HEAD --oneline`과 `git diff origin/main...HEAD`의 전체 변경 기준. 비교가 도움 될 때만 표를 쓴다
   - 캡처 자료가 있으면 `qa-evidence` 스킬로 PNG·검사 결과·마스킹을 확인하고 본문에 통합한다. 로컬 이미지 경로는 본문 파일 기준으로 맞추고, 다음 PR 명령에 해당 실제 파일마다 `--attach`를 추가한다
   - 리뷰 지적: `.claude/state/gate-log.jsonl`의 `review-rejected`/`review-approved` 기록을 **Read 도구로** 읽어
     (셸로 읽으면 guard가 막는다). 해결된 이력을 본문에 복사하지 말고 최종 변경을 설명한다. 미해결 문제와 중요한 남은 위험은 본문에 명시한다
   - 실제 검사·리뷰는 생략하지 않는다. 본문에는 Test plan의 명령과 결과 줄만 쓰고 전체 로그는 실행 기록에 둔다. 중요한 미확인 사항과 위험은 접지 않는다. 없으면 해당 절을 생략한다
   - 본문에 시크릿·토큰·환경변수 값을 쓰지 않는다
5. **push** — `git push -u origin <브랜치>` (agent/* 외 브랜치·force push는 guard가 차단)
6. **PR** — `gh pr view --json state,isDraft,url,headRefOid`로 이 브랜치의 PR 상태를 본다
   - 없음: `gh pr create --base main --title "<type: 요약>" --body-file tmp/pr-body.md` (**CI에서는 `--draft`를 붙인다**)
   - `OPEN`: `gh pr edit --body-file tmp/pr-body.md`
   - `CLOSED`: 사람이 거절했거나 멈춘 PR일 수 있다. 새로 만들지 말고 멈춘 뒤 사용자에게 묻는다
   - `MERGED`: 그 PR에 더하지 않는다. `git fetch origin main` → `git switch -c agent/<이슈번호>-<새 요약>` → `git rebase --onto origin/main <headRefOid>`로 새 커밋만 옮기고, 3번 검사부터 다시 해 새 PR을 만든다
7. PR URL과 다음을 보고한다: "LOW·MEDIUM은 리뷰 🔴 없음 + CI 통과면 자동 머지된다. HIGH는 사람이 머지한다. 멈추려면 PR을 draft로 바꾼다." `isDraft`이거나 CI에서 만든 PR은 "의도를 확인하고 Ready를 누르면 판정이 시작된다"고 보고한다

첨부를 사용했다면 `gh pr ... --help`의 `--attach` 지원을 먼저 확인한다. 업로드 실패에도 PR이 생성될 수 있으므로 출력 URL과 실제 PR을 조회한 뒤 처리하며, 새 PR을 무조건 재생성하지 않는다. 게시 후 원격 이미지 URL이 본문에 반영됐는지 확인해야 첨부 완료다.

## CI에서 (agent-build·agent-fix 워크플로)
- `gh`는 PATH에 있고 `GH_TOKEN`으로 인증된다. 브랜치는 `agent/<이슈번호>-<요약>`
- fix 워크플로에서는 이미 있는 PR 브랜치에 push한다. 최종 동작·범위·중요 검증·위험이 달라질 때만 `gh pr edit`으로 제목·본문을 현재 전체 변경에 맞춘다. 리뷰 처리 이력을 본문에 복사하지 않는다

## 하지 않는 것
- `gh pr merge`, `gh pr ready`, 머지 API — 에이전트는 머지하지 않는다 (guard가 차단). 머지는 사람 또는 auto-merge 워크플로의 merge_gate
- draft PR을 닫고 새로 만들기 — draft는 사람이 누른 멈춤 버튼일 수 있다
- main 직접 push, force push — guard와 GitHub Ruleset이 차단
