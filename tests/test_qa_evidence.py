"""Evidence must distinguish execution, assertions, and publication outcomes."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from qa_evidence.core import capture_page, parse_scenario, write_bundle

SECRET = "private-test-secret-7341"
PNG = b"\x89PNG\r\n\x1a\n"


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

    def fill(self, value):
        self.page.events.append(("fill", self.value, value))

    def click(self):
        self.page.events.append(("click", self.value))

    def wait_for(self, *, state):
        assert state == "visible"
        self.page.events.append(("expect_text", self.value))
        if self.value == self.page.fail_text:
            raise RuntimeError(SECRET)


class FakePage:
    def __init__(
        self, *, fail_text=None, navigation_error=False, screenshot_error=False
    ):
        self.fail_text = fail_text
        self.navigation_error = navigation_error
        self.screenshot_error = screenshot_error
        self.events = []
        self.url = "about:blank"
        self.masks = []

    def goto(self, url, *, wait_until="domcontentloaded", timeout=None):
        assert wait_until == "domcontentloaded"
        self.events.append(("goto", url))
        if self.navigation_error:
            raise RuntimeError(SECRET)
        self.url = url

    def get_by_label(self, label, *, exact=True):
        assert exact
        return FakeLocator(self, "label", label)

    def get_by_role(self, role, *, name, exact=True):
        assert exact
        return FakeLocator(self, "role", (role, name))

    def get_by_text(self, text, *, exact=True):
        assert exact
        return FakeLocator(self, "text", text)

    def reload(self, *, wait_until="domcontentloaded"):
        assert wait_until == "domcontentloaded"
        self.events.append(("reload",))

    def locator(self, selector):
        assert selector == "input[type=password], input[type=email]"
        return FakeLocator(self, "mask", selector)

    def screenshot(self, *, path, full_page=True, mask):
        assert full_page
        self.events.append(("screenshot",))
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
        "goto",
        "fill",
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
    assert result.completed_checks == 0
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
        )
        for item in scenario.captures
    ]
    write_bundle(scenario, results, tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["comparison"]["compatible"] is compatible
