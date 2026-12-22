# QA 캡처 증거 DESIGN
> 기능 지도 (지침이 아니라 정보)

## 목적
Playwright로 지정한 동작을 실행하고, 실제 PNG와 이슈·PR용 증거 초안을 만든다. 외부 게시는 하지 않는다.

## 인터페이스
- `python -m qa_evidence scenario.json --output tmp/evidence/run-name`
- `src/qa_evidence/core.py`: 설정 검증, 단일 화면 실행, 본문·기록 생성 (브라우저 의존성 없음)
- `src/qa_evidence/__main__.py`: 선택 의존성 Playwright로 Chromium 실행, 새 출력 폴더 관리

## 결정
- 게시 절차는 기존 `agent-ship`과 `gh --attach`를 사용한다.
- 촬영·기능 검사·업로드 상태를 분리한다. 검사가 없으면 미검증이다.
- JSON과 Markdown은 사용자 입력 설명과 도구 관찰값을 구분한다.
- 출력과 실제 테스트 자료는 gitignore 대상 `tmp/`에 둔다.

## 검사
`python -m pytest tests/test_qa_evidence.py` (기본 검사에 브라우저 설치 불필요)
실제 Chromium 검증은 `python -m pytest -m browser tests/test_qa_evidence_browser.py`로 별도 실행한다.
