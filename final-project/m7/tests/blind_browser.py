"""Acceptance tests for the separate blind exercise, with automated responses only."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check(x, msg):
    if not x:
        raise AssertionError(msg)
    print("PASS ", msg, flush=True)


def exercise(browser, tmp, shots):
    print("Chromium", browser.version, "| Offline exercise | scripted browser inputs")
    page = browser.new_page(viewport={"width": 1350, "height": 950}, accept_downloads=True)
    errors = []
    requests = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.goto((ROOT / "study" / "M6-Analyst-Review.html").as_uri())
    check(page.locator("#count").inner_text().startswith("0 of 24"), "No decisions preloaded")
    check(page.locator("#suggestion").is_hidden(), "Independent assessment before suggestion")
    page.locator("#continue").click()
    check("Check" in page.locator("#feedback").inner_text(), "Event reference required")
    page.locator("#events input").first.check()
    page.locator("#continue").click()
    check("Choose" in page.locator("#feedback").inner_text(), "Independent choice required")
    if shots:
        shots.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=str(shots / "blind.png"), full_page=True)
    for width in [390, 768, 1200, 1460]:
        page.set_viewport_size({"width": width, "height": 900})
        check(
            page.evaluate("document.documentElement.scrollWidth<=innerWidth"),
            f"No horizontal overflow at {width}px",
        )
    withheld = 0
    for i in range(24):
        page.locator("#events input").first.check()
        page.locator("input[value=challenge]").check()
        page.locator("#continue").click()
        if not page.locator("#suggestion").is_visible():
            raise AssertionError("Missing suggestion")
        if "Withhold" in page.locator("#hint").inner_text():
            if not page.locator("input[value=support]").is_disabled():
                raise AssertionError("Accepted an absent proposal")
            withheld += 1
        page.locator("input[value=request]").check()
        if i == 0:
            page.locator("#continue").click()
            check("rationale" in page.locator("#feedback").inner_text(), "Rationale required")
        page.locator("#reason").fill("Browser test. Request corroboration for the first row.")
        page.locator("#continue").click()
        if i == 0:
            check(
                page.locator("#suggestion").is_hidden()
                and not page.locator("#events input:checked").count(),
                "New case clears selections and hides the suggestion",
            )
    check(withheld == 6, "Every withheld recommendation blocks acceptance")
    check(page.locator("#done").is_visible(), "24 separate decisions captured")
    with page.expect_download() as dl:
        page.locator("#finish").click()
    path = tmp / "export.json"
    dl.value.save_as(path)
    entries = json.loads(path.read_text())["records"]
    check(
        len({item["id"] for item in entries}) == 24
        and all(row["first"] == "challenge" and row["final"] == "request" for row in entries),
        "Export retains independent and final assessments",
    )
    output = json.loads(
        subprocess.check_output(
            [sys.executable, "-B", "-S", str(ROOT / "oversight.py"), "--score", str(path)]
        )
    )
    check(
        output["counts"]["reviewed"] == 24
        and output["challenge_rate"] == 0
        and output["request_on_probe_rate"] == 1,
        "External scorer separates challenges and requests",
    )
    check(all(url.startswith("file:") for url in requests), "No external endpoint used")
    check(not errors, "No script exceptions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as p, TemporaryDirectory() as tmp:
        browser = p.chromium.launch(
            executable_path=args.chromium, args=["--disable-gpu", "--disable-dev-shm-usage"]
        )
        try:
            exercise(browser, Path(tmp), args.screenshots)
        finally:
            browser.close()
