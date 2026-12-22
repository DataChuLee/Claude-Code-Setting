# 화면 캡처를 이슈·PR에 반영하기

이 도구는 실제 브라우저에서 지정한 동작을 실행하고 PNG와 증거 초안을 저장한다. 사이트를 자동 탐색하거나 LLM으로 결함을 판정하지 않으며, GitHub에 자동 게시하지 않는다.

## 설치와 실행

```powershell
python -m pip install -e ".[dev,qa]"
python -m playwright install chromium
python -m qa_evidence tmp/scenario.json --output tmp/evidence/run-01
```

새 출력 폴더만 사용할 수 있다. `--output`을 생략하면 `tmp/evidence/` 아래 새 시각별 폴더를 만든다. Chromium은 각 촬영마다 새 세션을 사용하므로 기존 로그인·쿠키를 가져오지 않는다. 테스트 계정과 데이터만 사용한다. 비밀번호·이메일 입력란은 PNG에서 마스킹하지만, 다른 화면 영역의 개인정보는 자동 제거되지 않으므로 촬영 전후에 직접 확인한다. iframe 안의 입력란과 "비밀번호 보기"로 글자가 드러난 입력란도 가린다. 처음부터 일반 텍스트 칸이거나 화면 본문에 다시 표시된 값은 가리지 못한다. "보기"를 먼저 누른 뒤 입력하는 순서와 closed shadow DOM도 가리지 못할 수 있으니, 비밀번호는 보기 전에 입력하고 PNG를 직접 확인한다.

**기본으로 내 PC(`localhost`, `127.0.0.1`, `::1`)만 연다.** 다른 서비스는 실행할 때 호스트를 직접 허용한다. 여러 개면 옵션을 반복한다. 포트는 구분하지 않는다.

```powershell
python -m qa_evidence tmp/scenario.json --allow-host staging.example.com
```

허용하지 않은 주소이거나 리다이렉트·클릭으로 그런 주소로 넘어가면 `host_not_allowed`로 중단하고 이미지를 남기지 않는다. 다른 사람이나 에이전트가 만든 설정은 `url`을 확인한 뒤 허용한다. 이동 요청 자체와 새 창, 허용한 페이지가 부르는 이미지·스크립트·iframe은 막지 않는다.

## 시나리오 작성

아래는 설정 형식 예시다. 주소·설명·버전·동작은 실제 서비스에 맞춰 바꾼다. 두 주소는 서로 다른 버전을 제공한다는 가정이며, 실제 확인 없이 버전 차이로 단정하지 않는다.

```json
{
  "title": "저장 후 새로고침해도 메모가 유지되는지 확인",
  "version": "사용자가 지정한 서비스 버전",
  "viewport": {"width": 1000, "height": 720},
  "timeout_ms": 5000,
  "allow_url_difference": true,
  "captures": [
    {
      "phase": "before",
      "url": "http://localhost:3000/before",
      "description": "수정 전 저장 후 새로고침한 화면",
      "version": "수정 전 버전 (입력)",
      "steps": [
        {"action": "fill", "label": "Memo", "value": "QA demo"},
        {"action": "click", "role": "button", "name": "Save"},
        {"action": "reload"},
        {"action": "expect_text", "text": "Stored: QA demo"}
      ]
    },
    {
      "phase": "after",
      "url": "http://localhost:3000/after",
      "description": "수정 후 같은 동작을 실행한 화면",
      "version": "수정 후 버전 (입력)",
      "steps": [
        {"action": "fill", "label": "Memo", "value": "QA demo"},
        {"action": "click", "role": "button", "name": "Save"},
        {"action": "reload"},
        {"action": "expect_text", "text": "Stored: QA demo"}
      ]
    }
  ]
}
```

촬영 구분은 `before`·`after`·`error` 중 중복 없이 1~3개다. 오류 화면만 필요하면 `error` 하나를 지정한다. `steps`가 없으면 화면만 촬영하고 **기능 미검증**이라고 기록한다.

| 동작 | 지정할 항목 |
|---|---|
| `fill` | 입력란의 `label`, 테스트 입력 `value` |
| `click` | 접근성 `role`, 버튼·링크 등의 `name` |
| `reload` | 추가 항목 없음 |
| `expect_text` | 정확히 일치하는 텍스트 `text`가 한 곳 이상 표시될 때까지 검사 |

첫 실패 이후 같은 화면의 후속 동작은 중단한다. 이후 `after` 촬영은 별도로 진행한다. 화면 크기·동작·입력·검사 정의가 모두 같아야 설정상 비교 가능하다. URL 차이는 `allow_url_difference: true`인 경우에만 허용하며 보고서에서 주소와 버전을 표시한다. 데이터·서버 환경까지 동일하다고 보장하지 않는다.

