"""spec_format.py: SPEC 질문마다 `제안:`이 있어야 한다 (LEARNING: SPEC 답 전달 — 2회째에 강제 장치로)."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import spec_format  # noqa: E402

TAIL = "고친 SPEC이 다시 게시되지 않으면 모든 질문은 제안대로 결정된 것으로 본다. 다른 답이면 고친 SPEC을 소유자 댓글로 다시 게시한다"


LOCATION = "## 아키텍처 위치\n- 층·칸: 백엔드 / services\n- 실행 방식: 온라인\n"
DISCOVERY = "## 요구사항 파악\n- 누가, 무슨 문제로: 소유자가 검색이 느리다고 했다\n"


def _spec(
    questions: str,
    tail: str = TAIL,
    location: str = LOCATION,
    discovery: str = DISCOVERY,
) -> str:
    return f"<!-- agent-spec -->\n# x SPEC\n{discovery}\n{location}\n## 인수조건\n- [ ] a\n\n## 질문 (답변 필요)\n{questions}\n\n{tail}\n"


def test_every_question_has_proposal_ok() -> None:
    # 이슈 #17 실제 형식: 한 줄에 질문과 제안
    body = _spec(
        "1. 위치는? 제안: `src/versioning/`.\n2. 앞자리 0은?\n   제안: ValueError."
    )
    assert spec_format.problems(body) == []


def test_question_without_proposal_is_reported() -> None:
    # 이슈 #11 실제 1번 질문: 제안 없이 "맞는가?"로 끝남 → build가 멈출 수 있던 형식
    body = _spec("1. 30자 제한은 slug만인가. 맞는가?\n2. 이름은? 제안: 그대로.")
    assert spec_format.problems(body) == ["질문 1에 '제안:'이 없다"]


def test_missing_closing_line_is_reported() -> None:
    body = _spec("1. 이름은? 제안: 그대로.", tail="답변 후 라벨을 붙이세요")
    assert spec_format.problems(body) == ["마지막에 '제안대로 결정' 문구가 없다"]


def test_no_question_section_is_ok() -> None:
    body = f"<!-- agent-spec -->\n# x\n{DISCOVERY}\n{LOCATION}\n## 인수조건\n- [ ] a\n"
    assert spec_format.problems(body) == []


# --- Phase 7: 아키텍처 위치 (docs/ARCHITECTURE.md) ---

NO_LOCATION = "'## 아키텍처 위치' 절이 없다"
NO_EVAL = "에이전트 칸인데 '## 평가 기준'이 비어 있다"


def test_missing_location_section_is_reported() -> None:
    body = _spec("1. 이름은? 제안: 그대로.", location="")
    assert spec_format.problems(body) == [NO_LOCATION]


def test_location_in_body_text_is_not_a_section() -> None:
    body = _spec("1. 이름은? 제안: 그대로.", location="아키텍처 위치는 나중에 정한다\n")
    assert spec_format.problems(body) == [NO_LOCATION]


def test_harness_change_may_say_not_applicable() -> None:
    body = _spec(
        "1. 이름은? 제안: 그대로.", location="### 아키텍처 위치\n해당 없음 (하네스)\n"
    )
    assert spec_format.problems(body) == []


def test_agent_cell_without_eval_criteria_is_reported() -> None:
    agent = "## 아키텍처 위치\n- 층·칸: 백엔드 / agents + tools\n- 실행 방식: 비동기\n"
    assert spec_format.problems(_spec("1. a? 제안: b.", location=agent)) == [NO_EVAL]
    template = (
        agent
        + "\n## 평가 기준 (LLM 기능일 때만)\n- 지표: {예: 정확도}\n- 합격선: {예: 16/20}\n"
    )
    assert spec_format.problems(_spec("1. a? 제안: b.", location=template)) == [NO_EVAL]
    filled = (
        agent + "\n## 평가 기준\n- 지표: 근거 문서 포함률\n- 합격선: 20문항 중 16\n"
    )
    assert spec_format.problems(_spec("1. a? 제안: b.", location=filled)) == []


def test_agent_cell_fail_open_paths_are_closed() -> None:
    # 리뷰 🔴: "해당 없음"이 절 어디에든 있으면 통과했다 (템플릿 안내 문구, 다른 칸의 "해당 없음")
    for location in (
        "## 아키텍처 위치\n- 층·칸: 백엔드 / agents + tools · 하네스 자체 변경이면 `해당 없음 (하네스)`\n",
        "## 아키텍처 위치\n- 층·칸: 백엔드 / agents\n- 칸별 필수 요건: 메모리 해당 없음\n",
        "## 아키텍처 위치\n- 층·칸: 백엔드 / Agent + tools\n",  # 대문자
        "## 아키텍처 위치\n- 층·칸: agents에 검색 추가\n",  # 한글 조사
    ):
        assert spec_format.problems(_spec("1. a? 제안: b.", location=location)) == [
            NO_EVAL
        ], location
    # 값이 빈 지표·합격선은 채운 것이 아니다
    empty = "## 아키텍처 위치\n- 층·칸: agents\n\n## 평가 기준\n- 지표:\n- 합격선:\n"
    assert spec_format.problems(_spec("1. a? 제안: b.", location=empty)) == [NO_EVAL]


def test_not_applicable_as_cell_value_is_ok() -> None:
    body = _spec(
        "1. a? 제안: b.", location="## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스)\n"
    )
    assert spec_format.problems(body) == []


def test_harness_spec_mentioning_agents_is_not_an_agent_cell() -> None:
    # PR #32 리뷰 🟡: 하네스 SPEC이 `.claude/agents/` 같은 글자 때문에 평가 기준 없음으로 실패했다
    for location in (
        "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스) — reviewer 에이전트 문서 수정\n",
        "## 아키텍처 위치\n해당 없음 (하네스): .claude/agents/reviewer.md 수정\n",
        "## 아키텍처 위치\n- **층/칸**: 해당 없음 (하네스, agents 문서)\n",
        "## 아키텍처 위치\n- **층·칸:** 해당 없음 (하네스) — agents 문서\n",  # 콜론이 굵게 안
    ):
        assert spec_format.problems(_spec("1. a? 제안: b.", location=location)) == [], (
            location
        )


def test_not_applicable_under_other_label_is_not_an_exception() -> None:
    # 예외는 층·칸 값(또는 라벨 없는 줄)이 "해당 없음"으로 시작할 때뿐이다
    for location in (
        "## 아키텍처 위치\n- 층·칸: agents\n- 칸별 필수 요건: 해당 없음\n",
        # 라벨 없는 줄의 "해당 없음"은 하네스 표시일 때만 예외 (다른 칸 이야기로 새지 않게)
        "## 아키텍처 위치\n- 층·칸: agents\n- 해당 없음: 메모리\n",
        # 후속 리뷰 🔴: 예외 줄이 다른 줄의 에이전트 칸까지 덮었다 (예외는 그 줄만 지운다)
        "## 아키텍처 위치\n- 층·칸: 백엔드 / agents (요약 에이전트)\n- 층·칸: 해당 없음 (하네스) — 워크플로 갱신\n",
        "## 아키텍처 위치\n- 층·칸: 백엔드 / agents\n- 해당 없음 (하네스 변경 없음)\n",
        "## 아키텍처 위치\n- 층·칸: agents\n    - 해당 없음 (하네스)\n",
        "## 아키텍처 위치\n- 층·칸: agents\n**질문**\n- 해당 없음 (하네스)인가? 제안: 예.\n",
        # PR #33 리뷰 2차 🟡: 표시처럼 시작하지만 뜻이 반대인 한 줄 (조사가 붙음, "하네스 아님")
        "## 아키텍처 위치\n- 층·칸: 해당 없음이 아니라 백엔드 / agents\n",
        "## 아키텍처 위치\n해당 없음 (하네스 아님) — 백엔드 / agents\n",
    ):
        # 굵은 **질문** 사례는 질문 형식 검사도 함께 지적한다 — 위치 검사가 먼저 나온다
        found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
        assert found[:1] == [NO_EVAL], location


def test_labeled_marker_followed_by_other_cell_is_not_an_exception() -> None:
    # 후속2: 라벨 있는 표시 줄은 값이 `해당 없음 (하네스)`뿐이고 뒤엔 `—`·`:` 설명만 올 때 표시다.
    # 다른 칸 값이 이어지면(`/`·`,`·`(하네스 아님)`) 표시가 아니다 (PR #33 리뷰 🟡)
    for location in (
        "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스 아님) / agents\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스) / 백엔드 agents\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음, 백엔드 / agents\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음 / agents\n",
        # 공백 패턴이 줄바꿈을 넘으면 다음 줄(에이전트 칸)까지 표시로 지운다
        "## 아키텍처 위치\n- 층·칸: 해당 없음\n- 층·칸: 백엔드 / agents\n",
    ):
        found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
        assert found[:1] == [NO_EVAL], location


def test_harness_marker_variants_are_ok() -> None:
    # 후속2: 괄호 안 콜론(`(하네스: …)`)·전각 괄호도 하네스 표시다 (오탐 fail closed 줄이기)
    for location in (
        "## 아키텍처 위치\n해당 없음 (하네스: .claude/agents/reviewer.md)\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음（하네스）— agents 문서\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스): .claude/agents 수정\n",
        "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스) - agents 문서\n",
    ):
        assert spec_format.problems(_spec("1. a? 제안: b.", location=location)) == [], (
            location
        )


# 알려진 한계 (HARNESS Phase 7 후속2). 고치면 strict xfail이 실패해서 알려 준다
@pytest.mark.xfail(strict=True, reason="위치 절이 두 번이면 첫 절만 본다")
def test_known_limit_second_location_section() -> None:
    location = LOCATION + "\n## 아키텍처 위치 (추가)\n- 층·칸: 백엔드 / agents\n"
    found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
    assert found[:1] == [NO_EVAL]


@pytest.mark.xfail(strict=True, reason="코드 블록 안의 평가 기준 제목도 절로 센다")
def test_known_limit_eval_heading_in_code_block() -> None:
    location = (
        "## 아키텍처 위치\n- 층·칸: 백엔드 / agents\n"
        "```\n## 평가 기준\n- 지표: 예시\n```\n"
    )
    found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
    assert found[:1] == [NO_EVAL]


@pytest.mark.xfail(strict=True, reason="표시 뒤 설명 안의 다른 칸 값은 세지 않는다")
def test_known_limit_explanation_after_marker() -> None:
    location = "## 아키텍처 위치\n- 층·칸: 해당 없음 — 사실은 백엔드 / agents\n"
    found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
    assert found[:1] == [NO_EVAL]


@pytest.mark.xfail(strict=True, reason="표시 괄호 안 설명의 다른 칸 값도 세지 않는다")
def test_known_limit_explanation_inside_marker_parens() -> None:
    # `(하네스: .claude/agents/…)`를 표시로 인정하는 대가 (후속2 리뷰 🟡)
    location = "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스, 실은 백엔드 / agents)\n"
    found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
    assert found[:1] == [NO_EVAL]


@pytest.mark.xfail(strict=True, reason="하이픈+공백 뒤 설명의 다른 칸 값은 세지 않는다")
def test_known_limit_hyphen_explanation() -> None:
    # 하이픈은 `/`·`,` 대신 쓰여도 설명 구분자로 읽힌다 (PR #36 리뷰 🟡)
    location = "## 아키텍처 위치\n- 층·칸: 해당 없음 - 백엔드 / agents\n"
    found = spec_format.problems(_spec("1. a? 제안: b.", location=location))
    assert found[:1] == [NO_EVAL]


def test_question_section_ends_at_next_heading() -> None:
    body = _spec("1. 이름은? 제안: 그대로.") + "## 부록\n1. 이건 질문이 아니다\n"
    assert spec_format.problems(body) == []


def test_loose_formats_do_not_slip_through() -> None:
    # 재점검 🔴: 형식 이탈이 곧 통과 경로였다 — 글머리 질문, ### 제목, 굵은 제목, 우연한 "제안" 글자
    assert spec_format.problems(_spec("- 이름은?\n- 위치는? 제안: src.")) == [
        "질문 1에 '제안:'이 없다"
    ]
    assert spec_format.problems(_spec("1. 맞는가?").replace("## 질문", "### 질문")) == [
        "질문 1에 '제안:'이 없다"
    ]
    assert spec_format.problems(
        _spec("1. 맞는가?").replace("## 질문 (답변 필요)", "**질문**")
    ) == ["질문 1에 '제안:'이 없다"]
    assert spec_format.problems(_spec("1. 사용자 제안 기능의 범위는?")) == [
        "질문 1에 '제안:'이 없다"
    ]


def test_empty_body_is_a_problem() -> None:
    assert spec_format.problems("") == ["SPEC 본문이 비어 있다"]


def test_main_exit_codes(monkeypatch, capsys) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(sys, "stdin", io.StringIO(_spec("1. 맞는가?")))
    assert spec_format.main() == 1
    assert "질문 1" in capsys.readouterr().out
    monkeypatch.setattr(sys, "stdin", io.StringIO(_spec("1. 이름은? 제안: 그대로.")))
    assert spec_format.main() == 0


# --- 요구사항 파악 (specs/spec_discovery — 파악 전에 구현 결정을 내리지 않게) ---

NO_DISCOVERY = "'## 요구사항 파악' 절이 없다"
EMPTY_DISCOVERY = "'## 요구사항 파악'이 비어 있다"
ROOT = Path(__file__).resolve().parents[2]


def test_missing_discovery_section_is_reported() -> None:
    assert spec_format.problems(_spec("1. a? 제안: b.", discovery="")) == [NO_DISCOVERY]


def test_discovery_in_body_text_is_not_a_section() -> None:
    body = _spec("1. a? 제안: b.", discovery="요구사항 파악은 나중에 한다\n")
    assert spec_format.problems(body) == [NO_DISCOVERY]


def test_placeholder_or_empty_discovery_is_reported() -> None:
    for discovery in (
        "## 요구사항 파악\n- 누가, 무슨 문제로: {쓰는 사람, 지금 방식, 불편}\n",
        "## 요구사항 파악\n- 누가, 무슨 문제로:\n- 원하는 결과:\n",
        "## 요구사항 파악\n",
    ):
        found = spec_format.problems(_spec("1. a? 제안: b.", discovery=discovery))
        assert found == [EMPTY_DISCOVERY], discovery


def test_filled_discovery_passes_with_any_heading_level() -> None:
    for discovery in (
        DISCOVERY,
        "### 요구사항 파악\n소유자가 검색이 느리다고 했다\n",
        "## 요구사항 파악 (누가·무엇을)\n- 원하는 결과: 1초 안에 결과\n",
    ):
        assert spec_format.problems(_spec("1. a? 제안: b.", discovery=discovery)) == []


def test_harness_spec_also_needs_discovery() -> None:
    harness = "## 아키텍처 위치\n- 층·칸: 해당 없음 (하네스)\n"
    body = _spec("1. a? 제안: b.", location=harness, discovery="")
    assert spec_format.problems(body) == [NO_DISCOVERY]


def test_template_fails_and_approved_spec_passes() -> None:
    template = (ROOT / ".claude/templates/FEATURE_SPEC.md").read_text(encoding="utf-8")
    assert EMPTY_DISCOVERY in spec_format.problems(template)
    # 로컬 SPEC 파일에는 CI 댓글용 맺음 문구가 없다 → 파악 절과 아키텍처 절만 본다
    spec = (ROOT / "specs/spec_discovery/SPEC.md").read_text(encoding="utf-8")
    assert spec_format._discovery_problems(spec) == []
    assert spec_format._architecture_problems(spec) == []


def test_discovery_fail_open_paths_are_closed() -> None:
    # 리뷰 🔴: 예외(주석 제외·제목 앞부분 일치)가 다른 줄의 위반을 덮지 않게 (LEARNING fail open)
    empty = "## 요구사항 파악\n- 누가, 무슨 문제로:\n"
    cases = {
        "비슷한 제목": _spec("1. a? 제안: b.", discovery=empty)
        + "## 무엇을\n### 요구사항 파악 결과는 아래\n추측 한 줄\n",
        "여러 줄 주석": _spec(
            "1. a? 제안: b.", discovery="## 요구사항 파악\n<!--\n안내만 있음\n-->\n"
        ),
        "닫히지 않은 주석": _spec("1. a? 제안: b.", discovery="").replace(
            "## 아키텍처", "## 요구사항 파악\n<!-- 안내만\n## 아키텍처", 1
        ),
        "값 자리 주석": _spec(
            "1. a? 제안: b.", discovery="## 요구사항 파악\n- 누가: <!-- 나중 -->\n"
        ),
    }
    for name, body in cases.items():
        assert spec_format.problems(body) == [EMPTY_DISCOVERY], name


def test_discovery_inside_comment_or_code_block_is_not_a_section() -> None:
    for discovery in (
        "<!--\n## 요구사항 파악\n- 누가: 소유자\n-->\n",
        "```\n## 요구사항 파악\n- 누가: 소유자\n```\n",
        "~~~\n## 요구사항 파악\n- 누가: 소유자\n~~~\n",
    ):
        found = spec_format.problems(_spec("1. a? 제안: b.", discovery=discovery))
        assert found == [NO_DISCOVERY], discovery


def test_discovery_must_come_before_location() -> None:
    body = _spec("1. a? 제안: b.", discovery="") + DISCOVERY
    assert spec_format.problems(body) == [
        "'## 요구사항 파악'이 '## 아키텍처 위치'보다 뒤에 있다"
    ]
