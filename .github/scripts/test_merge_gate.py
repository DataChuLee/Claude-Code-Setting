"""merge_gate.py: 자동 머지는 모델의 말이 아니라 이 판정이 한다. 하나라도 어긋나면 보류(fail closed)."""

import copy
import json
import re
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
INFO: dict[str, Any] = {  # REST PR 응답에서 판정이 쓰는 부분
    "number": 7,
    "title": "저장 기능",
    "body": "변경 이유",
    "state": "open",
    "draft": False,
    "head": {"sha": HEAD, "repo": {"full_name": REPO}},
    "base": {"sha": BASE, "ref": "main", "repo": {"default_branch": "main"}},
}


def _base(ref: str, default: str) -> dict:
    return {"base": {"sha": BASE, "ref": ref, "repo": {"default_branch": default}}}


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
    out = merge_gate.validate(_signal(), HEAD, 7, [_comment(5)], after_id=4, info=INFO)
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
        merge_gate.validate(bad, HEAD, 7, [_comment(5)], after_id=4, info=INFO)


def test_validate_requires_new_review_comment() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(_signal(), HEAD, 7, [_comment(4)], after_id=4, info=INFO)


def test_validate_ignores_comment_from_other_user() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(
            _signal(), HEAD, 7, [_comment(5, login="someone")], after_id=4, info=INFO
        )


def test_validate_reject_verdict_is_kept() -> None:
    out = merge_gate.validate(
        _signal(), HEAD, 7, [_comment(5, "❌ 수정 후 재검토")], after_id=4, info=INFO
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
    assert merge_gate.validate(_signal(), HEAD, 7, [c], 4, INFO)["verdict"] == verdict


def test_verdict_rule_matches_local_gate() -> None:
    # 같은 규칙이 두 곳에 있다 (auto-merge는 .claude/hooks를 받지 않음) → 한쪽만 바뀌면 빨간불
    sys.path.insert(0, str(Path(__file__).parents[2] / ".claude" / "hooks"))
    import gate  # noqa: PLC0415

    for line, verdict in _VERDICTS:
        c = {"id": 5, "user": {"login": BOT}, "body": f"<!-- claude-review -->\n{line}"}
        got = merge_gate.validate(_signal(), HEAD, 7, [c], 4, INFO)["verdict"]
        assert (got == "approve") is gate._approved(line), line
        assert got == verdict, line


def test_validate_rejects_bad_head() -> None:
    with pytest.raises(ValueError):
        merge_gate.validate(_signal(), "main", 7, [_comment(5)], after_id=4, info=INFO)


# --- fingerprint: 리뷰한 제목·본문·대상 브랜치 ---


def test_fingerprint_is_sha256_hex_of_reviewed_content_only() -> None:
    fp = merge_gate.fingerprint(INFO)
    assert re.fullmatch(r"[0-9a-f]{64}", fp)
    moved = {**INFO, "draft": True, "head": {"sha": "c" * 40}}
    assert merge_gate.fingerprint(moved) == fp


def test_fingerprint_treats_null_body_as_empty() -> None:
    assert merge_gate.fingerprint({**INFO, "body": None}) == merge_gate.fingerprint(
        {**INFO, "body": ""}
    )


def test_fingerprint_does_not_collide_across_fields() -> None:
    contents = [
        ("a", "bc", "main"),
        ("ab", "c", "main"),
        ("bc", "a", "main"),
        ("a", "b\nc", "main"),
        ("a\nb", "c", "main"),
        ("a", "b\0c", "main"),
        ("a\0b", "c", "main"),
        ("a", "bcm", "ain"),
        ("a", "bc", "develop"),
    ]
    prints = {
        merge_gate.fingerprint({"title": title, "body": body, "base": {"ref": ref}})
        for title, body, ref in contents
    }
    assert len(prints) == len(contents)


def test_validate_records_fingerprint_of_pr_not_model_value() -> None:
    forged = {**_signal(), "reviewed": "0" * 64}
    out = merge_gate.validate(forged, HEAD, 7, [_comment(5)], 4, INFO)
    assert out["reviewed"] == merge_gate.fingerprint(INFO)


def _validate_args(tmp_path: Path) -> list[str]:
    files = {"signal": _signal(), "comments": [_comment(5)], "pr-json": INFO}
    args = ["validate", "--head", HEAD, "--pr", "7", "--after-id", "4"]
    for name, data in files.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        args += [f"--{name}", str(path)]
    return [*args, "--out", str(tmp_path / "out.json")]


def test_cli_validate_writes_signal_the_gate_accepts(tmp_path: Path) -> None:
    assert merge_gate.main(_validate_args(tmp_path)) == 0
    signal = merge_gate.load_signal(tmp_path / "out.json")
    assert signal and signal["reviewed"] == merge_gate.fingerprint(INFO)


def test_cli_validate_requires_pr_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _validate_args(tmp_path)
    at = args.index("--pr-json")
    with pytest.raises(SystemExit):
        merge_gate.main(args[:at] + args[at + 2 :])
    assert "--pr-json" in capsys.readouterr().err


# --- overall: 가장 높은 신호 ---


def test_overall_is_highest_signal() -> None:
    sig = merge_gate.validate(_signal(arch="orange"), HEAD, 7, [_comment(5)], 4, INFO)
    assert merge_gate.overall("green", sig) == "orange"
    assert merge_gate.overall("red", sig) == "red"


def test_overall_blocking_finding_is_red() -> None:
    sig = merge_gate.validate(_signal(blocking=1), HEAD, 7, [_comment(5)], 4, INFO)
    assert merge_gate.overall("green", sig) == "red"


def test_overall_suggestion_is_orange() -> None:
    sig = merge_gate.validate(_signal(suggestion=2), HEAD, 7, [_comment(5)], 4, INFO)
    assert merge_gate.overall("green", sig) == "orange"


def test_overall_reject_verdict_is_red() -> None:
    sig = merge_gate.validate(
        _signal(), HEAD, 7, [_comment(5, "❌ 수정 후 재검토")], 4, INFO
    )
    assert merge_gate.overall("green", sig) == "red"


# --- ci_status (pr-review-lite 원본 규칙) ---


def _run(
    name: str, status: str = "completed", conclusion: str = "success", id: int = 1
) -> dict:
    return {"id": id, "name": name, "status": status, "conclusion": conclusion}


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


@pytest.mark.parametrize("newest_first", [False, True])
@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (("completed", "cancelled"), ("completed", "success"), "passed"),
        (("completed", "success"), ("completed", "failure"), "failed"),
        (("completed", "success"), ("in_progress", ""), "pending"),
    ],
)
def test_ci_uses_only_newest_run_of_same_name(
    old: tuple[str, str], new: tuple[str, str], expected: str, newest_first: bool
) -> None:
    # id 9 → 10: 글자로 비교하면 순서가 뒤집힌다
    runs = [_run("check", *old, id=9), _run("check", *new, id=10)]
    if newest_first:
        runs.reverse()
    checks = [_run("review", id=20), *runs]  # 다른 이름의 더 큰 id에 묻히지 않는다
    assert (
        merge_gate.ci_status(checks, {"total_count": 0}, require={"check"}) == expected
    )


