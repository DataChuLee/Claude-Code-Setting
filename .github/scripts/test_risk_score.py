"""risk_score.py: PR이 사람의 눈을 얼마나 필요로 하는지 결정적으로 매긴다.

원본(pr-review-lite) 점수를 그대로 쓰면 하네스 경로가 LOW·MEDIUM이 되어 자동 머지된다
(Phase 6 계획 리뷰 발견 1). 그 회귀를 여기서 잡는다.
"""

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import risk_score  # noqa: E402


def _f(name: str, add: int = 3, rem: int = 1, patch: str | None = None) -> dict:
    if patch is None:
        patch = "@@ -1,1 +1,3 @@\n" + "+x\n" * add + "-y\n" * rem
    return {"filename": name, "additions": add, "deletions": rem, "patch": patch}


# --- 원본 규칙 (pr-review-lite score) ---


def test_docs_only_is_low() -> None:
    r = risk_score.score([_f("docs/guide.md"), _f("README.md")])
    assert (r["grade"], r["score"]) == ("low", 8)


def test_small_src_change_is_medium() -> None:
    r = risk_score.score([_f("src/memo/store.py")])
    assert (r["grade"], r["score"]) == ("medium", 32)


def test_architecture_map_is_high() -> None:
    # Phase 7: 지도를 약하게 고친 PR이 문서(LOW)로 자동 머지되면 안 된다
    assert risk_score.score([_f("docs/ARCHITECTURE.md")])["grade"] == "high"


def test_feature_design_doc_keeps_feature_pr_medium() -> None:
    # Phase 7: 기능 지도를 CLAUDE.md로 두면 모든 기능 PR이 HIGH(지침 파일) → DESIGN.md
    files = [
        _f("src/agents/search.py"),
        _f("specs/search/DESIGN.md"),
        _f("specs/search/TODO.md"),
    ]
    assert risk_score.score(files)["grade"] == "medium"


def test_sensitive_product_path_is_high() -> None:
    assert risk_score.score([_f("src/auth/login.py")])["grade"] == "high"


def test_src_tests_only_is_low() -> None:
    assert risk_score.score([_f("tests/test_memo.py")])["grade"] == "low"


def test_churn_and_file_count_add_points() -> None:
    files = [_f(f"src/m{i}.py", add=20, rem=1) for i in range(11)]  # 231줄, 11파일
    r = risk_score.score(files)
    assert r["score"] == 32 + 12 + 10 and r["grade"] == "medium"


def test_incomplete_patch_adds_points() -> None:
    r = risk_score.score([{"filename": "src/a.py", "additions": 5, "deletions": 0}])
    assert r["score"] == 32 + 24


def test_patch_line_count_mismatch_is_incomplete() -> None:
    f = _f("src/a.py", add=3, rem=1)
    f["additions"] = 50  # 잘린 patch
    assert risk_score.score([f])["score"] == 32 + 24


def test_grade_boundaries() -> None:
    assert risk_score.grade(24) == "low"
    assert risk_score.grade(25) == "medium"
    assert risk_score.grade(69) == "medium"
    assert risk_score.grade(70) == "high"


def test_no_files_is_low_zero() -> None:
    assert risk_score.score([]) == {"score": 0, "grade": "low", "reasons": []}


# --- 하네스 경로는 HIGH 고정 (발견 1의 회귀 테스트) ---


