"""Optional browser acceptance test. Requires Playwright and a Chromium installation."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def require(check, description):
    if not check:
        raise RuntimeError(description)
    print("PASS ", description)


def launch(db):
    server = subprocess.Popen(
        [sys.executable, "-B", "-S", str(ROOT / "run.py"), "serve", "--port", "0", "--db", str(db)],
        stdout=subprocess.PIPE,
        text=True,
    )
    for line in server.stdout:
        if "Review at " in line:
            return server, line.split()[2]
    raise RuntimeError("The local review server did not start")


def select(t, idx):
    t.locator("button.case").nth(idx).click()
    t.evaluate("window.scrollTo(0,0)")


def fill(t, decision, reason):
    t.locator("#analyst").fill("Browser test")
    t.locator("#action").select_option(decision)
    t.locator("#reason").fill(reason)


def submit(t, expected):
    with t.expect_response("**/decision") as resp:
        t.locator("button.submit").click()
    if resp.value.status != expected:
        raise AssertionError(resp.value.text())
    t.wait_for_function("() => document.getElementById('feedback').textContent !== 'Saving…'")


def exercise(browser, tmp, shots):
    print("Chromium", browser.version, "| Playwright", version("playwright"))
    db = tmp / "live.sqlite"
    server, url = launch(db)
    errors = []

    def tab():
        page = browser.new_page(viewport={"width": 1460, "height": 1020}, accept_downloads=True)
        page.set_default_timeout(4500)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        return page

    def snap(t, name):
        if shots:
            shots.mkdir(exist_ok=True, parents=True)
            t.screenshot(path=str(shots / (name + ".png")), full_page=True)

    try:
        t = tab()
        old = tab()
        require(
            t.locator("button.case").count() == 5 and "0 actions" in t.locator("#paging").inner_text(),
            "Fresh live review has five cases and no scripted records",
        )
        require(
            t.locator("#action option[value=accept]").evaluate("el => el.disabled"),
            "An abstention cannot be accepted",
        )
        t.locator("#jump").click()
        require(
            "0000121" in t.locator("tr.cited:focus").inner_text(),
            "Citation control locates the missing reason",
        )
        t.locator("tr.cited input").check()
        msg = "Please retrieve the missing reason for e20270103-0000121 from the source."
        fill(t, "request_evidence", msg)
        submit(t, 201)
        require("Saved revision 1" in t.locator("#feedback").inner_text(), "Evidence request persisted")
        old.locator("tr.cited input").check()
        fill(old, "reject", "A second reviewer is working from a stale page.")
        submit(old, 409)
        require(
            "newer decision" in old.locator("#feedback").inner_text(),
            "Concurrent stale decision returns 409",
        )
        old.close()
        select(t, 1)
        fill(t, "accept", "All six cited failures span three accounts and support review.")
        t.locator("tr.cited input").first.check()
        submit(t, 400)
        require("all cited" in t.locator("#feedback").inner_text(), "Incomplete evidence check rejected")
        for box in t.locator("tr.cited input").all():
            box.check()
        t.evaluate("window.scrollTo(0,0)")
        snap(t, "live")
        submit(t, 201)
        select(t, 2)
        fill(t, "reject", "Three failures on a single account also fit a legitimate retry.")
        for box in t.locator("tr.cited input").all():
            box.check()
        submit(t, 201)
        t.reload()
        require(
            "3 actions" in t.locator("#paging").inner_text()
            and msg in t.locator("#review").inner_text(),
            "All three paths survive a browser reload",
        )
        t.locator("#lane").select_option("awaiting_evidence")
        require(t.locator("button.case").count() == 1, "Pending evidence remains visible")
        t.locator("#lane").select_option("all")
        t.locator("#search").fill("0000928")
        require(
            t.locator("button.case").count() == 1 and "00074" in t.locator("button.case").inner_text(),
            "Search retrieves a case by event ID",
        )
        t.locator("tr.cited input").first.check()
        fill(t, "request_evidence", "Request adjacent sign-ins before attributing a technique.")
        submit(t, 201)
        require(t.locator(".decision").count() == 2, "A revision retains the original rejection")
        with t.expect_download() as dl:
            t.locator("#download").click()
        history = json.loads(Path(dl.value.path()).read_text())["history"]
        require(
            len(history) == 4
            and history[-1]["previous"] == history[2]["record_sha256"]
            and all(not r["scripted"] and r["case"]["events"] for r in history),
            "JSON export contains four linked live records with evidence snapshots",
        )
        select(t, 3)
        require(
            t.locator("#action option").all_text_contents() == ["Escalate for review"],
            "Count-only case has no direct disposition",
        )
        t.locator("tr.cited input").first.check()
        fill(t, "escalate", "This particular service fault requires manual correlation.")
        submit(t, 201)
        require(
            "Human review required" in t.locator("#review .pill").inner_text()
            and "Monitoring only" in t.locator("#review .note").inner_text(),
            "Escalation retains initial route and opens a task",
        )
        require(
            t.locator("#action option[value=accept]").evaluate("el => el.disabled"),
            "Escalating cannot create an ATT&CK proposal",
        )
        t.locator("tr.cited input").last.check()
        fill(t, "request_evidence", "Ask the service owner to check the recorded outage.")
        submit(t, 201)
        require(
            t.locator(".decision").count() == 2
            and "Awaiting evidence" in t.locator("#review .pill").inner_text(),
            "Escalated task accepts a separate evidence request",
        )
        t.locator(".metric.monitor_only").click()
        require(
            t.locator("button.case").count() == 1 and "service-b" in t.locator("#review").inner_text(),
            "Untouched monitoring case stays visible without a decision",
        )
        t.locator(".metric.quiet").click()
        require(
            t.locator("button.case").count() == 6 and t.locator("#form").count() == 0,
            "No alert means no disposition controls",
        )
        t.close()
        server.terminate()
        server.wait(timeout=6)
        server, url = launch(db)
        t = tab()
        select(t, 2)
        require(t.locator(".decision").count() == 2, "Saved reviews survive a process restart")
        select(t, 3)
        require(
            t.locator(".decision").count() == 2
            and "Awaiting evidence" in t.locator("#review .pill").inner_text(),
            "Escalated task survives restart",
        )
        t.goto((ROOT / "evidence/demo/review.html").as_uri())
        require(
            t.locator("#form").count() == 0 and "Scripted" in t.locator("#mode").inner_text(),
            "Standalone replay is read-only and marked scripted",
        )
        snap(t, "overview")
        for i, status in enumerate(
            ["Resolved", "Resolved", "Awaiting evidence", "Human review required", "Resolved"], 1
        ):
            t.locator("#next").click()
            require(
                t.locator("#review .pill").inner_text() == status, f"Replay action {i} shows {status}"
            )
            if i == 4:
                snap(t, "escalated")
                require(
                    "service-b" in t.locator("#review").inner_text()
                    and t.locator(".decision").count() == 1,
                    "Escalation is a separate replay step",
                )
        require(
            "1 open" in t.locator("#paging").inner_text(),
            "Replay preserves the outstanding evidence request",
        )
        t.locator("#prev").click()
        with t.expect_download() as dl:
            t.locator("#download").click()
        data = json.loads(Path(dl.value.path()).read_text())
        require(
            data["mode"] == "scripted"
            and "token" not in data
            and len(data["history"]) == 4
            and all(h["scripted"] for h in data["history"]),
            "Export at step four contains just that prefix and no session token",
        )
        t.locator("#next").click()
        t.locator("#next").click()
        require(
            "0 actions" in t.locator("#paging").inner_text(), "Restart clears only the replay cursor"
        )
        t.locator("#next").click()
        t.locator("#next").click()
        select(t, 2)
        snap(t, "challenge")
        select(t, 0)
        snap(t, "gap")
        for width in [320, 390, 768, 1200, 1460]:
            t.set_viewport_size({"width": width, "height": 860})
            require(
                t.evaluate("document.documentElement.scrollWidth<=innerWidth"),
                f"No page overflow at {width}px",
            )
        require(not errors, f"No JavaScript exceptions ({len(errors)})")
    finally:
        server.terminate()
        server.wait(timeout=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Optional Chromium executable path")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=args.chromium, args=["--disable-gpu", "--disable-dev-shm-usage"]
        )
        try:
            exercise(browser, Path(tmp), args.screenshots)
        finally:
            browser.close()
