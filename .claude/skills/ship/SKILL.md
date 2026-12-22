---
name: ship
description: "리뷰·커밋이 끝난 작업을 agent/<이슈번호>-<요약> 브랜치로 push하고 draft PR을 만든다. 본문은 변경 규모에 맞게 작성한다. 머지는 사람이 한다."
when_to_use: "'PR 올려줘', '올려줘', 'draft PR 만들어줘', 'ship', '푸시해줘', 이슈 작업이 끝나 사람에게 넘길 때. 예: '이슈 12 끝났으면 PR 올려줘'"
argument-hint: "[이슈번호]"
---

# Ship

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
4. **본문** — `.github/pull_request_template.md`의 안내와 `github-writing` 기준으로 작성해 `tmp/pr-body.md`에 Write 도구로 쓴다 (`.claude/`는 보호 경로라 CI에서 쓰기가 거부됨)
   - 작고 명확한 변경은 짧은 문단, 일반 변경은 동작·효과와 중요한 검증, 고위험 변경은 영향·위험·대응까지 설명한다. 고정 제목·항목 수를 강제하지 않는다
   - 비교가 도움 될 때만 표를 쓰고, 확보한 증거만 설명과 함께 첨부한다
   - 캡처 자료가 있으면 `qa-evidence` 스킬로 PNG·검사 결과·마스킹을 확인하고 본문에 통합한다. 로컬 이미지 경로는 본문 파일 기준으로 맞추고, 다음 PR 명령에 해당 실제 파일마다 `--attach`를 추가한다
   - 확인된 관련 이슈만 연결한다. 완전히 해결하면 `Closes #<번호>`, 부분 작업·참고는 `Refs #<번호>` (0이면 불필요한 '이슈 없음' 절 생략)
   - 핵심 변경: `git log main..HEAD --oneline`과 `git diff main...HEAD`의 전체 변경 기준
   - 리뷰 지적: `.claude/state/gate-log.jsonl`의 `review-rejected`/`review-approved` 기록을 **Read 도구로** 읽어
     (셸로 읽으면 guard가 막는다). 해결된 이력을 본문에 복사하지 말고 최종 변경을 설명한다. 미해결 문제와 중요한 남은 위험은 본문에 명시한다
   - 실제 검사·리뷰는 생략하지 않는다. 본문에는 중요한 검증 결과만 쓰고 명령·전체 로그는 실행 기록에 둔다. 중요한 미확인 사항과 위험은 접지 않는다. 없으면 해당 절을 생략한다
   - 본문에 시크릿·토큰·환경변수 값을 쓰지 않는다
5. **push** — `git push -u origin <브랜치>` (agent/* 외 브랜치·force push는 guard가 차단)
6. **PR** — 이 브랜치 PR이 있으면(`gh pr view --json url`) `gh pr edit --body-file tmp/pr-body.md`,
   없으면 `gh pr create --draft --base main --title "<type: 요약>" --body-file tmp/pr-body.md`
7. PR URL과 "머지는 사람이 검토 후 진행"을 보고한다

첨부를 사용했다면 `gh pr ... --help`의 `--attach` 지원을 먼저 확인한다. 업로드 실패에도 PR이 생성될 수 있으므로 출력 URL과 실제 PR을 조회한 뒤 처리하며, 새 PR을 무조건 재생성하지 않는다. 게시 후 원격 이미지 URL이 본문에 반영됐는지 확인해야 첨부 완료다.

## PR 크기
- 바뀐 줄(추가+삭제)이 500줄을 넘으면 CI가 실패한다. 넘을 것 같으면 PR을 올리기 전에 멈추고 이슈를 쪼개자고 보고한다

## CI에서 (agent-build·agent-fix 워크플로)
- `gh`는 PATH에 있고 `GH_TOKEN`으로 인증된다. 브랜치는 `agent/<이슈번호>-<요약>`
- fix 워크플로에서는 이미 있는 PR 브랜치에 push한다. 최종 동작·범위·중요 검증·위험이 달라질 때만 `gh pr edit`으로 제목·본문을 현재 전체 변경에 맞춘다. 리뷰 처리 이력을 본문에 복사하지 않는다

## 하지 않는 것
- `gh pr merge`, `gh pr ready`, 자동 머지 — 머지와 ready 전환은 사람이 한다 (guard가 차단)
- draft 없는 PR — guard가 차단
- main 직접 push, force push — guard와 GitHub Ruleset이 차단
