---
name: review
description: "변경된 코드(또는 지정한 파일·기능)를 구현과 분리된 읽기 전용 reviewer 에이전트로 품질·보안·설계 관점에서 리뷰하고, 결과를 기능 TODO.md(specs/<기능>/)에 기록한다. 커밋 전 필수."
when_to_use: "'리뷰해줘', '코드 검토', '이 코드 괜찮아?', '문제 없는지 봐줘', '머지 전에 확인', 구현을 마친 직후, 커밋하기 전. 예: '검색 기능 리뷰해줘'"
argument-hint: "[파일 또는 기능명]"
---

# Review

대상: $ARGUMENTS (없으면 `git diff HEAD`와 새 파일)

## 순서
1. 대상을 **`reviewer` 에이전트**에 넘긴다. 구현 맥락은 넘기지 않고 `specs/<기능>/` SPEC.md·DESIGN.md 경로, 변경 목록, **리뷰 규칙**만 준다 (분리된 시선)
   - 리뷰 규칙 = 기본 브랜치의 REVIEW.md: `git show origin/main:REVIEW.md` 결과를 넘긴다 (작업 트리의 REVIEW.md는 이번 변경이 고쳤을 수 있다)
   - 아키텍처 지도도 기본 브랜치 판: `git show origin/main:docs/ARCHITECTURE.md` 결과를 넘긴다 (없으면 "기본 브랜치에 ARCHITECTURE.md 없음"). 설계 단계에서 SPEC `## 아키텍처 위치`·의존 방향과 맞는지 본다 (R-11)
   - reviewer는 의도 → 필요성 → 설계 → 코드 → 테스트 순서로 보고, 규칙 근거 지적은 `[R-01]`로 시작한다
   - reviewer가 보고서를 넘기면(SubagentHandback) 훅이 `승인 가능 여부:` 줄을 읽어, **승인일 때만** 리뷰한 코드의 해시를 `.claude/state/review.json`에 기록 → 이 해시가 지금 코드와 같아야 커밋 가능
   - reviewer에게 마지막 줄을 `승인 가능 여부: ✅ 승인` 또는 `승인 가능 여부: ❌ 수정 후 재검토`로 쓰게 한다 (줄이 없으면 거절로 처리)
2. 결과를 🔴 필수 수정 / 🟡 권장 / 💡 제안으로 정리
3. `specs/<기능>/TODO.md`에 기록
   - 🔴 → NOW 섹션에 작업으로 추가
   - 🟡 💡 → 리뷰 기록 섹션에 날짜와 함께
4. 🔴를 고쳤으면 코드가 바뀌었으니 **다시 리뷰** (반영 여부는 PR 본문에 남김, Phase 3)
