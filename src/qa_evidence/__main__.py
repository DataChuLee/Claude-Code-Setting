"""Command line capture, with optional Playwright dependency and no publishing."""

import argparse
import json
import re
from collections.abc import Collection
from datetime import datetime, timezone
from pathlib import Path

from .core import (
    LOOPBACK,
    Scenario,
    capture_page,
    parse_scenario,
    unavailable,
    write_bundle,
)


def run(
    scenario: Scenario, output: Path, allowed_hosts: Collection[str] = LOOPBACK
) -> int:
    output.mkdir(parents=True, exist_ok=False)
    results = []
    browser_failed = False
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            try:
                for capture in scenario.captures:
                    context = browser.new_context(
                        viewport={
                            "width": capture.viewport[0],
                            "height": capture.viewport[1],
                        }
                    )
                    try:
                        page = context.new_page()
                        page.set_default_timeout(scenario.timeout_ms)
                        page.set_default_navigation_timeout(scenario.timeout_ms)
                        results.append(
                            capture_page(
                                page,
                                capture,
                                output / f"{capture.phase}.png",
                                browser.version,
                                allowed_hosts,
                            )
                        )
                    finally:
                        context.close()
            finally:
                browser.close()
    except Exception:
        browser_failed = True
        for capture in scenario.captures[len(results) :]:
            results.append(unavailable(capture, "browser_unavailable"))
    write_bundle(scenario, results, output)
    return int(
        browser_failed
        or any(r.execution == "failed" or not r.screenshot for r in results)
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="지정한 브라우저 동작과 실제 화면을 로컬 증거 초안으로 저장합니다. 외부 게시 없음."
    )
    parser.add_argument("scenario", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("tmp/evidence")
        / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"),
    )
    parser.add_argument(
        "--allow-host",
        action="append",
        default=[],
        metavar="HOST",
        help="localhost 외에 열어도 되는 호스트 이름 (반복 가능, 포트 제외)",
    )
    args = parser.parse_args()
    for host in args.allow_host:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", host):
            parser.error("--allow-host에는 주소나 포트 없이 호스트 이름만 쓰세요")
    try:
        scenario = parse_scenario(json.loads(args.scenario.read_text(encoding="utf-8")))
        allowed = LOOPBACK | {host.lower() for host in args.allow_host}
        result = run(scenario, args.output, allowed)
    except (OSError, ValueError):
        print("설정 또는 새 출력 경로를 확인하세요. 기존 폴더는 덮어쓰지 않습니다.")
        return 2
    print(f"로컬 초안: {args.output.resolve()} (GitHub 미첨부)")
    if result:
        print(
            "실행 또는 촬영 실패가 있습니다. manifest.json을 확인하세요. 브라우저 시작 실패 시 qa 의존성과 Chromium 설치를 확인하세요. host_not_allowed면 승인된 서비스인지 확인한 뒤 --allow-host로 허용하세요."
        )
    return result


if __name__ == "__main__":
    raise SystemExit(main())
