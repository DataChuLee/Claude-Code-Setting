# QA 캡처 증거 DESIGN
> 기능 지도 (지침이 아니라 정보)

## 목적
Playwright로 지정한 동작을 실행하고, 실제 PNG와 이슈·PR용 증거 초안을 만든다. 외부 게시는 하지 않는다.

## 인터페이스
- `python -m qa_evidence scenario.json --output tmp/evidence/run-name [--allow-host 호스트]`
- `src/qa_evidence/core.py`: 설정 검증, 단일 화면 실행, 본문·기록 생성 (브라우저 의존성 없음)
- `src/qa_evidence/__main__.py`: 선택 의존성 Playwright로 Chromium 실행, 새 출력 폴더 관리

## 결정
- 게시 절차는 기존 `agent-ship`과 `gh --attach`를 사용한다.
- 촬영·기능 검사·업로드 상태를 분리한다. 검사가 없으면 미검증이다.
- JSON과 Markdown은 사용자 입력 설명과 도구 관찰값을 구분한다.
- 접속은 기본 localhost만. 추가 허용은 명령줄에서만 받고, 동작마다 그리고 촬영 전후에 현재 호스트를 확인한다. 입력·클릭은 요소를 현재 문서에 묶은 뒤(`element_handle`) 실행해, 기다리는 사이 이동한 페이지에서 동작하지 않게 한다. 대기 중 요소가 다시 그려지면 두 번까지 새로 찾고, 입력·클릭 자체는 반복하지 않는다.
- 마스킹은 세 가지를 합친다: 모든 프레임의 비밀번호·이메일 칸, 종류가 바뀐 입력란에 붙인 표시, 도구가 채운 비밀번호·이메일 칸의 label.
- 출력과 실제 테스트 자료는 gitignore 대상 `tmp/`에 둔다.

## 검사
`python -m pytest tests/test_qa_evidence.py` (기본 검사에 브라우저 설치 불필요)
실제 Chromium 검증은 `python -m pytest -m browser tests`로 별도 실행하며, PR에서는 `qa` 워크플로가 돌린다.
