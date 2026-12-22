"""자동 머지 판정. 모델은 신호만 내고, 머지 여부는 이 코드가 정한다 (LEARNING: 안전 조건을 모델 순종에 맡기지 않음).

규칙은 pr-review-lite `kit/review.py`의 merge_allowed·ci_status·github_review를 옮겼다
(https://github.com/jha0313/skills_repo/tree/main/pr-review-lite, MIT License,
Copyright (c) 2026 PR Review Lite contributors).
원본과 다른 점: 리뷰 신호가 없으면 머지하지 않는다, fork PR 제외, 하네스 경로는 risk_score가 HIGH로 고정.

머지 조건 (하나라도 어긋나면 보류):
  같은 저장소 · open · draft 아님 · 기본 브랜치 대상 · 신호가 지금 head 커밋의 것 ·
  리뷰한 제목·본문·대상 브랜치 그대로 · 그 뒤 새 리뷰 없음 · 위험·의도·설계·테스트·지적 중
  가장 높은 신호가 🔴 아님 · 필수 체크 포함 CI 통과(진행 중이면 기다림) · 머지 직전에 다시 읽어도 그대로

  validate: claude-review job의 run 단계. 모델이 쓴 신호 파일을 검사·정규화한다
  gate:     auto-merge job. 기본 브랜치 판으로 실행한다 (PR head 코드를 실행하지 않음)
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
import risk_score  # noqa: E402

RANK = {"green": 0, "orange": 1, "red": 2}
ASSESSMENTS = ("intent", "architecture", "tests")
FINDINGS = ("blocking", "suggestion", "minor")
SHA = re.compile(r"^[0-9a-f]{40}$")
FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
BOT = "github-actions[bot]"
MARKER = "<!-- claude-review -->"

Api = Callable[..., Any]


def _check_shape(data: Any) -> None:
    if not isinstance(data, dict):
        raise ValueError("신호가 JSON 객체가 아니다")
    for key in ASSESSMENTS:
        item = data.get(key)
        if not isinstance(item, dict) or item.get("grade") not in RANK:
            raise ValueError(f"{key}.grade는 green·orange·red 중 하나여야 한다")
        if not isinstance(item.get("reason"), str):
            raise ValueError(f"{key}.reason이 없다")
    findings = data.get("findings")
    if not isinstance(findings, dict):
        raise ValueError("findings가 없다")
    for key in FINDINGS:
        value = findings.get(key)
        if type(value) is not int or value < 0:
            raise ValueError(f"findings.{key}는 0 이상의 정수여야 한다")


def _verdict(comments: list[dict], after_id: int) -> str:
    """이번 실행이 남긴 리뷰 댓글의 판정 줄. 정확한 승인이 아니면 reject → overall 🔴.
    신호 파일의 등급·지적 수는 댓글과 대조하지 않는다 (판정 줄만)."""
    mine = [
        c
        for c in comments
        if c.get("id", 0) > after_id
        and (c.get("user") or {}).get("login") == BOT
        and (c.get("body") or "").startswith(MARKER)
    ]
    if not mine:
        raise ValueError("이번 실행의 리뷰 댓글이 없다")
    body = max(mine, key=lambda c: c["id"])["body"]
    # .claude/hooks/gate.py `_approved`와 같은 규칙: 마지막 판정 줄이 '✅ 승인'으로 시작하고 ❌가 없을 때만
    verdicts = [
        line.split(":", 1)[1]
        for line in body.splitlines()
        if line.strip().lstrip("#*- ").startswith("승인 가능 여부") and ":" in line
    ]
    last = verdicts[-1].strip(" *") if verdicts else ""
    return "approve" if last.startswith("✅ 승인") and "❌" not in last else "reject"


def fingerprint(pr: dict) -> str:
    """리뷰가 의도를 판단한 근거: 제목·본문·대상 브랜치. 커밋이 같아도 이것이 바뀌면 옛 리뷰다."""
    reviewed = [pr["title"], pr.get("body") or "", pr["base"]["ref"]]
    return hashlib.sha256(json.dumps(reviewed).encode()).hexdigest()


def validate(
    data: Any,
    head: str,
    pr: int,
    comments: list[dict],
    after_id: int,
    info: dict,
) -> dict:
    _check_shape(data)
    if not SHA.match(head):
        raise ValueError("head는 40자리 커밋 SHA여야 한다")
    out = {key: data[key] for key in (*ASSESSMENTS, "findings")}
    return {
        **out,
        "pr": pr,
        "head_sha": head,
        "verdict": _verdict(comments, after_id),
        "reviewed": fingerprint(info),
    }


def load_signal(path: Path) -> dict | None:
    """auto-merge 쪽: 검증된 신호만 받는다. 없거나 모양이 다르면 None → 보류."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        _check_shape(data)
    except (OSError, ValueError):
        return None
    if (
        not SHA.match(str(data.get("head_sha", "")))
        or not FINGERPRINT.match(str(data.get("reviewed", "")))
        or data.get("verdict") not in {"approve", "reject"}
        or type(data.get("pr")) is not int
    ):
        return None
    return data


