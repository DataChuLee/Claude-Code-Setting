"""워크플로 구조 규칙.

1. 조용한 성공 환류 (LEARNING): claude-code-action은 '성공'으로 끝나도 결과물(PR·댓글)이 없을 수 있다
   (HARNESS Phase 4 실패 5·10). 에이전트를 돌리는 모든 job은 결과 확인 단계와 실패 알림 단계를 가진다.
2. 공급망: 외부 action은 태그가 아니라 커밋 SHA로 고정한다 (태그는 옮겨질 수 있고, 이 job들은 쓰기 토큰·OAuth 토큰을 쥔다).
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).parent.parent / "workflows"
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def _workflow_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


def _external_uses() -> list:
    found = []
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc.get("jobs", {}).items():
            # job 수준 uses(재사용 워크플로)와 step 수준 uses 모두. ./ 로 시작하면 이 저장소 파일
            for uses in [
                job.get("uses"),
                *(s.get("uses") for s in job.get("steps", [])),
            ]:
                if uses and not str(uses).startswith("./"):
                    found.append(
                        pytest.param(str(uses), id=f"{path.name}:{name}:{uses}")
                    )
    return found


def test_external_actions_exist() -> None:
    assert _external_uses()  # 0이면 아래 검사가 아무것도 안 봄


@pytest.mark.parametrize("uses", _external_uses())
def test_external_action_is_pinned_to_commit_sha(uses: str) -> None:
    assert PINNED.match(uses), f"{uses}: 커밋 SHA(40자리)로 고정하고 태그는 주석으로"


def _agent_jobs() -> list:
    jobs = []
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc.get("jobs", {}).items():
            steps = job.get("steps", [])
            if any(
                str(s.get("uses", "")).startswith("anthropics/claude-code-action")
                for s in steps
            ):
                job_id = f"{path.name}:{name}"
                jobs.append(pytest.param(job_id, steps, id=job_id))
    return jobs


def test_agent_jobs_exist() -> None:
    # spec·build·fix·review — 0이면 아래 검사가 아무것도 안 봄
    assert len(_agent_jobs()) >= 4


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_checks_outcome_then_notifies_on_failure(
    job: str, steps: list[dict]
) -> None:
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    after = steps[agent + 1 :]
    check = next(
        (
            i
            for i, s in enumerate(after)
            if str(s.get("name", "")).startswith("결과 확인")
        ),
        None,
    )
    assert check is not None, f"{job}: claude 단계 뒤에 '결과 확인' 단계가 없다"
    notifies = [str(s.get("if", "")) for s in after[check + 1 :]]
    assert any("failure()" in c and "!failure()" not in c for c in notifies), (
        f"{job}: '결과 확인' 뒤에 failure()로 사람에게 알리는 단계가 없다"
    )


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_diagnoses_why_it_stopped(job: str, steps: list[dict]) -> None:
    # 결과가 없을 때 "왜"가 로그에 없으면 원인을 못 찾는다 (P4 실패 10 build, 후속 fix 실전 — 2회)
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    assert steps[agent].get("id") == "claude", f"{job}: claude 단계에 id: claude가 없다"
    diag = [
        i
        for i, s in enumerate(steps)
        if "agent_diagnose.py" in str(s.get("run", ""))
        and "steps.claude.outputs.execution_file" in str(s.get("env", {}))
    ]
    assert diag and diag[0] > agent, f"{job}: claude 단계 뒤에 진단 단계가 없다"
    step = steps[diag[0]]
    cond, run = str(step.get("if", "")), str(step.get("run", ""))
    assert "failure()" in cond or "always()" in cond, f"{job}: 실패할 때 돌지 않는다"
    # 모델 출력이 워크플로 명령(::error:: 등)으로 해석되지 않게
    assert "::stop-commands::" in run, f"{job}: stop-commands 감싸기가 없다"
    # 샌드박스 밖 run 단계다. 에이전트가 고칠 수 있는 작업 트리 파일을 실행하지 않는다 (리뷰 🔴)
    assert '"$RUNNER_TEMP/agent_diagnose.py"' in run, (
        f"{job}: 실행 전 사본을 쓰지 않는다"
    )


@pytest.mark.parametrize(("job", "steps"), _agent_jobs())
def test_agent_job_judges_with_copy_made_before_agent(
    job: str, steps: list[dict]
) -> None:
    # 판정·진단 스크립트는 에이전트 실행 전에 $RUNNER_TEMP로 떠 둔 사본을 쓴다
    agent = max(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    before = " ".join(str(s.get("run", "")) for s in steps[:agent])
    after = " ".join(str(s.get("run", "")) for s in steps[agent + 1 :])
    for script in re.findall(r"\.github/scripts/(\w+\.py)", after):
        pytest.fail(f"{job}: 에이전트 뒤에 작업 트리의 {script}를 실행한다")
    for script in re.findall(r'"\$RUNNER_TEMP/(\w+\.py)"', after):
        assert script in before and "RUNNER_TEMP" in before, (
            f"{job}: {script} 사본을 에이전트 실행 전에 만들지 않는다"
        )
    # PR 브랜치를 체크아웃한 job(review·fix)은 작업 트리가 이전 라운드 에이전트의 코드다
    # → 사본도 기본 브랜치 판에서 떠야 한다 (리뷰 2차 🔴)
    if any(
        s.get("with", {}).get("ref")
        for s in steps
        if "checkout" in str(s.get("uses", ""))
    ):
        assert 'git show "origin/' in before and "cp .github/scripts" not in before, (
            f"{job}: PR 브랜치 job인데 사본을 기본 브랜치 판에서 뜨지 않는다"
        )


def test_build_requires_owner_thumbs_up_before_agent() -> None:
    # 봇 SPEC 승인은 모델이 아니라 에이전트 실행 전 단계가 판단한다 (LEARNING: 안전 조건을 모델 순종에 맡기지 않음)
    doc = yaml.safe_load((WORKFLOWS / "agent-build.yml").read_text(encoding="utf-8"))
    steps = doc["jobs"]["build"]["steps"]
    agent = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    assert any("spec_approval.py" in str(s.get("run", "")) for s in steps[:agent])


def test_spec_outcome_check_runs_format_check_copy() -> None:
    # 질문마다 제안 — 스킬 문장이 아니라 결과 확인 단계가 검사한다 (LEARNING: SPEC 답 전달 2회째)
    doc = yaml.safe_load((WORKFLOWS / "agent-spec.yml").read_text(encoding="utf-8"))
    steps = doc["jobs"]["spec"]["steps"]
    check = next(s for s in steps if str(s.get("name", "")).startswith("결과 확인"))
    assert '"$RUNNER_TEMP/spec_format.py"' in str(check.get("run", ""))


# --- Phase 6: 자동 머지 (pr-review-lite 방식). 머지는 기계 판정만, PR head 코드는 실행하지 않는다 ---


def _doc(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def test_auto_merge_runs_only_base_branch_code() -> None:
    doc = _doc("auto-merge.yml")
    assert doc.get("permissions") == {}, "워크플로 기본 권한은 비워 둔다"
    (job,) = doc["jobs"].values()
    checkouts = [s for s in job["steps"] if "checkout" in str(s.get("uses", ""))]
    assert checkouts, "판정 스크립트를 받을 checkout이 없다"
    for s in checkouts:
        w = s.get("with", {})
        assert "ref" not in w, (
            "PR head를 checkout하지 않는다 (workflow_run은 기본 브랜치)"
        )
        assert w.get("persist-credentials") is False


def test_auto_merge_merges_only_through_merge_gate() -> None:
    text = (WORKFLOWS / "auto-merge.yml").read_text(encoding="utf-8")
    assert "merge_gate.py gate" in text
    # 머지 호출은 merge_gate 안에만 (워크플로에 직접 머지 명령을 두지 않는다)
    assert not re.search(r"gh pr merge|/merge\b|enablePullRequestAutoMerge", text)
    job = next(iter(_doc("auto-merge.yml")["jobs"].values()))
    assert "workflow_run.conclusion == 'success'" in job["if"]
    assert "head_repository.full_name == github.repository" in job["if"]


def test_contents_write_only_in_auto_merge_job_not_review_or_ci() -> None:
    # 머지 권한은 auto-merge job에만. 에이전트가 도는 claude-review와 ci는 넓히지 않는다
    (job,) = _doc("auto-merge.yml")["jobs"].values()
    assert job["permissions"]["contents"] == "write"
    for name in ("claude-review.yml", "ci.yml"):
        doc = _doc(name)
        perms = [doc.get("permissions") or {}] + [
            j.get("permissions") or {} for j in doc["jobs"].values()
        ]
        assert all(p.get("contents") != "write" for p in perms), name


def test_auto_merge_names_its_review_run_and_reports_ci_hold() -> None:
    text = (WORKFLOWS / "auto-merge.yml").read_text(encoding="utf-8")
    assert "workflow_run.id }}/${{ github.event.workflow_run.run_attempt }}" in text
    assert '--review-run "$REVIEW_RUN"' in text
    # CI 때문에 멈춘 LOW·MEDIUM은 보는 사람이 없다 → 댓글로 알린다
    assert "보류: CI" in text


def test_auto_merge_requires_ci_check() -> None:
    # 필수 체크가 없으면 통과로 보지 않는다 (리뷰 🔴 2)
    text = (WORKFLOWS / "auto-merge.yml").read_text(encoding="utf-8")
    assert "--require check" in text
    assert "check" in _doc("ci.yml")["jobs"]


def test_agent_fix_turns_pr_back_to_draft_before_agent() -> None:
    # Ready는 사람이 본 커밋에 대한 승인 → 에이전트 수정분이 그대로 자동 머지되지 않게 (Phase 6 발견 3)
    steps = _doc("agent-fix.yml")["jobs"]["fix"]["steps"]
    agent = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    assert any(
        "convertPullRequestToDraft" in str(s.get("run", "")) for s in steps[:agent]
    )


def test_review_uses_base_review_md_and_fresh_signal() -> None:
    steps = _doc("claude-review.yml")["jobs"]["review"]["steps"]
    agent = next(
        i
        for i, s in enumerate(steps)
        if str(s.get("uses", "")).startswith("anthropics/claude-code-action")
    )
    before = " ".join(str(s.get("run", "")) for s in steps[:agent])
    # PR이 고친 REVIEW.md로 그 PR을 리뷰하지 않는다 (발견 2)
    assert 'git show "origin/$BASE:REVIEW.md"' in before
    # 아키텍처 지도도 기본 브랜치 판 (PR이 고친 지도로 자기 설계를 정당화하지 않게 — Phase 7)
    assert 'git show "origin/$BASE:docs/ARCHITECTURE.md"' in before
    prompt = str(steps[agent].get("with", {}).get("prompt", ""))
    assert ".review-base/ARCHITECTURE.md" in prompt
    # PR이 미리 넣어 둔 신호 파일을 쓰지 않는다
    assert "rm -f review-signal.json" in before
    after = steps[agent + 1 :]
    validate = [s for s in after if 'merge_gate.py" validate' in str(s.get("run", ""))]
    assert validate, "에이전트 뒤에 신호 검증 단계가 없다"
    upload = [s for s in after if "upload-artifact" in str(s.get("uses", ""))]
    assert upload and "steps.signal.outcome == 'success'" in str(upload[0].get("if"))


def test_review_reruns_on_edit_and_outsiders_cannot_cancel_it() -> None:
    doc = _doc("claude-review.yml")
    types = doc[True]["pull_request"]["types"]  # YAML 1.1은 `on`을 True로 읽는다
    assert set(types) == {"opened", "ready_for_review", "synchronize", "edited"}
    # workflow 수준이면 if로 건너뛸 남의 이벤트도 그룹에 들어가 소유자의 리뷰를 취소한다
    assert "concurrency" not in doc
    job = doc["jobs"]["review"]
    assert "concurrency" in job
    assert "github.event.sender.login == github.repository_owner" in job["if"]


def test_review_records_pr_content_before_agent_reads_it() -> None:
    # 에이전트 뒤에 읽으면 리뷰 도중 바뀐 제목·본문이 '리뷰한 내용'으로 기록된다
    steps = _doc("claude-review.yml")["jobs"]["review"]["steps"]
    agent = next(i for i, s in enumerate(steps) if s.get("id") == "claude")
    saves = [
        i for i, s in enumerate(steps) if '> "$RUNNER_TEMP/pr.json"' in s.get("run", "")
    ]
    assert saves and max(saves) < agent
    validate = next(s for s in steps if 'merge_gate.py" validate' in s.get("run", ""))
    assert '--pr-json "$RUNNER_TEMP/pr.json"' in validate["run"]


def test_agent_build_turns_normal_pr_into_draft() -> None:
    steps = _doc("agent-build.yml")["jobs"]["build"]["steps"]
    found = next(i for i, s in enumerate(steps) if s.get("id") == "pr")  # 에이전트 뒤
    convert = [
        i
        for i, s in enumerate(steps)
        if "convertPullRequestToDraft" in s.get("run", "")
    ]
    assert convert and convert[0] > found
    # 에이전트가 PR을 만든 뒤 실패해도(max-turns 등) 바꾼다
    assert re.search(r"always\(\)|!cancelled\(\)", str(steps[convert[0]].get("if")))
    # 전환 실패도 사람에게 알린다
    assert any("failure()" in str(s.get("if")) for s in steps[convert[0] + 1 :])


def test_harness_architecture_names_only_existing_files() -> None:
    repo = WORKFLOWS.parent.parent
    text = (repo / "docs" / "HARNESS_ARCHITECTURE.md").read_text(encoding="utf-8")
    rows = "\n".join(line for line in text.splitlines() if line.startswith("|"))
    named = set(re.findall(r"`(\w[\w./-]*\.\w+)`", rows))
    assert named  # 0이면 아래 검사가 아무것도 안 봄
    existing: set[str] = set()
    for _, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in {".git", ".venv", "tmp"}]
        existing.update(files)
    missing = {n for n in named if n not in existing and not (repo / n).is_file()}
    assert not missing


def _piped_steps(name: str) -> list:
    return [
        s
        for job in _doc(name)["jobs"].values()
        for s in job.get("steps", [])
        if "|" in str(s.get("run", "")).replace("||", "")
    ]


@pytest.mark.parametrize("name", ["auto-merge.yml"])
def test_piped_steps_fail_on_any_command(name: str) -> None:
    # shell을 지정하지 않으면 기본 셸은 `bash -e`(pipefail 없음) → `merge_gate | tee`가 실패해도 성공으로 끝나
    # 실패 알림이 돌지 않는다 (Phase 6 리뷰 2차 🔴). `shell: bash`면 `-eo pipefail`
    for s in _piped_steps(name):
        assert s.get("shell") == "bash", f"{name}: {s.get('name')}에 shell: bash가 없다"


def test_review_risk_step_fails_on_api_error() -> None:
    steps = _doc("claude-review.yml")["jobs"]["review"]["steps"]
    risk = next(s for s in steps if s.get("id") == "risk")
    assert risk.get("shell") == "bash"


def test_ci_has_no_hard_pr_size_limit() -> None:
    # Phase 6 사용자 결정: PR 크기 하드 상한(500줄)을 없앴다. 크기는 risk_score가 점수로 반영한다
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    assert "MAX_CHANGED_LINES" not in text
    steps = _doc("ci.yml")["jobs"]["check"]["steps"]
    assert not any("PR 크기" in str(s.get("name", "")) for s in steps)


def test_actionlint_with_shellcheck_passes_locally() -> None:
    """actionlint는 shellcheck가 없으면 그 검사만 조용히 건너뛴다 (LEARNING: 부분 검사를 통과로 보고).

    로컬에 actionlint가 있으면 shellcheck까지 갖춘 상태로 돌려, ci와 같은 결과를 응답 종료 게이트에서 본다.
    """
    actionlint = shutil.which("actionlint")
    if actionlint is None:
        pytest.skip("actionlint 없음 — ci가 검사한다")
    assert shutil.which("shellcheck"), (
        "actionlint는 있는데 shellcheck가 없다: 이대로면 셸 검사가 빠진 '통과'가 된다. "
        "`pip install shellcheck-py`로 설치할 것"
    )
    result = subprocess.run(
        [actionlint, "-no-color"],
        cwd=WORKFLOWS.parent.parent,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,  # 응답 종료 게이트 안에서 돈다 — 멈추면 실패로 드러나게
    )
    assert result.returncode == 0, result.stdout + result.stderr


SINGLE_COMMAND = "Bash 명령은 하나씩 단독으로"


def _agent_steps() -> list[tuple[str, dict]]:
    """claude-code-action 스텝 전부. 권한 표기(--allowedTools·--allowed-tools·settings)와 무관하게 찾는다."""
    found = []
    for path in _workflow_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in doc.get("jobs", {}).items():
            for step in job.get("steps", []):
                if str(step.get("uses", "")).startswith(
                    "anthropics/claude-code-action"
                ):
                    found.append((f"{path.name}:{name}", step))
    return found


def _agent_steps_with_bash_allowlist() -> list:
    return [
        pytest.param(step, id=sid)
        for sid, step in _agent_steps()
        if "Bash(" in str(step.get("with") or {})
    ]


def test_bash_allowlist_agents_exist() -> None:
    # 에이전트 스텝이 모두 Bash 허용 목록을 쓴다 — 표기가 달라 목록에서 빠지면 여기서 드러난다
    assert len(_agent_steps_with_bash_allowlist()) == len(_agent_steps()) >= 4


@pytest.mark.parametrize("step", _agent_steps_with_bash_allowlist())
def test_bash_allowlist_prompt_forbids_chained_commands(step: dict) -> None:
    """`Bash(gh pr comment:*)` 같은 허용 목록은 `cmd && rm f` 같은 복합 명령에 맞지 않아 거부된다.

    PR #28 리뷰: 에이전트가 댓글 명령을 `&& rm`으로 이어 거부됐는데 '남겼다'고 보고했다 (HARNESS Phase 6 실패 8).
    prompt_file 등 다른 입력으로 옮겨도 놓치지 않게 with 전체에서 찾는다.
    """
    assert SINGLE_COMMAND in str(step.get("with") or {})
