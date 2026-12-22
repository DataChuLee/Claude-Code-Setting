# Ready 단계 없는 자동 머지 TODO

## NOW
- [ ] auto-merge 실행의 Re-run이 되는지 확인 (CI가 실제로 실패하는 PR이 생기면)
- [ ] CI 실행에서는 guard가 `gh pr create`에 `--draft`를 계속 요구하게 한다. 지금은 `agent-build`의 draft 전환 단계가 실패하면 일반 PR로 남는다 (PR #39 리뷰 🟡)

## DONE
- [x] 실전 확인(PR #40): 클릭 없이 약 2분 만에 봇이 머지, 리뷰 중 본문을 고치자 새 리뷰로 판정
- [x] 머지 판정: PR 지문 비교, 기본 브랜치 확인, 이름마다 최근 체크만 사용
- [x] 위험 등급: 하위 폴더 `.claude/`, 의존성·빌드 파일, 맨 위 `*.py`, `src/` 코드 이름 규칙
- [x] 워크플로: 본문 수정 시 재리뷰, 리뷰 전 PR 저장, `agent-build`의 draft 전환
- [x] guard의 draft 강제 제거, `agent-ship` 일반 PR, 규칙·문서 갱신

## 리뷰 기록
- 2026-12-22 코드 리뷰 1차 ❌: 🔴 `pytest.toml`·`pytest/__main__.py` 등으로 검사를 끄는 PR이 MEDIUM → HIGH로 고정. 🟡 옛 승인이 새 ❌를 앞지름, CI 실패 뒤 조용히 멈춤, 닫힌 PR을 다시 만듦, 본문 비교 기준, `src/`의 `.py` 외 코드 → 모두 수정
- 2026-12-22 코드 리뷰 2차 ✅
- 2026-12-22 PR #39 자동 리뷰 ❌: 🔴 `src/yaml.py`가 테스트의 진짜 모듈을 가려도 MEDIUM → 재현 후 HIGH로 고정(`tests/`도 같음. `src/pytest`·`src/ruff`는 도구를 가리지 못함). 재검토에서 나온 `tests/unit/yaml/__init__.py`, `src/sitecustomize.py`, `examples/qa-demo/`의 옆 파일도 HIGH로 고정. 🟡 테스트 삭제가 LOW인 것은 승인된 위험이라 검출력 평가에서 본다 (이후 평가하지 않고 놓치면 고치기로 결정)
- 2026-12-22 PR #39 자동 리뷰 2차 ✅ 🟡 1건 → NOW에 추가. 사람이 머지함
- 💡 미반영: CI를 기다리는 사이 새 커밋이 올라오면 이전 커밋에 대한 CI 보류 댓글이 달릴 수 있다 (새 커밋은 따로 판정되어 머지에는 영향 없음)
- 💡 미반영: `Pipfile`, `requirements.in`, `compose.yaml`, `Dockerfile.prod` 등 다른 이름의 의존성 파일은 MEDIUM으로 남는다 (쓰기 시작할 때 추가)
- 2026-12-22 설계 검토(구현 전): 🔴 5건 → SPEC에 반영 (옛 승인으로 머지, 취소 기록, 하위 폴더 `.claude/`, CI의 일반 PR, 머지된 브랜치)
