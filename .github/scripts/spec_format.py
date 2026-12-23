"""SPEC 댓글 형식 검사: `## 요구사항 파악` 절(채워져 있어야 함, specs/spec_discovery),
`## 아키텍처 위치` 절(에이전트 칸이면 평가 기준 필수, Phase 7),
질문마다 `제안:`, 끝에 '제안대로 결정' 문구.

build는 답 댓글을 읽지 않아 제안이 곧 기본 결정이다. 제안 없는 질문이 있으면 build가 멈춘다
(HARNESS P4 실패 10 1차, P5 이슈 #11 — 2회째라 스킬 문장에서 기계 검사로 올림, LEARNING 절차 3).
입력: stdin의 SPEC 본문. 문제가 있으면 exit 1 → spec 워크플로의 실패 알림.
"""

import re
import sys

# 형식 이탈이 곧 통과 경로가 되지 않게 넓게 잡는다: ##·### 제목, **질문** 굵은 제목, 번호·글머리 항목
QUESTIONS = re.compile(
    r"^(?:#{2,}\s*|\*\*)질문.*?$(.*?)(?=^#{1,}\s|^\*\*\S|\Z)", re.M | re.S
)
ITEM = re.compile(r"^\s*(?:\d+\.|[-*])\s", re.M)
PROPOSAL = re.compile(r"제안\s*[:：]")  # 질문 문장 속 우연한 "제안" 글자는 세지 않는다
# Phase 7: 위치는 제목(##·###)이어야 한다. 본문 속 글자는 절로 세지 않는다 (없으면 실패 쪽으로)
LOCATION = re.compile(r"^#{2,}\s*아키텍처 위치.*?$(.*?)(?=^#{1,}\s|\Z)", re.M | re.S)
# 요구사항 파악: 상대의 문제·원하는 결과·용어를 구현 결정보다 먼저 적는다 (specs/spec_discovery)
# 제목은 정확히 맞춘다: "### 요구사항 파악 결과는 아래" 같은 다른 절 속 제목은 절이 아니다 (리뷰 🔴).
# 괄호 설명만 허용: `## 요구사항 파악 (누가·무엇을)`
DISCOVERY = re.compile(
    r"^#{2,}[ \t]*요구사항 파악[ \t]*(?:[(（][^\n]*)?$(.*?)(?=^#{1,}\s|\Z)", re.M | re.S
)
# 주석·코드블록 안의 글자는 절도 값도 아니다 (여러 줄 주석·값 자리 주석 — 리뷰 🔴)
# 닫히지 않은 주석은 GitHub처럼 문서 끝까지 숨긴다. 코드블록은 ``` 와 ~~~ 둘 다 (2차 리뷰 🟡)
HIDDEN = re.compile(
    r"<!--.*?(?:-->|\Z)|^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.M | re.S
)
EVAL = re.compile(r"^#{2,}\s*평가 기준.*?$(.*?)(?=^#{1,}\s|\Z)", re.M | re.S)
# 대소문자·한글 조사(agents에)에도 잡히게 영문자 경계만 본다 (리뷰 🟡)
AGENT_CELL = re.compile(r"(?<![A-Za-z])agents?(?![A-Za-z])|에이전트", re.I)
# 하네스 표시 줄: 층·칸 값이 "해당 없음"(또는 "해당 없음 (하네스)")뿐이거나, 라벨 없는 줄이
# "해당 없음 (하네스)"로 시작. 뒤에는 줄 끝이나 `—`·`–`·`-`·`:`·`：` 설명만 온다. 다른 칸 값이 이어지면
# (`/ agents`·`, 백엔드`·`(하네스 아님)`) 표시가 아니다 (PR #33 리뷰 🟡, 후속2).
# 다른 라벨(`칸별 필수 요건: 해당 없음`)·줄 중간·라벨 없는 다른 "해당 없음"도 표시가 아니다.
# 줄 전체를 잡는다: 판정 전에 이 줄만 지운다 (다른 줄의 에이전트 증거는 남는다).
# 공백은 `[ \t]`만 — `\s`는 re.M에서 줄바꿈을 넘어 다음 줄까지 지운다
_HARNESS = r"[(（][ \t]*하네스[ \t]*(?:[,:：][^)）\n]*)?[)）]"  # (하네스) (하네스, …) (하네스: …)
_LABEL = r"\**층[ \t]*[·/][ \t]*칸[ \t]*(?:\**[ \t]*[:：]|[:：][ \t]*\**)[ \t]*"
_EXPLAIN = r"[ \t]*(?:$|[—–:：]|-[ \t])"
NOT_APPLICABLE_LINE = re.compile(
    rf"^[ \t]*(?:[-*][ \t]*)?(?:{_LABEL}해당 없음(?:[ \t]*{_HARNESS})?"
    rf"|해당 없음[ \t]*{_HARNESS}){_EXPLAIN}.*$",
    re.M,
)


