#!/usr/bin/env python3
"""Real-browser visual and interaction checks against the deployed GitHub Pages site."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "https://atoz3190-collab.github.io/buy-or-skip-receipt"
ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)


def wait_fonts(page):
    page.wait_for_load_state("networkidle")
    page.evaluate("() => document.fonts && document.fonts.ready")
    page.wait_for_timeout(400)


def main():
    report = {}
    console_errors = []
    page_errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 960}, device_scale_factor=1, locale="ko-KR")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        # 1. Desktop first screen
        page.goto(BASE + "/", wait_until="networkidle")
        wait_fonts(page)
        page.screenshot(path=str(SHOTS / "01-home-desktop-1280.png"), full_page=False)
        report["home_title"] = page.title()
        report["home_h1"] = page.locator("h1").first.inner_text()
        report["home_overflow"] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        report["round1_prompt"] = page.locator("#roundPrompt").inner_text()
        report["choice_count"] = page.locator(".choice-btn").count()

        # 2. Five-round duel: pick choices index pattern 0,0,2,1,1
        picks = [0, 0, 2, 1, 1]
        for i, idx in enumerate(picks):
            page.locator(".choice-btn").nth(idx).click()
            page.wait_for_timeout(520 if i < 4 else 350)
        page.wait_for_selector("#resultReceipt", timeout=8000)
        page.wait_for_timeout(2900)  # let the thermal print animation finish
        report["result_headline"] = page.locator(".total-rate").inner_text()
        report["result_stamp"] = page.locator(".stamp-title").inner_text()
        report["result_lines"] = page.locator(".result-line").count()
        report["result_url"] = page.url
        report["result_matches"] = page.locator(".badge.hit").count()
        page.set_viewport_size({"width": 1280, "height": 1520})
        page.wait_for_timeout(250)
        page.screenshot(path=str(SHOTS / "02-result-receipt-1280.png"), full_page=False)
        page.set_viewport_size({"width": 1280, "height": 960})

        # 2b. Save PNG via download button
        try:
            with page.expect_download(timeout=15000) as dl_info:
                page.locator("#savePng").click()
            dl = dl_info.value
            dl.save_as(str(SHOTS / "result-export.png"))
            report["png_download"] = {"name": dl.suggested_filename, "bytes": (SHOTS / "result-export.png").stat().st_size}
            page.wait_for_timeout(300)
            report["png_status"] = page.locator("#copyStatus").inner_text()
        except Exception as e:
            report["png_download_error"] = str(e)

        # 2c. Copy link and reload shared URL
        try:
            page.locator("#copyLink").click()
            page.wait_for_timeout(500)
            report["copy_status"] = page.locator("#copyStatus").inner_text()
        except Exception as e:
            report["copy_error"] = str(e)
        shared_url = page.url
        page2 = ctx.new_page()
        page2.goto(shared_url, wait_until="networkidle")
        wait_fonts(page2)
        report["shared_reload_rate"] = page2.locator(".total-rate").inner_text() if page2.locator("#resultReceipt").count() else None
        report["shared_reload_lines"] = page2.locator(".result-line").count()
        page2.close()

        # 3. Category page desktop
        page.goto(BASE + "/c/products-food-coffee/", wait_until="networkidle")
        wait_fonts(page)
        report["cat_title"] = page.title()
        report["cat_h1"] = page.locator("h1").inner_text()
        report["cat_rank_rows"] = page.locator(".rank-row").count()
        report["cat_overflow"] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        report["cat_compare_verdict"] = page.locator(".cp-verdict").inner_text()
        # click B of the third candidate (index 2) on the right column
        page.locator('input[name="cpB-static"][value="2"]').check(force=True)
        page.wait_for_timeout(250)
        report["cat_compare_changed"] = page.locator(".cp-col").nth(1).inner_text().replace("\n", " | ")
        page.set_viewport_size({"width": 1280, "height": 1120})
        page.wait_for_timeout(250)
        page.screenshot(path=str(SHOTS / "04-category-desktop-1280.png"), full_page=False)
        page.set_viewport_size({"width": 1280, "height": 960})

        # 4. Compare index search + candidate change
        page.goto(BASE + "/compare/", wait_until="networkidle")
        wait_fonts(page)
        report["compare_title"] = page.title()
        report["compare_initial_active"] = page.locator(".cat-result.is-active .cr-name").inner_text()
        page.fill("#catSearch", "호텔")
        page.wait_for_timeout(350)
        report["compare_search_names"] = page.locator(".cat-result .cr-name").all_inner_texts()[:6]
        page.locator(".cat-result button").first.click()
        page.wait_for_timeout(400)
        report["compare_after_click_cat"] = page.locator(".cp-cat").inner_text()
        report["compare_after_click_verdict"] = page.locator(".cp-verdict").inner_text().replace("\n", " | ")
        page.locator('input[name="cpA-dyn"][value="2"]').check(force=True)
        page.wait_for_timeout(250)
        report["compare_after_switch"] = page.locator(".cp-col").first.inner_text().replace("\n", " | ")
        report["compare_overflow"] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        page.set_viewport_size({"width": 1280, "height": 1120})
        page.wait_for_timeout(250)
        page.screenshot(path=str(SHOTS / "05-compare-desktop-1280.png"), full_page=False)
        page.set_viewport_size({"width": 1280, "height": 960})

        # 5. Entity page
        page.goto(BASE + "/e/" + "%EC%8A%A4%ED%83%80%EB%B2%85%EC%8A%A4" + "/", wait_until="networkidle")
        wait_fonts(page)
        report["entity_title"] = page.title()
        report["entity_h1"] = page.locator("h1").inner_text()
        report["entity_sections"] = page.locator(".entity-block").count()
        report["entity_overflow"] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        page.screenshot(path=str(SHOTS / "06-entity-desktop-1280.png"), full_page=False)

        # 6. About
        page.goto(BASE + "/about/", wait_until="networkidle")
        wait_fonts(page)
        report["about_h1"] = page.locator("h1").inner_text()
        report["about_overflow"] = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

        # 7. Mobile 390px — fresh context
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True, has_touch=True, locale="ko-KR")
        mp = mctx.new_page()
        mp.on("console", lambda m: console_errors.append("mobile: " + m.text) if m.type == "error" else None)
        mp.on("pageerror", lambda e: page_errors.append("mobile: " + str(e)))
        mp.goto(BASE + "/", wait_until="networkidle")
        wait_fonts(mp)
        report["mobile_home_overflow"] = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        report["mobile_home_title_size"] = mp.evaluate("getComputedStyle(document.querySelector('.hero-title')).fontSize")
        mp.screenshot(path=str(SHOTS / "03-mobile-390.png"), full_page=False)
        # mobile result via share URL
        mp.goto(shared_url, wait_until="networkidle")
        wait_fonts(mp)
        mp.wait_for_timeout(500)
        report["mobile_result_overflow"] = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        mp.screenshot(path=str(SHOTS / "07-mobile-result-390.png"), full_page=False)
        # mobile compare page & category
        mp.goto(BASE + "/c/products-food-coffee/", wait_until="networkidle")
        wait_fonts(mp)
        report["mobile_cat_overflow"] = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        mp.screenshot(path=str(SHOTS / "08-mobile-category-390.png"), full_page=False)
        mp.goto(BASE + "/compare/", wait_until="networkidle")
        wait_fonts(mp)
        report["mobile_compare_overflow"] = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        mctx.close()

        report["console_errors"] = console_errors
        report["page_errors"] = page_errors
        browser.close()

    (ROOT / "screenshots" / "visual_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
