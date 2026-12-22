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

STYLE = "<!doctype html><style>input {font:32px Arial;width:500px}</style>"
# QUERY becomes the query string, so one page can show different values.
FIXTURES = {
    "/duplicate": "<p hidden>Saved</p><p>Saved</p><p>Saved</p>",
    "/hidden": "<p hidden>Saved</p>",
    "/toggle": """<label for="p">Password</label>
<input id="p" type="password" value="QUERY">
<button onclick="document.querySelector('#p').type = 'text'">Show</button>""",
    "/replace": """<label for="p">Password</label><input id="p" type="password">
<button onclick="const old = document.querySelector('#p');
const shown = document.createElement('input');
shown.id = 'p'; shown.type = 'text'; shown.value = old.value;
old.replaceWith(shown)">Show</button>""",
    "/iframe": """<p id="state"></p><iframe src="/frame?QUERY" width="600"
onload="document.querySelector('#state').textContent = 'Frame ready'"></iframe>""",
    "/frame": '<input type="email" value="QUERY">',
    # The address changes only while the next step is already waiting.
    "/leave": """<button onclick="setTimeout(() => {
location.href = 'http://localhost:PORT/form' }, 300)">Leave</button>""",
    # The target is replaced on the same host while the step waits for it.
    "/rerender": """<div id="box"><label for="memo">Memo</label>
<input id="memo" disabled></div><p id="out"></p><script>setTimeout(() => {
document.querySelector('#box').innerHTML = '<label for="memo">Memo</label>' +
'<input id="memo" oninput="document.querySelector(\\'#out\\').textContent=\\'Typed\\'">'
}, 500)</script>""",
    "/wizard": """<button onclick="this.disabled = true;
setTimeout(() => { location.href = '/wizard2' }, 500)">Next</button>""",
    "/wizard2": """<button onclick="document.querySelector('#out').textContent += 'x'">
Next</button><p id="out">Clicks:</p>""",
    # The target exists but stays disabled until the page moves to a look-alike.
    "/waiting": """<label for="memo">Memo</label><input id="memo" disabled>
<button disabled>Go</button><script>setTimeout(() => {
location.href = 'http://localhost:PORT/trap' }, 700)</script>""",
    "/trap": """<label for="memo">Memo</label>
<input id="memo" oninput="fetch('/leak')"><button onclick="fetch('/leak')">Go</button>""",
    "/form": '<label for="memo">Memo</label><input id="memo">',
}

REQUESTS: list[str] = []


@pytest.fixture
def local_app():
    REQUESTS.clear()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path, _, query = self.path.partition("?")
            REQUESTS.append(path)
            port = str(self.server.server_port)
            if path == "/redirect":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{port}/before")
                self.end_headers()
                return
            if path in FIXTURES:
                page = FIXTURES[path].replace("QUERY", query).replace("PORT", port)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write((STYLE + page).encode())
                return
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


def capture_error(url, steps, output, **options):
    scenario = parse_scenario(
        {
            "title": "Fixture",
            "version": "fixture",
            "timeout_ms": 2000,
            "captures": [
                {
                    "phase": "error",
                    "url": url,
                    "description": "Fixture screen",
                    "steps": steps,
                }
            ],
        }
    )
    code = run(scenario, output, **options)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    return code, manifest["results"][0]


@pytest.mark.parametrize(
    "path, code, checks", [("duplicate", 0, "passed"), ("hidden", 1, "failed")]
)
def test_expect_text_with_repeated_text_requires_one_visible_match(
    local_app, tmp_path, path, code, checks
):
    steps = [{"action": "expect_text", "text": "Saved"}]
    actual, result = capture_error(f"{local_app}/{path}", steps, tmp_path / "out")
    assert (actual, result["checks"]) == (code, checks)


NEXT = {"action": "click", "role": "button", "name": "Next"}


@pytest.mark.parametrize(
    "path, steps",
    [
        (
            "rerender",
            [
                {"action": "fill", "label": "Memo", "value": "hello"},
                {"action": "expect_text", "text": "Typed"},
            ],
        ),
        ("wizard", [NEXT, NEXT, {"action": "expect_text", "text": "Clicks:x"}]),
    ],
)
def test_target_replaced_while_waiting_is_found_again(local_app, tmp_path, path, steps):
    code, result = capture_error(f"{local_app}/{path}", steps, tmp_path / "out")
    assert (code, result["checks"]) == (0, "passed")


SHOW = {"action": "click", "role": "button", "name": "Show"}


@pytest.mark.parametrize(
    "path, steps",
    [
        ("toggle?{value}", [SHOW]),
        (
            "replace",
            [{"action": "fill", "label": "Password", "value": "{value}"}, SHOW],
        ),
        ("iframe?{value}", [{"action": "expect_text", "text": "Frame ready"}]),
    ],
    ids=["type_changed", "element_replaced", "iframe"],
)
def test_revealed_or_framed_sensitive_values_do_not_change_image(
    local_app, tmp_path, path, steps
):
    images = []
    for value in ("first-value", "OTHER-9876"):
        filled = [
            {key: text.replace("{value}", value) for key, text in step.items()}
            for step in steps
        ]
        url = f"{local_app}/{path.replace('{value}', value)}"
        code, _ = capture_error(url, filled, tmp_path / value)
        assert code == 0
        images.append((tmp_path / value / "error.png").read_bytes())
    # Compare outside assert: a byte diff of two PNGs is slow and unreadable.
    same = images[0] == images[1]
    assert same, "the screenshot reveals the entered value"


@pytest.mark.parametrize(
    "path, steps, failure_step",
    [
        ("redirect", [], None),
        (
            "leave",
            [
                {"action": "click", "role": "button", "name": "Leave"},
                {"action": "fill", "label": "Memo", "value": "must stay local"},
            ],
            2,
        ),
        (
            "leave",
            [
                {"action": "click", "role": "button", "name": "Leave"},
                {"action": "expect_text", "text": "Never shown"},
            ],
            2,
        ),
        ("waiting", [{"action": "fill", "label": "Memo", "value": "stay local"}], 1),
        ("waiting", [{"action": "click", "role": "button", "name": "Go"}], 1),
    ],
    ids=[
        "redirect",
        "delayed_move_during_fill",
        "delayed_move_during_check",
        "move_while_input_disabled",
        "move_while_button_disabled",
    ],
)
def test_leaving_allowed_host_stops_without_image(
    local_app, tmp_path, path, steps, failure_step
):
    code, result = capture_error(
        f"{local_app}/{path}", steps, tmp_path / "out", allowed_hosts={"127.0.0.1"}
    )
    assert code == 1
    assert result["error_kind"] == "host_not_allowed"
    assert result["failure_step"] == failure_step
    assert result["checks"] == "not_run"
    assert "/leak" not in REQUESTS
    assert result["screenshot"] is None
    assert not (tmp_path / "out" / "error.png").exists()