def _discovery_problems(body: str) -> list[str]:
    """'## 요구사항 파악' 절이 제목으로 있고, 주석·코드블록을 뺀 뒤 값 있는 줄이 하나 이상이며,
    '## 아키텍처 위치'보다 앞에 있는지 본다 (파악이 설계보다 먼저 — specs/spec_discovery)."""
    visible = HIDDEN.sub("", body)
    section = DISCOVERY.search(visible)
    if not section:
        return ["'## 요구사항 파악' 절이 없다"]
    if not any(_has_value(ln) for ln in section.group(1).splitlines()):
        return ["'## 요구사항 파악'이 비어 있다"]
    location = LOCATION.search(visible)
    if location and location.start() < section.start():
        return ["'## 요구사항 파악'이 '## 아키텍처 위치'보다 뒤에 있다"]
    return []


def _architecture_problems(body: str) -> list[str]:
    location = LOCATION.search(body)
    if not location:
        return ["'## 아키텍처 위치' 절이 없다"]
    # 에이전트 칸 판정이 먼저다. "해당 없음" 글자로 건너뛰면 템플릿 안내 문구나 다른 칸의
    # "해당 없음"이 통과 경로가 된다 (리뷰 🔴 fail open). 에이전트 칸이 아니면 검사할 것이 없다
    # 하네스 표시 줄은 그 줄의 agents 글자만 세지 않는다 (PR #32 리뷰 🟡 오탐). 표시가 절 전체를
    # 덮으면 에이전트+하네스를 함께 바꾸는 SPEC이 통과한다 (후속 리뷰 🔴) → 그 줄만 지우고 나머지로
    # 판정한다. 판정은 절 전체로 둔다 (층·칸을 나눠 쓴 SPEC을 놓치지 않게)
    rest = NOT_APPLICABLE_LINE.sub("", location.group(1))
    if not AGENT_CELL.search(rest):
        return []
    # 에이전트 칸은 평가 기준이 필수 (docs/ARCHITECTURE.md 칸별 필수 요건 중 기계로 볼 수 있는 것)
    criteria = EVAL.search(body)
    lines = criteria.group(1).splitlines() if criteria else []
    filled = any(_has_value(ln) for ln in lines)
    return [] if filled else ["에이전트 칸인데 '## 평가 기준'이 비어 있다"]


def _has_value(line: str) -> bool:
    """템플릿 자리(`{…}`)나 값 없는 `- 지표:`는 채운 것이 아니다."""
    text = line.strip(" -*")
    if not text or "{" in text:
        return False
    _, colon, value = text.partition(":") if ":" in text else text.partition("：")
    return bool(value.strip()) if colon else True


def problems(body: str) -> list[str]:
    if not body.strip():
        return ["SPEC 본문이 비어 있다"]
    return (
        _discovery_problems(body)
        + _architecture_problems(body)
        + _question_problems(body)
    )


def _question_problems(body: str) -> list[str]:
    section = QUESTIONS.search(body)
    if not section:
        return []
    # 맺음 문구 속 "제안"이 마지막 질문의 제안으로 세지지 않게, 질문 범위에서 뺀다
    closing = "제안대로 결정" in section.group(1)
    text = "\n".join(
        ln for ln in section.group(1).splitlines() if "제안대로 결정" not in ln
    )
    starts = list(ITEM.finditer(text))
    found = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        if not PROPOSAL.search(text[m.start() : end]):
            found.append(f"질문 {i + 1}에 '제안:'이 없다")
    if starts and not closing:
        found.append("마지막에 '제안대로 결정' 문구가 없다")
    return found


def main() -> int:
    # 플랫폼 기본 인코딩(Windows cp949)에 기대지 않는다
    body = (
        sys.stdin.buffer.read().decode("utf-8")
        if hasattr(sys.stdin, "buffer")
        else sys.stdin.read()
    )
    found = problems(body)
    for p in found:
        print(
            f"SPEC 형식: {p} (spec 스킬 CI 모드 — 요구사항 파악, 아키텍처 위치, 질문마다 제안)"
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
