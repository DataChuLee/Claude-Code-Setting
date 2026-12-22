"""merge_gate.py: 자동 머지는 모델의 말이 아니라 이 판정이 한다. 하나라도 어긋나면 보류(fail closed)."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import merge_gate  # noqa: E402

HEAD = "a" * 40
BASE = "b" * 40
REPO = "owner/repo"
BOT = "github-actions[bot]"


def _signal(
    intent: str = "green",
    arch: str = "green",
    tests: str = "green",
    blocking: int = 0,
    suggestion: int = 0,
) -> dict:
    return {
        "intent": {"grade": intent, "reason": "의도와 diff가 맞다"},
        "architecture": {"grade": arch, "reason": "기존 구조"},
        "tests": {"grade": tests, "reason": "테스트 추가"},
        "findings": {"blocking": blocking, "suggestion": suggestion, "minor": 0},
    }


def _comment(id: int, verdict: str = "✅ 승인", login: str = BOT) -> dict:
    body = f"<!-- claude-review -->\n리뷰\n승인 가능 여부: {verdict}"
    return {"id": id, "user": {"login": login}, "body": body}


# --- validate: 모델이 쓴 신호 파일을 검사해 정규화한다 ---


def test_validate_adds_head_and_verdict() -> None:
    out = merge_gate.validate(_signal(), HEAD, 7, [_comment(5)], after_id=4)
    assert out["head_sha"] == HEAD and out["pr"] == 7 and out["verdict"] == "approve"


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {**_signal(), "intent": {"grade": "blue", "reason": "x"}},
        {**_signal(), "tests": None},
        {**_signal(), "findings": {"blocking": -1, "suggestion": 0, "minor": 0}},
        {**_signal(), "findings": {"blocking": "0", "suggestion": 0, "minor": 0}},
        [],
    ],
)
def test_validate_rejects_bad_shape(bad: Any) -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(bad, HEAD, 7, [_comment(5)], after_id=4)


def test_validate_requires_new_review_comment() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(_signal(), HEAD, 7, [_comment(4)], after_id=4)


def test_validate_ignores_comment_from_other_user() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(
            _signal(), HEAD, 7, [_comment(5, login="someone")], after_id=4
        )


def test_validate_reject_verdict_is_kept() -> None:
    out = merge_gate.validate(
        _signal(), HEAD, 7, [_comment(5, "❌ 수정 후 재검토")], after_id=4
    )
    assert out["verdict"] == "reject"


_VERDICTS = [  # gate.py(test_gate.py)와 같은 규칙 — 정확한 승인만 approve, 나머지는 reject (리뷰 🔴 1)
    ("승인 가능 여부: ✅ 승인", "approve"),
    ("**승인 가능 여부**: ✅ 승인", "approve"),
    ("승인 가능 여부: 승인", "reject"),
    ("승인 가능 여부: 승인 불가", "reject"),
    (
        "승인 가능 여부: ✅ 승인 불가",
        "approve",
    ),  # gate.py와 같음: '✅ 승인'으로 시작
    ("승인 가능 여부: ✅ 승인 / ❌ 수정 후 재검토", "reject"),  # 템플릿 줄 그대로
    ("승인 가능 여부: ❌ 수정 후 재검토 (✅ 아님)", "reject"),
    ("좋아 보입니다", "reject"),  # 판정 줄 없음
]


@pytest.mark.parametrize(("line", "verdict"), _VERDICTS)
def test_validate_verdict_matches_gate_rule(line: str, verdict: str) -> None:
    c = {"id": 5, "user": {"login": BOT}, "body": f"<!-- claude-review -->\n{line}"}
    assert merge_gate.validate(_signal(), HEAD, 7, [c], 4)["verdict"] == verdict


def test_verdict_rule_matches_local_gate() -> None:
    # 같은 규칙이 두 곳에 있다 (auto-merge는 .claude/hooks를 받지 않음) → 한쪽만 바뀌면 빨간불
    sys.path.insert(0, str(Path(__file__).parents[2] / ".claude" / "hooks"))
    import gate  # noqa: PLC0415

    for line, verdict in _VERDICTS:
        c = {"id": 5, "user": {"login": BOT}, "body": f"<!-- claude-review -->\n{line}"}
        got = merge_gate.validate(_signal(), HEAD, 7, [c], 4)["verdict"]
        assert (got == "approve") is gate._approved(line), line
        assert got == verdict, line


def test_validate_rejects_bad_head() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(_signal(), "main", 7, [_comment(5)], after_id=4)


# --- overall: 가장 높은 신호 ---


def test_overall_is_highest_signal() -> None:
    sig = merge_gate.validate(_signal(arch="orange"), HEAD, 7, [_comment(5)], 4)
    assert merge_gate.overall("green", sig) == "orange"
    assert merge_gate.overall("red", sig) == "red"


def test_overall_blocking_finding_is_red() -> None:
    sig = merge_gate.validate(_signal(blocking=1), HEAD, 7, [_comment(5)], 4)
    assert merge_gate.overall("green", sig) == "red"


def test_overall_suggestion_is_orange() -> None:
    sig = merge_gate.validate(_signal(suggestion=2), HEAD, 7, [_comment(5)], 4)
    assert merge_gate.overall("green", sig) == "orange"


def test_overall_reject_verdict_is_red() -> None:
    sig = merge_gate.validate(_signal(), HEAD, 7, [_comment(5, "❌ 수정 후 재검토")], 4)
    assert merge_gate.overall("green", sig) == "red"


# --- ci_status (pr-review-lite 원본 규칙) ---


def _run(name: str, status: str = "completed", conclusion: str = "success") -> dict:
    return {"name": name, "status": status, "conclusion": conclusion}


def test_ci_passed_needs_a_success() -> None:
    assert merge_gate.ci_status([_run("check")], {"total_count": 0}) == "passed"
    assert merge_gate.ci_status([], {"total_count": 0}) == "unknown"
    assert (
        merge_gate.ci_status([_run("x", conclusion="skipped")], {"total_count": 0})
        == "unknown"
    )


def test_ci_failure_and_pending() -> None:
    assert (
        merge_gate.ci_status([_run("check", conclusion="failure")], {"total_count": 0})
        == "failed"
    )
    assert (
        merge_gate.ci_status(
            [_run("check"), _run("qa", status="in_progress", conclusion="")],
            {"total_count": 0},
        )
        == "pending"
    )
    assert (
        merge_gate.ci_status([_run("check")], {"total_count": 1, "state": "failure"})
        == "failed"
    )


def test_ci_requires_named_check() -> None:
    # 필수 체크(ci의 check)가 아직 없으면 통과로 보지 않는다 (리뷰 🔴 2: review 체크 하나로 머지되던 구멍)
    only_review = [_run("review")]
    assert (
        merge_gate.ci_status(only_review, {"total_count": 0}, require={"check"})
        == "pending"
    )
    assert (
        merge_gate.ci_status(
            [_run("review"), _run("check")], {"total_count": 0}, require={"check"}
        )
        == "passed"
    )
    assert (
        merge_gate.ci_status(
            [_run("check", status="queued", conclusion="")],
            {"total_count": 0},
            require={"check"},
        )
        == "pending"
    )
    # 필수 체크가 skipped·neutral이면 다른 체크가 성공해도 통과가 아니다
    skipped = [_run("review"), _run("check", conclusion="skipped")]
    assert (
        merge_gate.ci_status(skipped, {"total_count": 0}, require={"check"})
        == "unknown"
    )


# --- run_gate: 전체 흐름. 가짜 GitHub API ---


class FakeGitHub:
    def __init__(self, signal: dict | None = None) -> None:
        self.pr: dict[str, Any] = {
            "number": 7,
            "state": "open",
            "draft": False,
            "head": {"sha": HEAD, "repo": {"full_name": REPO}},
            "base": {"sha": BASE, "ref": "main"},
        }
        self.files = [
            {
                "filename": "src/a.py",
                "additions": 1,
                "deletions": 0,
                "patch": "@@ -0,0 +1 @@\n+x",
            }
        ]
        self.checks: list[list[dict]] = [
            [_run("check")]
        ]  # 호출마다 하나씩 (마지막은 반복)
        self.status = {"total_count": 0}
        self.merged: list[dict] = []
        self.pr_reads = 0
        self.after_first_read: dict = {}
        self.merge_result = {"merged": True}

    def __call__(self, method: str, endpoint: str, data: dict | None = None) -> Any:
        if method == "PUT" and endpoint.endswith("/merge"):
            self.merged.append(data or {})
            return self.merge_result
        if endpoint == f"repos/{REPO}/pulls/7":
            self.pr_reads += 1
            if self.pr_reads > 1:
                self.pr = {**self.pr, **self.after_first_read}
            return self.pr
        if endpoint.startswith(f"repos/{REPO}/pulls/7/files"):
            return self.files
        if "/check-runs" in endpoint:
            return self.checks.pop(0) if len(self.checks) > 1 else self.checks[0]
        if endpoint.endswith("/status"):
            return self.status
        raise AssertionError(endpoint)


def _gate(gh: FakeGitHub, signal: dict | None, **kw: Any) -> tuple[bool, str]:
    sleeps: list[float] = []
    result = merge_gate.run_gate(
        gh,
        REPO,
        7,
        signal,
        wait_minutes=kw.get("wait", 20),
        require={"check"},
        sleep=sleeps.append,
        clock=kw.get("clock", iter(range(0, 10_000, 30)).__next__),
    )
    return result


def _valid(**kw: Any) -> dict:
    return merge_gate.validate(_signal(**kw), HEAD, 7, [_comment(5)], 4)


def test_merges_orange_with_ci_success_and_pins_sha() -> None:
    gh = FakeGitHub()
    ok, why = _gate(gh, _valid(arch="orange"))
    assert ok, why
    assert gh.merged == [{"sha": HEAD}]


def test_holds_without_signal() -> None:
    gh = FakeGitHub()
    ok, why = _gate(gh, None)
    assert not ok and "리뷰 신호" in why and not gh.merged


def test_holds_when_signal_is_for_other_head() -> None:
    gh = FakeGitHub()
    sig = _valid()
    sig["head_sha"] = "c" * 40
    ok, why = _gate(gh, sig)
    assert not ok and not gh.merged


def test_holds_red_signal() -> None:
    gh = FakeGitHub()
    ok, _ = _gate(gh, _valid(intent="red"))
    assert not ok and not gh.merged


def test_holds_high_risk_even_if_review_green() -> None:
    gh = FakeGitHub()
    gh.files = [
        {
            "filename": ".claude/hooks/guard.py",
            "additions": 1,
            "deletions": 0,
            "patch": "@@ -0,0 +1 @@\n+x",
        }
    ]
    ok, why = _gate(gh, _valid())
    assert not ok and "high" in why and not gh.merged


def test_holds_draft_pr() -> None:
    gh = FakeGitHub()
    gh.pr["draft"] = True
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged


def test_holds_fork_pr() -> None:
    gh = FakeGitHub()
    gh.pr["head"]["repo"] = {"full_name": "someone/fork"}
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged


def test_holds_closed_pr() -> None:
    gh = FakeGitHub()
    gh.pr["state"] = "closed"
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged


def test_holds_when_required_check_never_appears() -> None:
    gh = FakeGitHub()
    gh.checks = [[_run("review")]]
    ok, why = _gate(gh, _valid(), wait=1)
    assert not ok and "pending" in why and not gh.merged


def test_holds_ci_failure() -> None:
    gh = FakeGitHub()
    gh.checks = [[_run("check", conclusion="failure")]]
    ok, why = _gate(gh, _valid())
    assert not ok and "CI" in why and not gh.merged


def test_waits_for_pending_ci_then_merges() -> None:
    gh = FakeGitHub()
    pending = [_run("check", status="in_progress", conclusion="")]
    gh.checks = [pending, pending, [_run("check")]]
    ok, why = _gate(gh, _valid())
    assert ok, why


def test_holds_when_pending_ci_then_fails() -> None:
    gh = FakeGitHub()
    pending = [_run("check", status="in_progress", conclusion="")]
    gh.checks = [pending, [_run("check", conclusion="failure")]]
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged


def test_holds_when_ci_pending_past_deadline() -> None:
    gh = FakeGitHub()
    gh.checks = [[_run("check", status="in_progress", conclusion="")]]
    ok, why = _gate(gh, _valid(), wait=1)
    assert not ok and "pending" in why and not gh.merged


def test_holds_when_head_moves_before_merge() -> None:
    gh = FakeGitHub()
    gh.after_first_read = {"head": {"sha": "d" * 40, "repo": {"full_name": REPO}}}
    ok, why = _gate(gh, _valid())
    assert not ok and "바뀌" in why and not gh.merged


def test_holds_when_turned_back_to_draft_before_merge() -> None:
    gh = FakeGitHub()
    gh.after_first_read = {"draft": True}
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged


def test_merge_refused_by_github_is_error() -> None:
    gh = FakeGitHub()
    gh.merge_result = {"merged": False}
    with pytest.raises(RuntimeError):
        _gate(gh, _valid())


def test_load_signal_missing_file_is_none(tmp_path: Path) -> None:
    assert merge_gate.load_signal(tmp_path / "none.json") is None


def test_load_signal_rejects_unvalidated(tmp_path: Path) -> None:
    p = tmp_path / "s.json"
    p.write_text(json.dumps(_signal()), encoding="utf-8")  # head_sha·verdict 없음
    assert merge_gate.load_signal(p) is None
    p.write_text(json.dumps(_valid()), encoding="utf-8")
    assert merge_gate.load_signal(p) == _valid()