# --- run_gate: 전체 흐름. 가짜 GitHub API ---


class FakeGitHub:
    def __init__(self, signal: dict | None = None) -> None:
        self.pr: dict[str, Any] = copy.deepcopy(INFO)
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
        self.review_runs = [{"id": 100, "run_attempt": 1, "conclusion": "success"}]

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
        if "/actions/workflows/claude-review.yml/runs" in endpoint:
            assert f"head_sha={HEAD}" in endpoint
            return {"workflow_runs": self.review_runs}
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
        "100/1",
        wait_minutes=kw.get("wait", 20),
        require={"check"},
        sleep=sleeps.append,
        clock=kw.get("clock", iter(range(0, 10_000, 30)).__next__),
    )
    return result


def _valid(**kw: Any) -> dict:
    return merge_gate.validate(_signal(**kw), HEAD, 7, [_comment(5)], 4, INFO)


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


@pytest.mark.parametrize("when", ["before_gate", "while_waiting_ci"])
@pytest.mark.parametrize(
    "change",
    [
        {"title": "다른 제목"},
        {"body": "다른 본문"},
        # 기본 브랜치도 함께 바꿔 '기본 브랜치 아님' 검사가 아니라 지문이 잡는지 본다
        _base("develop", "develop"),
    ],
    ids=["title", "body", "base"],
)
def test_holds_when_reviewed_content_changes(change: dict, when: str) -> None:
    gh = FakeGitHub()
    if when == "before_gate":
        gh.pr.update(change)
    else:
        gh.after_first_read = change
    ok, _ = _gate(gh, _valid())
    assert not ok and not gh.merged
    # 이미 바뀐 PR은 CI를 기다리지 않고 첫 읽기에서 보류한다
    assert gh.pr_reads == (1 if when == "before_gate" else 2)


def test_holds_when_base_is_not_default_branch() -> None:
    gh = FakeGitHub()
    gh.pr.update(_base("develop", "main"))
    # 리뷰도 develop 대상으로 했다 → 지문은 맞고 대상만 틀리다
    signal = merge_gate.validate(_signal(), HEAD, 7, [_comment(5)], 4, gh.pr)
    ok, _ = _gate(gh, signal)
    assert not ok and not gh.merged


@pytest.mark.parametrize(
    "newer",
    [
        {"id": 101, "run_attempt": 1, "conclusion": "success"},  # ❌ 판정도 success다
        {"id": 101, "run_attempt": 1, "conclusion": None},
        {"id": 101, "run_attempt": 1, "conclusion": "cancelled"},
        {"id": 100, "run_attempt": 2, "conclusion": None},  # 같은 실행을 다시 돌림
    ],
)
def test_holds_when_a_newer_review_exists(newer: dict) -> None:
    # 같은 커밋·본문이라도 draft → Ready나 A→B→A 수정으로 리뷰가 다시 돌 수 있다
    gh = FakeGitHub()
    gh.review_runs = [r for r in gh.review_runs if r["id"] != newer["id"]] + [newer]
    ok, why = _gate(gh, _valid())
    assert not ok and "새 리뷰" in why and not gh.merged


def test_skipped_review_of_other_sender_does_not_block() -> None:
    gh = FakeGitHub()
    gh.review_runs.append({"id": 101, "run_attempt": 1, "conclusion": "skipped"})
    ok, why = _gate(gh, _valid())
    assert ok, why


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


@pytest.mark.parametrize("reviewed", [None, "", "a" * 63, "g" * 64])
def test_load_signal_requires_reviewed_fingerprint(
    tmp_path: Path, reviewed: str | None
) -> None:
    p = tmp_path / "s.json"
    signal = {**_valid(), "reviewed": reviewed}
    if reviewed is None:
        del signal["reviewed"]
    p.write_text(json.dumps(signal), encoding="utf-8")
    assert merge_gate.load_signal(p) is None
