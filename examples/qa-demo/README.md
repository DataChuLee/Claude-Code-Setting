# Fieldnotes: 실제로 조작하는 프론트 QA 데모

메모 입력·저장·새로고침을 테스트하는 HTML/CSS/JavaScript 화면이다. 외부 폰트나 npm 설치가 필요 없다. 실제 개인정보는 입력하지 않는다.

## 실행

프로젝트 루트에서 다음 명령을 실행하고 브라우저로 접속한다. 서버 종료는 해당 터미널에서 Ctrl+C다.

```powershell
python -m http.server 4174 --bind 127.0.0.1 --directory examples/qa-demo
```

| 주소 | 동작 |
|---|---|
| http://127.0.0.1:4174/broken/ | 저장 안내는 나오지만 실제 저장을 생략해 새로고침 후 메모가 사라짐 |
| http://127.0.0.1:4174/fixed/ | 저장 후 새로고침해도 같은 브라우저에 메모가 유지됨 |

루트 주소는 수정 버전을 표시한다. 화면 상단 링크로 두 버전을 오갈 수 있다. 두 버전은 서로 다른 테스트 데이터 키를 사용한다. `테스트 데이터 초기화`는 현재 버전의 테스트 메모만 지운다. 빈 입력은 두 버전 모두 오류를 안내하며 저장하지 않는다.

오류 버전은 비교 실험을 위한 의도적 결함이다. 수정 버전은 localStorage 저장을 확인하는 데모이며 실제 서버·계정·데이터베이스 저장을 검증하지 않는다.

## 실제 캡처와 본문 생성

서버를 켠 상태에서 프로젝트의 qa 의존성과 Chromium을 준비한 뒤 실행한다. 자세한 설치·첨부 방법은 [화면 증거 사용법](../../docs/QA_EVIDENCE.md)을 따른다.

```powershell
python -m qa_evidence examples/qa-demo/scenario.json --output tmp/evidence/frontend-demo
```

기존 출력 폴더는 덮어쓰지 않으므로 재실행 시 새 폴더를 지정한다. 시나리오는 초기화 → 입력 → 저장 → 저장 안내 확인 → 새로고침 → 메모 유지 검사를 실행한다.

예상 결과는 수정 전 `failed`(검사 1개 통과 후 마지막 검사 실패), 수정 후 `passed`(검사 2개 통과)다. 수정 전 실패를 재현하므로 전체 종료 코드는 **1**이다. `before.png`, `after.png`, `manifest.json`, `issue-evidence.md`, `pr-evidence.md`, `attachments.json`이 생성된다. GitHub에는 자동 게시하지 않는다.

## 브라우저 검사

```powershell
python -m pytest -m browser tests/test_qa_demo_browser.py
```

검사는 임시 포트에서 자체 서버를 열고 종료한다. 기본 4174 서버를 실행할 필요가 없다. 수정 전후 캡처·검사, 모바일 가로 넘침, 빈 입력 안내, 초기화, 메모를 HTML로 실행하지 않는 동작을 확인한다.

## PR 자동 검사

PR 생성·코드 push 시 별도의 `qa / browser` 검사가 자동 실행된다. 검사 결과와 캡처·trace 확인 방법은 [PR 브라우저 QA](QA_AUTOMATION.md)에 있다. 기존 기본 CI와 독립적으로 실행한다.

```powershell
python -m pip install playwright
python -m playwright install chromium
python examples/qa-demo/check_save.py --url http://127.0.0.1:4174/ --expect persistent
```

데이터가 유지되지 않으면 종료 코드 1, 유지되면 0이다. `--expect lost`는 오류가 재현되는 비교용 화면을 확인할 때만 사용한다. 이는 저장 기능이 정상이라는 뜻이 아니다.