@pytest.mark.parametrize(
    "path",
    [
        ".claude/hooks/test_guard.py",  # 원본: 'test' → LOW 8
        ".claude/hooks/guard.py",  # 원본: MEDIUM 32
        ".claude/settings.json",
        ".claude/agents/reviewer.md",  # 원본: .md → LOW
        ".claude/skills/agent-ship/SKILL.md",
        ".claude/CLAUDE.md",
        ".github/scripts/test_workflows.py",
        ".github/pull_request_template.md",
        "REVIEW.md",
        "CLAUDE.md",
        "docs/PLAN.md",
        "pyproject.toml",
        # 리뷰 🔴 3: 이름 기준 — 지시로 로드되거나 검사를 끌 수 있는 파일
        "src/memo/CLAUDE.md",
        "AGENTS.md",
        "tests/conftest.py",
        "pytest.ini",
        "setup.cfg",
        "tox.ini",
        "mypy.ini",
        "ruff.toml",
        ".mcp.json",
        # 에이전트 지침
        "examples/app/.claude/settings.json",
        "docs/LEARNING.md",
        "docs/QA_EVIDENCE.md",
        "docs/HARNESS_ARCHITECTURE.md",
        # 검사 설정. 맨 위 *.py는 pythonpath에 있어 다른 모듈을 가릴 수 있다
        ".mypy.ini",
        ".gitignore",
        ".gitattributes",
        "yaml.py",
        "test_root.py",
        # `python -m pytest`가 진짜 도구 대신 실행하는 폴더 형태와, 검사를 끄는 다른 이름의 설정
        "pytest/__main__.py",
        "ruff/__main__.py",
        "pytest.toml",
        ".pytest.toml",
        ".pytest.ini",
        # src/·tests/는 pytest의 import 경로 맨 앞이라 같은 이름의 진짜 모듈을 가린다
        "src/yaml.py",
        "src/yaml/__init__.py",
        "src/json.py",
        "tests/yaml.py",
        "tests/unit/subprocess.py",
        "tests/unit/yaml/__init__.py",
        "src/greenlet.py",
        "src/sitecustomize.py",  # `pip install -e`가 src를 경로에 넣어 Python이 시작할 때 실행한다
        "examples/qa-demo/argparse.py",  # check_save.py가 import하는 모듈을 가린다
        "examples/qa-demo/check_save.py",
    ],
)
def test_harness_paths_are_high(path: str) -> None:
    r = risk_score.score([_f("docs/x.md"), _f(path)])
    assert r["grade"] == "high", r


@pytest.mark.parametrize("folder", ["", "examples/app/"])
@pytest.mark.parametrize(
    "name",
    [
        "requirements.txt",
        "requirements-dev.txt",
        "setup.py",
        "package.json",
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "uv.lock",
        "poetry.lock",
        "Dockerfile",
        "docker-compose.yml",
        "Makefile",
        ".pre-commit-config.yaml",
        ".gitmodules",
    ],
)
def test_dependency_and_build_files_are_high_in_any_folder(
    folder: str, name: str
) -> None:
    assert risk_score.score([_f(folder + name)])["grade"] == "high"


@pytest.mark.parametrize(
    ("path", "score"),
    [
        ("docs/requirements_guide.md", 8),  # requirements*.txt가 아니다
        ("src/app/main.py", 32),  # 맨 위의 *.py가 아니다
        ("src/auth/test_utils.py", 72),
        ("src/docs/loader.py", 32),
        ("src/docs/guide.md", 8),  # src 아래라도 .py가 아니면 그대로
    ],
)
def test_path_boundaries_keep_expected_score(path: str, score: int) -> None:
    assert risk_score.score([_f(path)])["score"] == score


def test_renamed_from_harness_path_is_high() -> None:
    f = _f("docs/old_guard.py")
    f["previous_filename"] = ".claude/hooks/guard.py"
    assert risk_score.score([f])["grade"] == "high"


def test_signal_maps_grade_like_original() -> None:
    assert [risk_score.SIGNAL[g] for g in ("low", "medium", "high")] == [
        "green",
        "orange",
        "red",
    ]


def test_main_reads_files_json_from_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps([_f("REVIEW.md")])))
    assert risk_score.main([]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["grade"] == "high" and out["signal"] == "red"


@pytest.mark.parametrize(
    ("path", "points"),
    [
        ("src/docs/app.js", 32),  # .py만이 아니라 src/의 모든 코드
        ("src/tests/config.yaml", 32),
        ("src/web/app.css", 8),
        ("tests/helpers/build.py", 8),  # 테스트·예제 폴더의 .py는 그대로
        ("examples/app/server.py", 32),
        ("src/services/email.py", 32),  # 하위 폴더는 import 경로가 아니다
        ("tests/test_json.py", 8),
        ("tests/api/test_queue.py", 8),
    ],
)
def test_src_and_known_code_folders_keep_their_points(path: str, points: int) -> None:
    assert risk_score.score([_f(path)])["score"] == points
