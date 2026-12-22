# Ready 단계 없는 자동 머지 DESIGN

전체 구조는 `docs/HARNESS_ARCHITECTURE.md`, 요구사항은 `SPEC.md`를 본다.

## 코드 위치
| 하는 일 | 위치 |
|---|---|
| 리뷰한 PR의 지문(제목·본문·대상 브랜치) 계산과 비교 | `.github/scripts/merge_gate.py` `fingerprint()`, `validate()`, `run_gate()` |
| 같은 이름의 체크 중 최근 것만 보기 | `.github/scripts/merge_gate.py` `ci_status()` |
| 같은 커밋의 더 새 리뷰가 있으면 보류 | `.github/scripts/merge_gate.py` `_latest_review()`, `auto-merge.yml`의 `--review-run` |
| CI 때문에 보류하면 PR 댓글 | `.github/workflows/auto-merge.yml` |
| HIGH로 고정할 경로 | `.github/scripts/risk_score.py` `is_harness()`, `shadows_module()`, `is_build()` |
| 본문 수정 시 재리뷰, 지문용 PR 정보 저장 | `.github/workflows/claude-review.yml` |
| CI가 만든 일반 PR을 draft로 | `.github/workflows/agent-build.yml` |
| 일반 PR 생성, 머지된 브랜치 처리 | `.claude/skills/agent-ship/SKILL.md` |
| 머지·ready 차단 (draft 강제는 없음) | `.claude/hooks/guard.py` `_check_gh()` |

## 결정
- 지문은 값 하나(`reviewed`)로 둔다. 무엇이 바뀌었는지 구분하지 않고 모두 보류한다.
- PR 정보는 에이전트가 읽기 **전에** 저장한다. 리뷰 중에 본문이 바뀌면 지문이 달라져 보류된다.