def overall(risk_signal: str, signal: dict) -> str:
    grades = [risk_signal, *(signal[k]["grade"] for k in ASSESSMENTS)]
    findings = signal["findings"]
    if findings["blocking"] or signal["verdict"] == "reject":
        grades.append("red")
    elif findings["suggestion"]:
        grades.append("orange")
    return max(grades, key=RANK.__getitem__)


def ci_status(
    checks: list[dict],
    status: dict,
    exclude: set[str] | frozenset[str] = frozenset(),
    require: set[str] | frozenset[str] = frozenset(),
) -> str:
    # 같은 이름은 최근 것만: 취소된 옛 실행이 새 성공을 막거나, 옛 성공이 새 실패를 가리지 않게
    latest = {c.get("name"): c for c in sorted(checks, key=lambda c: c.get("id", 0))}
    checks = [c for name, c in latest.items() if name not in exclude]
    names = {c.get("name") for c in checks}
    conclusions = {c.get("conclusion") for c in checks if c["status"] == "completed"}
    combined = status.get("state") if status.get("total_count") else None
    if conclusions - {"success", "neutral", "skipped"} or combined in {
        "error",
        "failure",
    }:
        return "failed"
    if (
        any(c["status"] != "completed" for c in checks)
        or combined == "pending"
        or not require
        <= names  # 필수 체크가 아직 생기지 않았다 (CI가 안 돌았으면 끝내 보류)
    ):
        return "pending"
    # 필수 체크는 그 자체가 success여야 한다 (skipped·neutral이면 다른 체크가 성공해도 통과 아님)
    required_ok = all(
        c.get("conclusion") == "success" for c in checks if c.get("name") in require
    )
    if required_ok and ("success" in conclusions or combined == "success"):
        return "passed"
    return "unknown"


def _same_pr(a: dict, b: dict) -> bool:
    return (
        b["state"] == "open"
        and not b["draft"]
        and a["head"]["sha"] == b["head"]["sha"]
        and a["base"]["sha"] == b["base"]["sha"]
        and fingerprint(a) == fingerprint(b)
    )


def _latest_review(api: Api, repo: str, head: str) -> str:
    """이 커밋을 가장 최근에 리뷰한 실행 `id/attempt`. 건너뛴 실행(다른 사람의 이벤트)은 뺀다."""
    runs = api(
        "GET",
        f"repos/{repo}/actions/workflows/claude-review.yml/runs"
        f"?event=pull_request&head_sha={head}&per_page=100",
    )["workflow_runs"]
    ids = [(r["id"], r["run_attempt"]) for r in runs if r["conclusion"] != "skipped"]
    return "/".join(map(str, max(ids, default=())))


