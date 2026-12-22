"""PR 위험 점수: 사람이 볼 PR과 시스템이 넘길 PR을 가른다. 모델이 아니라 경로·규모로 계산한다.

점수 규칙은 pr-review-lite `kit/review.py`의 score()를 옮겼다
(https://github.com/jha0313/skills_repo/tree/main/pr-review-lite, MIT License,
Copyright (c) 2026 PR Review Lite contributors).
더한 것: 하네스·지침 경로는 HIGH 고정. 원본 규칙으로는 guard.py가 MEDIUM,
test_guard.py·reviewer.md가 LOW라서 안전 장치를 약하게 하는 PR이 자동 머지될 수 있다.

입력: stdin의 REST 파일 배열 (`gh api --paginate repos/O/R/pulls/N/files | jq -s add`).
출력: {"score", "grade", "signal", "reasons"} JSON 한 줄.
"""

import json
import re
import sys

SIGNAL = {"low": "green", "medium": "orange", "high": "red"}

# 원본: 결제·권한·마이그레이션·배포·시크릿·워크플로
SENSITIVE = re.compile(
    r"(?:^|[/.\-_])(?:payments?|billing|checkout|refunds?|settlement|auth|"
    r"permissions?|migrations?|deploy|secrets?|workflows)(?:$|[/.\-_])"
)
# 하네스: 바뀌면 에이전트의 행동·검사·머지 규칙이 바뀐다 (지침도 코드다)
HARNESS_PREFIXES = (".claude/", ".github/")
HARNESS_FILES = {"review.md", "docs/plan.md", "docs/architecture.md"}  # 지도: Phase 7
# 어느 폴더에 있든: 에이전트에게 지시로 로드되거나, 테스트·린트·타입 검사를 끌 수 있는 파일
HARNESS_NAMES = {
    "claude.md",
    "claude.local.md",
    "agents.md",
    "conftest.py",
    "pyproject.toml",
    "pytest.ini",
    "setup.cfg",
    "tox.ini",
    "mypy.ini",
    "ruff.toml",
    ".ruff.toml",
    ".mcp.json",
}
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")


def grade(value: int) -> str:
    return "high" if value >= 70 else "medium" if value >= 25 else "low"


def is_harness(path: str) -> bool:
    return (
        path.startswith(HARNESS_PREFIXES)
        or path in HARNESS_FILES
        or path.rsplit("/", 1)[-1] in HARNESS_NAMES
    )


def _presentation_or_tests(path: str) -> bool:
    parts = re.split(r"[/._-]+", path)
    return any(
        p in {"docs", "tests", "test", "spec", "snapshots", "locales", "i18n"}
        for p in parts
    ) or path.endswith((".md", ".css", ".scss", ".svg"))


def _changed_lines(patch: str) -> int:
    count, in_hunk = 0, False
    for line in patch.split("\n"):
        if HUNK.match(line):
            in_hunk = True
        elif in_hunk and line[:1] in {"+", "-"}:
            count += 1
    return count


def incomplete_patch(file: dict) -> bool:
    """GitHub은 큰·바이너리 파일의 patch를 생략한다 → 리뷰어가 본 diff가 전부가 아니다."""
    patch = file.get("patch")
    if not patch:
        return file.get("status") != "renamed" or bool(
            file.get("additions") or file.get("deletions")
        )
    return _changed_lines(patch) != file["additions"] + file["deletions"]


def score(files: list[dict]) -> dict:
    paths = [
        path.lower()
        for f in files
        for path in (f["filename"], f.get("previous_filename"))
        if path
    ]
    reasons: list[tuple[int, str]] = []
    if any(is_harness(p) for p in paths):
        reasons.append((75, "하네스·지침 경로 변경"))
    else:
        behavior = [p for p in paths if not _presentation_or_tests(p)]
        if any(SENSITIVE.search(p) for p in behavior):
            reasons.append((72, "민감한 동작 경로 변경"))
        elif behavior:
            reasons.append((32, "동작 코드 또는 설정 변경"))
        elif files:
            reasons.append((8, "문서·테스트 범위"))
    churn = sum(f["additions"] + f["deletions"] for f in files)
    if churn > 200:
        reasons.append((12, "변경 200줄 초과"))
    if len(files) > 10:
        reasons.append((10, "파일 10개 초과"))
    if any(incomplete_patch(f) for f in files):
        reasons.append((24, "diff 일부를 볼 수 없음"))
    value = min(100, sum(points for points, _ in reasons))
    return {
        "score": value,
        "grade": grade(value),
        "reasons": [f"{label} +{points}" for points, label in reasons],
    }


def main(argv: list[str]) -> int:
    result = score(json.load(sys.stdin) or [])
    result["signal"] = SIGNAL[result["grade"]]
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
