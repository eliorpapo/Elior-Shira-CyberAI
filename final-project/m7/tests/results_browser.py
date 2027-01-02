"""Verify rendered results in a real browser against the independent CSV ledger."""

import argparse
import csv
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with (ROOT / "evidence" / "measures" / "metrics.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with sync_playwright() as p:
        b = p.chromium.launch(
            executable_path=args.chromium, args=["--disable-gpu", "--disable-dev-shm-usage"]
        )
        pg = b.new_page(viewport={"width": 1340, "height": 1050})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto((ROOT / "M6-Results.html").as_uri())
        print("Chromium", b.version)
        if args.screenshots:
            args.screenshots.mkdir(exist_ok=True, parents=True)
            pg.screenshot(path=str(args.screenshots / "explorer.png"), full_page=True)
        for r in rows:
            if r["method"] == "m5":
                continue
            pg.locator(f'button[data-k="{r["arm"]}"]').click()
            pg.select_option("#method", r["method"])
            got = [int(x.replace(",", "")) for x in pg.locator("#matrix td").all_text_contents()]
            if got != [int(r[k]) for k in ("tp", "fn", "fp", "tn")]:
                raise AssertionError(got)
            if pg.locator("#breakdown .item").count() != 8:
                raise AssertionError("Missing groups")
            ok = all(r[k] == "True" for k in ["meets_fpr_target", "meets_recall_target"])
            if (pg.locator("#goal").inner_text() == "Both goals met") != ok:
                raise AssertionError("Incorrect goal label")
            print("PASS ", r["arm"], r["method"], "matrix, goal and eight scenario rows")
        for width in (390, 768, 1200, 1460):
            pg.set_viewport_size({"width": width, "height": 900})
            if not pg.evaluate("document.documentElement.scrollWidth<=innerWidth"):
                raise AssertionError(f"Overflow at {width}")
            print("PASS  No page overflow at", width)
        if errors:
            raise AssertionError(errors)
        b.close()


if __name__ == "__main__":
    main()
