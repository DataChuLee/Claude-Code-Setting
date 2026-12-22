"""Opt-in, real Chromium validation against a local intentionally broken app."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from qa_evidence.__main__ import run
from qa_evidence.core import parse_scenario

pytestmark = pytest.mark.browser

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Evidence test fixture</title><style>
body {font:20px Arial;background:#f3f5f7;color:#17202a;margin:50px}
main {max-width:680px;background:white;padding:30px;border:1px solid #ccc}
input,button {font:inherit;margin:8px;padding:8px} h1 {font-size:28px}
</style><main><h1>Save and reload — VERSION</h1>
<p>Local test fixture, synthetic data only.</p>
<label for="memo">Memo</label><input id="memo"><button>Save</button>
<p id="message"></p><p id="stored"></p>
<label for="email">Email</label><input id="email" type="email" value="test@example.test">
<label for="password">Password</label><input id="password" type="password" value="fixture-only">
</main><script>
const memo = document.querySelector('#memo');
memo.value = localStorage.getItem('memo') || '';
document.querySelector('#stored').textContent = 'Stored: ' + memo.value;
document.querySelector('button').onclick = () => {
SAVE
document.querySelector('#message').textContent = 'Saved';
};
</script></html>"""


@pytest.fixture
def local_app():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in {"/before", "/after"}:
                self.send_error(404)
                return
            fixed = self.path == "/after"
            body = (
                PAGE.replace("VERSION", "fixed" if fixed else "broken")
                .replace(
                    "SAVE", "localStorage.setItem('memo', memo.value);" if fixed else ""
                )
                .encode()
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_real_capture_keeps_failed_before_and_passed_after(local_app, tmp_path):
    scenario = parse_scenario(
        {
            "title": "Save survives reload — local fixture",
            "version": "synthetic-fixture",
            "timeout_ms": 5000,
            "allow_url_difference": True,
            "viewport": {"width": 1000, "height": 720},
            "captures": [
                {
                    "phase": phase,
                    "url": f"{local_app}/{phase}",
                    "description": "Stored memo after reload",
                    "steps": [
                        {
                            "action": "fill",
                            "label": "Memo",
                            "value": "QA evidence demo",
                        },
                        {"action": "click", "role": "button", "name": "Save"},
                        {"action": "reload"},
                        {"action": "expect_text", "text": "Stored: QA evidence demo"},
                    ],
                }
                for phase in ("before", "after")
            ],
        }
    )
    output = tmp_path / "capture"
    assert run(scenario, output) == 1  # The before failure must not become success.
    report = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert [r["checks"] for r in report["results"]] == ["failed", "passed"]
    assert report["publication"] == "not_uploaded"
    assert report["comparison"]["compatible"]
    for phase in ("before", "after"):
        assert (output / f"{phase}.png").stat().st_size > 1000
    body = (output / "pr-evidence.md").read_text(encoding="utf-8")
    assert "before.png" in body and "after.png" in body
    original = (output / "manifest.json").read_bytes()
    with pytest.raises(FileExistsError):
        run(scenario, output)
    assert (output / "manifest.json").read_bytes() == original


def test_real_screenshot_alone_does_not_claim_functional_success(local_app, tmp_path):
    scenario = parse_scenario(
        {
            "title": "Screenshot only",
            "version": "fixture",
            "captures": [
                {
                    "phase": "error",
                    "url": f"{local_app}/before",
                    "description": "Initial screen",
                }
            ],
        }
    )
    output = tmp_path / "capture"
    assert run(scenario, output) == 0
    result = json.loads((output / "manifest.json").read_text(encoding="utf-8"))[
        "results"
    ][0]
    assert result["checks"] == "not_run" and result["screenshot"] == "error.png"