def run_gate(
    api: Api,
    repo: str,
    number: int,
    signal: dict | None,
    review_run: str,
    *,
    wait_minutes: int = 20,
    exclude: set[str] | frozenset[str] = frozenset(),
    require: set[str] | frozenset[str] = frozenset(),
    sleep: Callable[[float], Any] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[bool, str]:
    """(머지했나, 이유). GitHub이 머지를 거절하면 RuntimeError."""
    if signal is None:
        return False, "보류: 검증된 리뷰 신호가 없다"
    endpoint = f"repos/{repo}/pulls/{number}"
    pr = api("GET", endpoint)
    if pr["state"] != "open" or pr["draft"]:
        return False, "보류: draft이거나 닫힌 PR이다"
    if (pr["head"].get("repo") or {}).get("full_name") != repo:
        return False, "보류: fork PR은 자동 머지하지 않는다"
    if pr["base"]["ref"] != pr["base"]["repo"]["default_branch"]:
        return False, "보류: 기본 브랜치로 가는 PR이 아니다"
    head = pr["head"]["sha"]
    if signal["pr"] != number or signal["head_sha"] != head:
        return False, "보류: 리뷰 신호가 지금 head 커밋의 것이 아니다"
    if signal["reviewed"] != fingerprint(pr):
        return False, "보류: 리뷰 뒤에 제목·본문·대상 브랜치가 바뀌었다"

    files = api("GET", endpoint + "/files?per_page=100")
    if "changed_files" in pr and len(files) != pr["changed_files"]:
        return False, "보류: 변경 파일 목록이 불완전하다"
    risk = risk_score.score(files)
    total = overall(risk_score.SIGNAL[risk["grade"]], signal)
    summary = f"위험 {risk['grade']} {risk['score']}점 · 전체 신호 {total}"
    if total == "red":
        return False, f"보류: {summary} ({', '.join(risk['reasons'])})"

    def ci() -> str:
        commit = f"repos/{repo}/commits/{head}"
        return ci_status(
            api("GET", commit + "/check-runs?filter=latest&per_page=100"),
            api("GET", commit + "/status"),
            exclude,
            require,
        )

    deadline = clock() + wait_minutes * 60
    state = ci()
    while state == "pending" and clock() < deadline:
        sleep(30)
        state = ci()
    if state != "passed":
        return False, f"보류: CI {state} · {summary}"

    latest = api("GET", endpoint)
    if not _same_pr(pr, latest):
        return False, "보류: 리뷰 뒤에 PR이 바뀌었다 (커밋·base·제목·본문·draft·상태)"
    # 커밋·본문이 같아도 다시 리뷰할 수 있다(draft → Ready). 옛 승인으로 새 ❌를 앞지르지 않게
    if _latest_review(api, repo, head) != review_run:
        return False, "보류: 이 커밋에 더 새 리뷰가 있다"
    result = api("PUT", endpoint + "/merge", {"sha": head})
    if not (result or {}).get("merged"):
        raise RuntimeError(
            "GitHub이 머지를 거절했다. 저장소의 머지 조건(Ruleset)을 확인"
        )
    return True, f"머지함: {summary} · CI passed"


def gh_api(method: str, endpoint: str, data: dict | None = None) -> Any:
    args = ["gh", "api", "--method", method, endpoint]
    page = method == "GET" and ("/files" in endpoint or "/check-runs" in endpoint)
    if page:
        args += ["--paginate", "--slurp"]
    if data is not None:
        args += ["--input", "-"]
    out = subprocess.run(
        args,
        input=None if data is None else json.dumps(data).encode(),
        capture_output=True,
        check=True,
    ).stdout
    result = json.loads(out) if out else None
    if page:
        key = "check_runs" if "/check-runs" in endpoint else None
        return [item for p in result or [] for item in (p[key] if key else p)]
    return result


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("--signal", type=Path, required=True)
    v.add_argument("--head", required=True)
    v.add_argument("--pr", type=int, required=True)
    v.add_argument("--comments", type=Path, required=True)
    v.add_argument("--after-id", type=int, required=True)
    v.add_argument("--pr-json", type=Path, required=True, help="리뷰 전에 저장한 PR")
    v.add_argument("--out", type=Path, required=True)
    g = sub.add_parser("gate")
    g.add_argument("--repo", required=True)
    g.add_argument("--pr", type=int, required=True)
    g.add_argument("--signal", type=Path, required=True)
    g.add_argument("--review-run", required=True, help="신호를 만든 실행 id/attempt")
    g.add_argument("--wait-minutes", type=int, default=20)
    g.add_argument("--exclude", action="append", default=[])
    g.add_argument("--require", action="append", default=[], help="필수 체크 이름")
    args = p.parse_args(argv)

    if args.cmd == "validate":
        try:
            data = json.loads(args.signal.read_text(encoding="utf-8"))
            comments = json.loads(args.comments.read_text(encoding="utf-8")) or []
            info = json.loads(args.pr_json.read_text(encoding="utf-8"))
            out = validate(data, args.head, args.pr, comments, args.after_id, info)
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"리뷰 신호 불량: {e}")
            return 1
        args.out.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        print(f"리뷰 신호: {json.dumps(out, ensure_ascii=False)}")
        return 0

    ok, why = run_gate(
        gh_api,
        args.repo,
        args.pr,
        load_signal(args.signal),
        args.review_run,
        wait_minutes=args.wait_minutes,
        exclude=set(args.exclude),
        require=set(args.require),
    )
    print(why)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
