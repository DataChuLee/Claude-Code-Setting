"""Evidence must distinguish execution, assertions, and publication outcomes."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qa_evidence.core import capture_page, parse_scenario, step_records, write_bundle

SECRET = "private-test-secret-7341"
PNG = b"\x89PNG\r\n\x1a\n"
MASK_SELECTOR = "input[type=password], input[type=email], [data-qa-evidence-masked]"
ALLOWED = {"example.test"}
OTHER_HOST = "https://other.test/landing"
CHECK = {"action": "expect_text", "text": "Added"}
CLICK = {"action": "click", "role": "button", "name": "Next"}
FILL = {"action": "fill", "label": "Password", "value": SECRET}


def scenario_data(steps=None):
    return {
        "title": "Checkout evidence",
        "version": "user-declared-v1",
        "viewport": {"width": 1280, "height": 720},
        "captures": [
            {
                "phase": "before",
                "url": "https://example.test/checkout",
                "description": "Reproduce checkout behavior",
                "steps": [] if steps is None else steps,
            }
        ],
    }


class FakeLocator:
    def __init__(self, page, kind, value):
        self.page, self.kind, self.value = page, kind, value
        self.visible_only = False
        self.bound = False

    def element_handle(self):
        """A handle stays on its document; a locator would follow a navigation."""
        handle = FakeLocator(self.page, self.kind, self.value)
        handle.bound = True
        self.page.record("resolve", self.value)
        return handle

    def wait_for_element_state(self, state):
        assert self.bound
        assert state in {"enabled", "editable"}
        if self.page.wait_errors:
            raise self.page.wait_errors.pop(0)

    def get_attribute(self, name):
        assert self.bound
        assert name == "type"
        return self.page.input_types.get(self.value)

    def fill(self, value):
        assert self.bound
        self.page.record("fill", self.value, value)
        self.page.input_types[self.value] = "text"  # The type must be read before.

    def click(self):
        assert self.bound
        self.page.record("click", self.value)
        if self.page.click_error:
            raise RuntimeError(SECRET)

    def filter(self, *, visible):
        self.visible_only = visible
        return self

    @property
    def first(self):
        assert self.visible_only, "hidden matches must be dropped before first"
        return self

    def wait_for(self, *, state):
        assert state == "visible"
        assert self.visible_only
        self.page.record("expect_text", self.value)
        if self.value == self.page.fail_text:
            raise RuntimeError(SECRET)


class FakeFrame:
    def __init__(self, page, name):
        self.page, self.name = page, name

    def locator(self, selector):
        assert selector == MASK_SELECTOR
        return FakeLocator(self.page, "mask", self.name)


class FakePage:
    def __init__(
        self,
        *,
        fail_text=None,
        navigation_error=False,
        screenshot_error=False,
        click_error=False,
        input_types=None,
        moves=None,
    ):
        """moves maps an event name to the address the page has after that event."""
        self.click_error = click_error
        self.wait_errors = []
        self.input_types = dict(input_types or {})
        self.moves = moves or {}
        self.frames = [FakeFrame(self, "main"), FakeFrame(self, "child")]
        self.fail_text = fail_text
        self.navigation_error = navigation_error
        self.screenshot_error = screenshot_error
        self.events = []
        self.url = "about:blank"
        self.masks = []

    def record(self, name, *details):
        self.events.append((name, *details))
        self.url = self.moves.get(name, self.url)

    def add_init_script(self, script):
        assert "data-qa-evidence-masked" in script
        self.record("init_script")

    def goto(self, url, *, wait_until="domcontentloaded", timeout=None):
        assert wait_until == "domcontentloaded"
        self.url = url
        self.record("goto", url)
        if self.navigation_error:
            raise RuntimeError(SECRET)

    def get_by_label(self, label, *, exact=True):
        assert exact
        return FakeLocator(self, "label", label)

    def get_by_role(self, role, *, name, exact=True):
        assert exact
        return FakeLocator(self, "role", (role, name))

    def get_by_text(self, text, *, exact=True):
        assert exact
        return FakeLocator(self, "text", text)

    def locator(self, selector):
        """Waiting for the root element lets a pending navigation become visible."""
        assert selector == "html"
        return SimpleNamespace(wait_for=lambda *, state: self.record("settle"))

    def reload(self, *, wait_until="domcontentloaded"):
        assert wait_until == "domcontentloaded"
        self.record("reload")

    def screenshot(self, *, path, full_page=True, mask):
        assert full_page
        self.record("screenshot")
        self.masks = mask
        if self.screenshot_error:
            raise RuntimeError(SECRET)
        Path(path).write_bytes(PNG)


def capture(tmp_path, data=None, page=None):
    scenario = parse_scenario(scenario_data() if data is None else data)
    result = capture_page(
        FakePage() if page is None else page,
        scenario.captures[0],
        tmp_path / "before.png",
        browser_version="observed-chromium-123",
        allowed_hosts=ALLOWED,
    )
    return scenario, result


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://user:password@example.test/",
        "ftp://example.test/",
    ],
)
def test_rejects_unsafe_urls(url):
    data = scenario_data()
    data["captures"][0]["url"] = url
    with pytest.raises(ValueError):
        parse_scenario(data)


@pytest.mark.parametrize(
    "phases",
    [
        [],
        ["before"] * 2,
        ["../before"],
        ["other"],
        ["before", "after", "error", "before"],
    ],
)
def test_rejects_invalid_or_duplicate_capture_phases(phases):
    data = scenario_data()
    original = data["captures"][0]
    data["captures"] = [dict(original, phase=phase) for phase in phases]
    with pytest.raises(ValueError):
        parse_scenario(data)


def test_executes_authorized_steps_and_counts_successful_checks(tmp_path):
    steps = [
        {"action": "fill", "label": "Quantity", "value": "2"},
        {"action": "click", "role": "button", "name": "Add"},
        {"action": "reload"},
        {"action": "expect_text", "text": "Added"},
    ]
    page = FakePage()
    scenario, result = capture(tmp_path, scenario_data(steps), page)
    assert isinstance(scenario.captures, tuple)
    assert isinstance(scenario.captures[0].steps, tuple)
    assert [event[0] for event in page.events] == [
        "init_script",
        "goto",
        "resolve",
        "fill",
        "resolve",
        "click",
        "reload",
        "expect_text",
        "screenshot",
    ]
    assert (result.execution, result.checks, result.completed_checks) == (
        "completed",
        "passed",
        1,
    )
    assert result.failure_step is None
    assert (tmp_path / result.screenshot).read_bytes().startswith(PNG)
    assert page.masks


@pytest.mark.parametrize("screenshot_error", [False, True])
def test_assertion_failure_stops_steps_and_records_screenshot_failure_separately(
    tmp_path, screenshot_error
):
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Missing"},
            {"action": "click", "role": "button", "name": "Must not click"},
        ]
    )
    page = FakePage(fail_text="Missing", screenshot_error=screenshot_error)
    _, result = capture(tmp_path, data, page)
    assert result.execution == "failed"
    assert result.checks == "failed"
    assert result.failure_step == 1
    assert result.completed_checks == 0
    assert result.error_kind
    assert not any(event[0] == "click" for event in page.events)
    if screenshot_error:
        assert result.screenshot is None
        assert result.screenshot_error
    else:
        assert (tmp_path / result.screenshot).is_file()
        assert result.screenshot_error is None


def test_second_failed_check_cannot_be_reported_as_passed(tmp_path):
    data = scenario_data(
        [
            {"action": "expect_text", "text": "Visible"},
            {"action": "expect_text", "text": "Missing"},
        ]
    )
    _, result = capture(tmp_path, data, FakePage(fail_text="Missing"))
    assert result.checks == "failed"
    assert result.completed_checks == 1
    assert result.failure_step == 2


def test_screenshot_without_checks_is_explicitly_unverified(tmp_path):
    scenario, result = capture(tmp_path)
    assert (result.execution, result.checks) == ("completed", "not_run")
    write_bundle(scenario, [result], tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["publication"] == "not_uploaded"
    assert manifest["results"][0]["checks"] == "not_run"
    for name in ("issue-evidence.md", "pr-evidence.md"):
        report = (tmp_path / name).read_text(encoding="utf-8")
        assert "미검증" in report
        assert "before.png" in report
    assert "before.png" in (tmp_path / "attachments.json").read_text(encoding="utf-8")


def test_navigation_failure_has_no_image_or_completed_checks(tmp_path):
    scenario, result = capture(tmp_path, page=FakePage(navigation_error=True))
    assert result.execution == "failed"
    assert result.checks == "not_run"
    assert result.completed_checks == 0
    assert result.screenshot is None
    write_bundle(scenario, [result], tmp_path)
    for name in ("issue-evidence.md", "pr-evidence.md", "attachments.json"):
        assert "before.png" not in (tmp_path / name).read_text(encoding="utf-8")


def test_empty_input_can_reproduce_validation_errors(tmp_path):
    page = FakePage()
    _, result = capture(
        tmp_path,
        scenario_data([{"action": "fill", "label": "Memo", "value": ""}]),
        page,
    )
    assert ("fill", "Memo", "") in page.events
    assert result.checks == "not_run"


def test_reload_http_failure_stops_even_when_later_text_would_match(tmp_path):
    data = scenario_data(
        [
            {"action": "reload"},
            {"action": "expect_text", "text": "Server error"},
        ]
    )
    page = FakePage()
    page.reload = lambda **kwargs: SimpleNamespace(status=500)
    _, result = capture(tmp_path, data, page)
    assert result.execution == "failed"
    assert result.error_kind == "http_error"
    assert result.failure_step == 1
    assert (result.checks, result.completed_checks) == ("not_run", 0)
    assert not any(event[0] == "expect_text" for event in page.events)


def test_bundle_records_reproduction_and_checks_without_entered_values(tmp_path):
    data = scenario_data(
        [
            {"action": "fill", "label": "Memo", "value": SECRET},
            {"action": "click", "role": "button", "name": "Save"},
            {"action": "expect_text", "text": "Stored: " + SECRET},
        ]
    )
    scenario, result = capture(tmp_path, data)
    write_bundle(scenario, [result], tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    steps = manifest["results"][0]["steps"]
    assert [s["action"] for s in steps] == ["fill", "click", "expect_text"]
    assert steps[1]["target"] == "button / Save"
    assert steps[2]["status"] == "passed"
    assert steps[2]["expectation"].startswith("Stored:")
    body = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "Save" in body and "Stored:" in body
    assert SECRET not in body
    assert SECRET not in (tmp_path / "manifest.json").read_text(encoding="utf-8")


def test_sensitive_values_queries_and_exception_messages_are_not_serialized(tmp_path):
    data = scenario_data(
        [
            {"action": "fill", "label": "Password", "value": SECRET},
            {"action": "expect_text", "text": "Missing"},
        ]
    )
    data["captures"][0]["url"] += "?token=" + SECRET
    scenario, result = capture(tmp_path, data, FakePage(fail_text="Missing"))
    write_bundle(scenario, [result], tmp_path)
    for name in (
        "manifest.json",
        "issue-evidence.md",
        "pr-evidence.md",
        "attachments.json",
    ):
        assert SECRET not in (tmp_path / name).read_text(encoding="utf-8")


def test_bundle_rejects_a_result_whose_image_has_disappeared(tmp_path):
    scenario, result = capture(tmp_path)
    (tmp_path / result.screenshot).unlink()
    with pytest.raises(ValueError):
        write_bundle(scenario, [result], tmp_path)


@pytest.mark.parametrize(
    "difference, allow_url_difference, compatible",
    [
        ("none", False, True),
        ("steps", False, False),
        ("viewport", False, False),
        ("url", False, False),
        ("url", True, True),
    ],
)
def test_comparison_requires_matching_inputs_and_viewports(
    tmp_path, difference, allow_url_difference, compatible
):
    data = scenario_data([{"action": "fill", "label": "Quantity", "value": "1"}])
    after = copy.deepcopy(data["captures"][0])
    after.update(phase="after", version="user-declared-v2")
    if difference == "steps":
        after["steps"][0]["value"] = "2"
    elif difference == "viewport":
        after["viewport"] = {"width": 800, "height": 600}
    elif difference == "url":
        after["url"] = "https://example.test/fixed"
    data["captures"].append(after)
    data["allow_url_difference"] = allow_url_difference
    scenario = parse_scenario(data)
    results = [
        capture_page(
            FakePage(),
            item,
            tmp_path / f"{item.phase}.png",
            browser_version="observed-123",
            allowed_hosts=ALLOWED,
        )
        for item in scenario.captures
    ]
    write_bundle(scenario, results, tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["comparison"]["compatible"] is compatible


@pytest.mark.parametrize(
    "input_type, expected",
    [
        ("password", ["main", "child", "Password"]),
        ("email", ["main", "child", "Password"]),
        ("text", ["main", "child"]),
        (None, ["main", "child"]),
    ],
)
def test_mask_covers_all_frames_and_filled_sensitive_inputs(
    tmp_path, input_type, expected
):
    page = FakePage(input_types={"Password": input_type})
    capture(tmp_path, scenario_data([FILL]), page)
    assert [mask.value for mask in page.masks] == expected


@pytest.mark.parametrize(
    "url",
    ["http://localhost:3000/", "http://127.0.0.1/", "http://[::1]:80/", OTHER_HOST],
)
def test_default_hosts_allow_only_loopback(tmp_path, url):
    data = scenario_data()
    data["captures"][0]["url"] = url
    page = FakePage()
    result = capture_page(
        page, parse_scenario(data).captures[0], tmp_path / "before.png", "observed"
    )
    allowed = url != OTHER_HOST
    assert (("goto", url) in page.events) is allowed
    assert (result.screenshot is not None) is allowed
    assert result.error_kind == (None if allowed else "host_not_allowed")


@pytest.mark.parametrize(
    "url, allowed",
    [
        ("https://EXAMPLE.test:8443/", True),
        ("https://example.test.other.test/", False),
        ("https://sub.example.test/", False),
    ],
)
def test_target_host_is_compared_exactly_without_port(tmp_path, url, allowed):
    data = scenario_data()
    data["captures"][0]["url"] = url
    page = FakePage()
    _, result = capture(tmp_path, data, page)
    assert any(event[0] == "goto" for event in page.events) is allowed
    assert result.execution == ("completed" if allowed else "failed")
    assert result.error_kind == (None if allowed else "host_not_allowed")
    assert (tmp_path / "before.png").exists() is allowed


@pytest.mark.parametrize(
    "moved_by, steps, failure_step",
    [
        ("goto", [], None),
        ("goto", [FILL], 1),
        ("click", [CLICK], None),
        ("click", [CLICK, FILL], 2),
        ("reload", [{"action": "reload"}, FILL], 2),
        ("resolve", [FILL], 1),
        ("resolve", [CLICK], 1),
    ],
)
def test_leaving_allowed_hosts_stops_before_next_step_and_capture(
    tmp_path, moved_by, steps, failure_step
):
    page = FakePage(moves={moved_by: OTHER_HOST})
    _, result = capture(tmp_path, scenario_data(steps), page)
    assert (result.execution, result.error_kind) == ("failed", "host_not_allowed")
    assert result.failure_step == failure_step
    assert (result.screenshot, result.screenshot_error) == (None, "host_not_allowed")
    assert not {"fill", "screenshot"} & {event[0] for event in page.events}
    if moved_by == "resolve":
        assert not any(event[0] == "click" for event in page.events)


def test_leaving_allowed_hosts_after_last_step_keeps_executed_step_records(tmp_path):
    page = FakePage(moves={"click": OTHER_HOST})
    scenario, result = capture(tmp_path, scenario_data([CHECK, CLICK]), page)
    records = step_records(scenario.captures[0], result)
    assert [r["status"] for r in records] == ["passed", "completed"]
    write_bundle(scenario, [result], tmp_path)
    report = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "실패 단계: 촬영" in report


def test_leaving_allowed_hosts_marks_unexecuted_step_as_not_run(tmp_path):
    page = FakePage(moves={"click": OTHER_HOST})
    scenario, result = capture(tmp_path, scenario_data([CLICK, FILL]), page)
    records = step_records(scenario.captures[0], result)
    assert [r["status"] for r in records] == ["completed", "not_run"]


def test_missing_text_after_leaving_allowed_hosts_is_not_a_failed_check(tmp_path):
    page = FakePage(fail_text="Added", moves={"expect_text": OTHER_HOST})
    _, result = capture(tmp_path, scenario_data([CHECK]), page)
    assert (result.checks, result.error_kind) == ("not_run", "host_not_allowed")


def test_failure_during_unreported_navigation_is_classified_after_it_settles(tmp_path):
    page = FakePage(click_error=True, moves={"settle": OTHER_HOST})
    _, result = capture(tmp_path, scenario_data([CLICK]), page)
    assert (result.failure_step, result.error_kind) == (1, "host_not_allowed")


@pytest.mark.parametrize(
    "errors, lookups, clicks",
    [
        ([RuntimeError("detached")], 2, 1),
        ([RuntimeError("detached")] * 3, 3, 0),
        ([TimeoutError("still disabled")], 1, 0),
    ],
)
def test_only_the_wait_before_an_action_is_retried(tmp_path, errors, lookups, clicks):
    page = FakePage()
    page.wait_errors = list(errors)
    _, result = capture(tmp_path, scenario_data([CLICK]), page)
    names = [event[0] for event in page.events]
    assert (names.count("resolve"), names.count("click")) == (lookups, clicks)
    assert result.error_kind == (None if clicks else "action_failed")


def test_failed_click_is_not_repeated(tmp_path):
    page = FakePage(click_error=True)
    capture(tmp_path, scenario_data([CLICK]), page)
    assert [event[0] for event in page.events].count("click") == 1


def test_redirect_without_steps_is_reported_as_connection_stage(tmp_path):
    page = FakePage(moves={"goto": OTHER_HOST})
    scenario, result = capture(tmp_path, page=page)
    write_bundle(scenario, [result], tmp_path)
    report = (tmp_path / "issue-evidence.md").read_text(encoding="utf-8")
    assert "실패 단계: 접속/시작" in report


def test_text_found_after_leaving_allowed_hosts_is_not_a_passed_check(tmp_path):
    page = FakePage(moves={"expect_text": OTHER_HOST})
    _, result = capture(tmp_path, scenario_data([CHECK]), page)
    assert (result.checks, result.completed_checks) == ("not_run", 0)
    assert result.error_kind == "host_not_allowed"


def test_leaving_allowed_hosts_during_capture_deletes_image(tmp_path):
    page = FakePage(moves={"screenshot": OTHER_HOST})
    _, result = capture(tmp_path, page=page)
    assert ("screenshot",) in page.events
    assert (result.execution, result.error_kind) == ("failed", "host_not_allowed")
    assert (result.screenshot, result.screenshot_error) == (None, "host_not_allowed")
    assert not (tmp_path / "before.png").exists()


@pytest.mark.parametrize("url", ["about:blank", "chrome-error://chromewebdata/"])
def test_non_http_page_address_is_not_a_host_violation(tmp_path, url):
    page = FakePage(moves={"click": url})
    _, result = capture(tmp_path, scenario_data([CLICK, CHECK]), page)
    assert (result.execution, result.checks) == ("completed", "passed")
    assert result.error_kind is None
    assert result.screenshot == "before.png"


@pytest.mark.parametrize(
    "reason, step, failure_step, error_kind",
    [
        ("click", CLICK, 2, "action_failed"),
        ("reload", {"action": "reload"}, 2, "http_error"),
        ("host", CLICK, 3, "host_not_allowed"),
        ("host_last", CLICK, None, "host_not_allowed"),
    ],
)
def test_stop_after_passed_check_is_reported_as_incomplete(
    tmp_path, reason, step, failure_step, error_kind
):
    page = FakePage(
        click_error=reason == "click",
        moves={"click": OTHER_HOST} if reason.startswith("host") else None,
    )
    if reason == "reload":
        page.reload = lambda **kwargs: SimpleNamespace(status=500)
    steps = [CHECK, step] if reason == "host_last" else [CHECK, step, CHECK]
    scenario, result = capture(tmp_path, scenario_data(steps), page)
    assert (result.execution, result.checks) == ("failed", "incomplete")
    assert (result.failure_step, result.error_kind) == (failure_step, error_kind)
    assert result.completed_checks == 1
    write_bundle(scenario, [result], tmp_path)
    for name in ("issue-evidence.md", "pr-evidence.md"):
        report = (tmp_path / name).read_text(encoding="utf-8")
        assert "일부 검사 후 중단" in report
        assert "기능 미검증" not in report


@pytest.mark.parametrize(
    "values, text, expected",
    [
        (["Secret Memo"], "Stored: SECRET memo", "Stored: [입력값 제외]"),
        (["  secret  memo "], "Got secret\n memo!", "Got [입력값 제외]!"),
        (["a"], "Quantity a", "Quantity [입력값 제외]"),
        (["2"], "Total 2", "Total [입력값 제외]"),
        (["2"], "Total 25", "Total 25"),
        (["홍길동"], "홍길동님 환영합니다", "[입력값 제외]님 환영합니다"),
        ([" abc "], "xabcx (abc)", "xabcx ([입력값 제외])"),
        (["abcd"], "xabcdx", "x[입력값 제외]x"),
        (["a.*b"], "aXXb a.*b", "aXXb [입력값 제외]"),
        (["memo", "memo text"], "memo text", "[입력값 제외]"),
        (["secret", "입력값"], "secret 입력값", "[입력값 제외] [입력값 제외]"),
        (["   "], "a   b", "a   b"),
    ],
)
def test_entered_values_are_removed_from_step_records(tmp_path, values, text, expected):
    steps = [{"action": "fill", "label": "Quantity", "value": v} for v in values]
    steps.append({"action": "expect_text", "text": text})
    scenario, result = capture(tmp_path, scenario_data(steps))
    records = step_records(scenario.captures[0], result)
    assert records[-1]["expectation"] == expected
    assert records[0]["target"] == "Quantity"