## 출력과 종료 코드

| 출력 | 의미 |
|---|---|
| `before.png` / `after.png` / `error.png` | 실제 확보한 이미지에 한해서 생성 |
| `manifest.json` | 관찰한 Chromium 버전·촬영 시각·주소·실패 단계·검사 결과 |
| `issue-evidence.md` | 문제 화면과 조건을 설명하는 로컬 증거 초안 |
| `pr-evidence.md` | 촬영한 화면과 전후 비교 조건·검사를 설명하는 로컬 증거 초안 |
| `attachments.json` | 실제 이미지 파일 목록. `issue`와 `pr`별 첨부 대상을 구분 |

사용자가 입력한 서비스 버전·설명과 도구 관찰값은 구분한다. 재현 동작·대상·기대 텍스트와 단계별 상태는 JSON·본문에 남긴다. 입력 `value`는 제외하고 기대 텍스트 등에 들어간 같은 값도 대소문자·공백 차이를 무시하고 대체한다. 3자 이하의 짧은 값은 단어로 떨어져 있을 때만 대체한다. URL 쿼리·fragment와 상세 예외 메시지는 저장하지 않는다. 경로·설명 등 나머지 입력에도 민감정보를 넣지 않는다.

- 종료 코드 `0`: 지정한 실행과 촬영 완료. 검사가 없었다면 기능 성공을 뜻하지 않는다.
- 종료 코드 `1`: 동작·검사·브라우저·촬영 중 실패. 수정 전 오류를 재현한 경우에도 실패 코드를 유지한다. 기록에서 각 촬영 결과를 따로 확인한다.
- 종료 코드 `2`: 잘못된 설정·기존 출력 폴더·출력 쓰기 실패. 완료로 취급하지 않는다.

## 이미지 확인과 본문 첨부

먼저 PNG를 열어 설명과 실제 화면, 개인정보 제외 상태를 확인한다. 생성된 증거 초안은 이슈 또는 PR의 중요한 설명에 통합한다. 명령·전체 로그를 PR에 복사하지 않는다.

설치한 `gh`의 해당 명령 도움말에서 `--attach` 지원을 확인한다. GitHub 파일 첨부에는 저장소 push 권한이 필요하다. 아래 번호는 사용자가 지정한 실제 대상으로 바꾸며, 명령은 **실제 게시 작업**이다.

```powershell
gh issue comment 42 --body-file tmp/evidence/run-01/issue-evidence.md --attach tmp/evidence/run-01/before.png
gh pr comment 43 --body-file tmp/evidence/run-01/pr-evidence.md --attach tmp/evidence/run-01/before.png --attach tmp/evidence/run-01/after.png
```

위 예시는 기존 본문을 덮어쓰지 않고 증거 댓글을 추가한다. 본문에 넣을 경우에는 기존 글을 먼저 읽고 합친 뒤 `gh issue/pr edit --body-file ... --attach ...`를 사용한다. 새 PR 생성은 기존 `agent-ship` 절차를 따르며 `--draft`를 유지한다. 이슈는 `attachments.json`의 `issue`, PR은 `pr` 목록을 사용한다. `after`만 있는 자료를 오류 재현 증거처럼 올리지 않는다.

Markdown의 `./before.png`는 본문 파일 폴더 기준이다. 본문을 다른 폴더로 옮기면 이미지 참조도 맞춘다. `--attach`를 함께 전달하면 GitHub CLI가 실제 첨부 URL로 치환한다. 첨부하지 않은 로컬 경로는 GitHub에서 볼 수 없다.

일부 업로드 실패에도 글은 생성될 수 있다. 비정상 종료 시 출력 URL·기존 대상·실제 본문을 조회한 뒤 판단하고 생성 명령을 무조건 반복하지 않는다. 게시 후 본문 또는 댓글에 원격 첨부 URL이 반영됐는지 확인한다. 도구의 로컬 기록 `publication: not_uploaded`는 외부 게시 상태를 자동 추적하지 않는다.

## 검증

```powershell
python -m pytest tests/test_qa_evidence.py tests/test_qa_evidence_cli.py
python -m pytest -m browser tests
```

기본 검사는 브라우저 없이 실행한다. `browser` 검사는 Chromium으로 로컬 합성 데이터 화면을 열어 저장 실패/수정 후 유지 상태, 실제 PNG 생성과 마스킹, 주소 제한을 확인한다. PR에서는 `qa` 워크플로가 실행한다. 실제 서비스나 GitHub 업로드 성공을 검증하는 테스트는 아니다.

참고: [Playwright 촬영](https://playwright.dev/python/docs/screenshots), [GitHub CLI 첨부](https://docs.github.com/en/github-cli/github-cli/attaching-files-with-github-cli).
