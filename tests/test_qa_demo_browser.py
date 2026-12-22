"""Exercise the actual demo frontend with the reusable capture tool."""

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from qa_evidence.__main__ import run
from qa_evidence.core import parse_scenario

pytestmark = pytest.mark.browser
DEMO = Path(__file__).resolve().parents[1] / "examples" / "qa-demo"


@pytest.fixture
def demo_server():
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(Handler, directory=str(DEMO))
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_demo_has_reproducible_bug_and_persistent_fix(demo_server, tmp_path):
    data = json.loads((DEMO / "scenario.json").read_text(encoding="utf-8"))
    for capture in data["captures"]:
        capture["url"] = capture["url"].replace("http://127.0.0.1:4173", demo_server)
    output = tmp_path / "demo"
    assert run(parse_scenario(data), output) == 1
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert [r["checks"] for r in manifest["results"]] == ["failed", "passed"]
    assert [r["completed_checks"] for r in manifest["results"]] == [1, 2]
    assert all(
        (output / f"{phase}.png").stat().st_size > 2000 for phase in ("before", "after")
    )
    assert manifest["publication"] == "not_uploaded"


def test_demo_empty_input_reset_mobile_layout_and_text_safety(demo_server):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"{demo_server}/fixed/")
            page.get_by_role("button", name="테스트 데이터 초기화", exact=True).click()
            page.get_by_role("button", name="메모 저장", exact=True).click()
            expect(page.get_by_role("status")).to_have_text(
                "메모 내용을 입력해 주세요."
            )
            page.get_by_label("메모 내용", exact=True).fill("<b>안전한 메모</b>")
            page.get_by_role("button", name="메모 저장", exact=True).click()
            page.reload()
            expect(page.get_by_text("<b>안전한 메모</b>", exact=True)).to_be_visible()
            assert page.locator("#saved-note b").count() == 0
            assert page.evaluate(
                "document.documentElement.scrollWidth <= window.innerWidth"
            )
            page.get_by_role("button", name="테스트 데이터 초기화", exact=True).click()
            page.reload()
            expect(
                page.get_by_text("아직 저장된 메모가 없습니다.", exact=True)
            ).to_be_visible()
            assert not errors
        finally:
            browser.close()
