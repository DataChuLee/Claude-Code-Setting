"""CLI failures must preserve truthful evidence without requiring a browser."""

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from qa_evidence.__main__ import main, run
from qa_evidence.core import parse_scenario


def test_missing_optional_browser_dependency_produces_failure_record(
    monkeypatch, tmp_path
):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    scenario = parse_scenario(
        {
            "title": "Fixture",
            "version": "test",
            "captures": [
                {
                    "phase": "error",
                    "url": "http://localhost:9999",
                    "description": "test",
                }
            ],
        }
    )
    output = tmp_path / "evidence"
    assert run(scenario, output) == 1
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["results"][0]["error_kind"] == "browser_unavailable"
    assert manifest["results"][0]["screenshot"] is None
    assert manifest["publication"] == "not_uploaded"


def test_invalid_configuration_does_not_create_success_output(monkeypatch, tmp_path):
    config = tmp_path / "invalid.json"
    config.write_text('{"title":"private-configuration"}', encoding="utf-8")
    output = tmp_path / "evidence"
    monkeypatch.setattr(
        sys, "argv", ["qa_evidence", str(config), "--output", str(output)]
    )
    assert main() == 2
    assert not output.exists()


@pytest.mark.parametrize(
    "url, options, allowed",
    [
        ("https://example.test/", [], False),
        ("https://example.test/", ["--allow-host", "other.test"], False),
        (
            "https://example.test/",
            ["--allow-host", "EXAMPLE.test", "--allow-host", "other.test"],
            True,
        ),
        ("http://localhost:9999/", ["--allow-host", "example.test"], True),
    ],
)
def test_allow_host_option_controls_which_address_is_opened(
    monkeypatch, tmp_path, url, options, allowed
):
    playwright = MagicMock()
    browser = playwright.sync_playwright().__enter__().chromium.launch()
    browser.version = "fake"
    page = browser.new_context().new_page()
    page.url = url
    page.goto.return_value = None
    page.screenshot.side_effect = lambda **options: Path(options["path"]).write_bytes(
        b"\x89PNG\r\n\x1a\n"
    )
    monkeypatch.setitem(sys.modules, "playwright.sync_api", playwright)
    config, output = tmp_path / "scenario.json", tmp_path / "evidence"
    config.write_text(
        json.dumps(
            {
                "title": "Fixture",
                "version": "test",
                "captures": [{"phase": "error", "url": url, "description": "test"}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys, "argv", ["qa_evidence", str(config), "--output", str(output), *options]
    )
    assert main() == (0 if allowed else 1)
    assert page.goto.called is allowed
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    expected = None if allowed else "host_not_allowed"
    assert manifest["results"][0]["error_kind"] == expected


@pytest.mark.parametrize("host", ["https://staging.test", "staging.test:8080", ""])
def test_allow_host_with_scheme_or_port_is_rejected(monkeypatch, tmp_path, host):
    argv = ["qa_evidence", str(tmp_path / "unused.json"), "--allow-host", host]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as stopped:
        main()
    assert stopped.value.code == 2
