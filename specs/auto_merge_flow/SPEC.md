# Ready 단계 없는 자동 머지 SPEC
> 상태: 승인됨 (2026-12-22)
> 이슈: 없음

로컬 에이전트가 올린 PR은 draft로 만들어져, 사람이 Ready를 눌러야 자동 머지가 시작된다. 로컬 경로에서 이 단계를 없애 LOW·MEDIUM은 바로 자동 머지하고, 사람은 SPEC 승인과 HIGH 머지만 맡는다.

## 왜 (문제)
- 사람은 SPEC에서 의도를 확인했는데 Ready에서 같은 확인을 한 번 더 한다. HIGH PR은 Ready와 머지를 두 번 누른다.
- Ready를 누르면 같은 커밋의 CI와 리뷰가 다시 돈다 (PR #38: `check`·`browser`·`review`가 두 번씩 실행).
- 하네스의 층별 책임을 한눈에 보는 문서가 없어, 결함을 놓쳤을 때 어느 층의 문제인지 말하기 어렵다.

## 무엇을 (요구사항)
사용자가 정한 것 (2026-12-22):
- 로컬 경로는 일반 PR을 만든다. LOW·MEDIUM은 자동 머지, HIGH는 사람이 머지한다.
- 도구는 지금처럼 `gh`와 GitHub Actions를 쓴다. 로컬 리뷰와 `claude-review`를 둘 다 유지한다.
- 하네스 아키텍처를 한 장으로 정리한다.

승인된 제안 (2026-12-22):
- **규칙 변경**: `docs/PLAN.md`의 "절대 하지 말 것"에서 자동 머지 조건 "사람이 Ready를 누른 PR"을 "로컬 경로의 일반 PR 또는 사람이 Ready를 누른 PR"로 바꾼다.
- **리뷰한 내용만 머지**: 리뷰 신호에 제목·본문·대상 브랜치를 함께 기록하고, 하나라도 바뀌면 보류한다. 제목·본문을 고치면 리뷰를 다시 한다.
- **옛 취소 기록 무시**: 같은 이름의 체크가 여러 번 돌았으면 가장 최근 것만 본다.
- **사람이 볼 파일 추가**: 아래 경로를 HIGH로 고정한다.
- **멈춤 버튼**: 사람이 PR을 draft로 바꾸면 자동 머지가 멈춘다.
- **머지된 브랜치에서 이어서 작업**: 열린 PR이 없고 이미 머지된 브랜치면 최신 `main`에서 새 브랜치와 새 PR을 만든다.

### HIGH로 고정할 경로
| 종류 | 경로 |
|---|---|
| 에이전트 지침 | 어느 폴더든 `.claude/` 아래, `docs/LEARNING.md`, `docs/QA_EVIDENCE.md`, `docs/HARNESS_ARCHITECTURE.md` |
| 외부 코드·빌드 (어느 폴더든) | `requirements*.txt`, `setup.py`, `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `uv.lock`, `poetry.lock`, `Dockerfile`, `docker-compose.yml`, `Makefile`, `.pre-commit-config.yaml`, `.gitmodules` |
| 검사 설정 | `.mypy.ini`, `.pytest.ini`, `pytest.toml`, `.pytest.toml`, `.gitignore`, `.gitattributes`, `src/`·`tests/`·`examples/` 밖의 `*.py`, `src/`·`tests/`에서 표준·외부 모듈 이름을 가리는 `*.py`(`src/yaml.py`), `examples/qa-demo/`의 `*.py` |

`src/` 아래 코드는 이름에 `test`·`docs`가 들어가도 동작 코드로 계산한다 (지금은 `src/auth/test_utils.py`가 LOW).

## 아키텍처 위치 (docs/ARCHITECTURE.md)
- 층·칸: 해당 없음 (하네스) — `guard.py`, `merge_gate.py`, `risk_score.py`, `claude-review.yml`, `agent-build.yml`, `agent-ship` 스킬과 지침 문서 수정
- 실행 방식: 오프라인 (GitHub Actions)
- 칸별 필수 요건: 해당 없음

## 비기능
- 사용자가 기다리나: 아니오 · 걸리는 시간: PR을 올린 뒤 수 분 · 비용: Ready 때문에 돌던 리뷰 1회가 줄고, 제목·본문을 고칠 때마다 1회 는다

## 인수조건
머지 판정
- [ ] 일반 PR이 LOW·MEDIUM이고 🔴 없음 + CI 통과면 머지한다. HIGH·🔴·CI 실패·draft면 보류한다
- [ ] 리뷰 뒤나 CI를 기다리는 동안 제목·본문·대상 브랜치가 바뀌면 보류한다
- [ ] 대상이 기본 브랜치가 아니면 보류한다
- [ ] 같은 이름의 체크가 `취소 → 성공`이면 통과, `성공 → 실패`면 실패로 본다
- [ ] 신호에 제목·본문·대상 브랜치 기록이 없으면 보류한다
- [ ] 같은 커밋에 더 새 리뷰가 있으면 옛 리뷰의 판정은 보류한다
- [ ] CI 때문에 보류하면 PR 댓글로 알린다

위험 등급
- [ ] 위 표의 경로를 바꾼 PR은 HIGH다. `docs/requirements_guide.md`와 `src/app/main.py`는 등급이 그대로다
- [ ] `src/auth/test_utils.py`는 HIGH(민감 경로), `src/docs/loader.py`는 MEDIUM이다

워크플로와 훅
- [ ] `claude-review`가 `edited`에서 돌고, 소유자가 아닌 사람의 이벤트는 소유자의 리뷰를 취소하지 않는다 (concurrency를 job 수준으로)
- [ ] `agent-build`는 에이전트가 만든 PR이 일반 PR이면 draft로 바꾼다
- [ ] `agent-fix`는 에이전트 실행 전에 PR을 draft로 되돌린다 (지금 동작 유지)
- [ ] `agent/*` 브랜치에서 `gh pr create`는 `--draft` 없이도 허용된다
- [ ] 에이전트의 `gh pr merge`, `gh pr ready`, 머지·ready API 호출은 지금처럼 차단된다

문서
- [ ] `docs/HARNESS_ARCHITECTURE.md`에 적힌 파일이 모두 있다

머지 뒤 실전 확인 (구현 완료 조건과 별도)
- [ ] docs만 바꾼 일반 PR이 사람의 클릭 없이 머지된다
- [ ] PR 본문을 고치면 리뷰가 다시 돌고, 새 리뷰로 판정한다

## 범위 밖
- 이슈 라벨로 시작하는 CI 경로의 Ready 제거. 이 경로는 사람의 Ready가 필수 검사 `check`를 시작시킨다
- 리뷰 지적을 에이전트가 자동으로 고치는 루프 (자동 머지가 안정된 뒤 별도 작업)
- `REVIEW.md`의 "있었던 일" 표 갱신, 배포 후 확인, 다른 회사 모델의 리뷰
- 검출력 평가 (2026-12-22 사용자 결정: 따로 하지 않고 실제로 놓친 결함이 나오면 고친다)

## 결정
- `agent-fix`의 draft 전환은 남긴다. 없애면 수정하는 사이에 이전 커밋이 자동 머지될 수 있다. 로컬 PR도 `@claude`로 수정하면 다시 Ready가 필요하다
- PR을 다시 여는 것(`reopened`)으로는 리뷰를 다시 하지 않는다. 같은 내용을 승인이 나올 때까지 반복할 수 있기 때문이다
- "SPEC 없는 MEDIUM은 멈춤"은 넣지 않는다. 로컬 SPEC의 `승인됨`은 에이전트도 쓸 수 있는 글자라 기계가 믿을 근거가 없다

### 받아들이는 위험
- LOW·MEDIUM은 `claude-review`가 결함을 놓치거나 PR 속 문장에 속으면 사람이 보지 않고 `main`에 들어간다. 큰 `src/` 변경도 MEDIUM이다. 되돌리기는 revert PR로 한다
- 테스트를 지우거나 약하게 만든 PR과 `SPEC.md`만 바꾼 PR도 LOW다. HIGH로 고정하면 거의 모든 기능 PR을 사람이 머지해야 한다. PR 리뷰가 잡아야 하며, 실제로 놓치면 고친다
- CI는 PR의 코드를 실행하므로 `src/`나 `tests/`의 평범한 파일도 `os._exit(0)` 같은 코드로 검사를 통과한 것처럼 끝낼 수 있다. 경로로는 가려낼 수 없어 리뷰가 잡아야 한다. 가림 이름 목록도 알려진 것만 막는다(`src/yaml.pyc` 등은 MEDIUM)
- 사람이 최신 리뷰 실행을 직접 취소하면 자동 머지는 알림 없이 멈춘다. 취소한 사람이 다시 실행한다
- 멈춤 버튼은 완전한 잠금이 아니다. `gh pr ready`는 막지만, 에이전트가 PR을 닫고 새로 만드는 길은 남는다
- 따로 통과한 두 PR이 합쳐져 `main`이 깨질 수 있다. 막으려면 사용자가 Ruleset에서 "Require branches to be up to date"를 켠다
