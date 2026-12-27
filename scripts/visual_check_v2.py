#!/usr/bin/env python3
"""Real-browser checks for the v2 build: screenshots, overflow, console errors in the hero underline,
search, compare, saved slips, PNG export, legacy ?p= redirect, error/empty states.

Serves dist/ locally (no deployment needed) and writes screenshots + visual_report_v2.json to
screenshots_v2/.
"""
from __future__ import annotations

import functools
import http.server
import io
import json
import os
import socketserver
import threading
import time
from datetime import datetime
from pathlib import Path

# The sandbox ships Playwright's Chromium but not the system libraries in ld.so.cache.
for _lib in ("/workspace/work/_libs/usr/lib/x86_64-linux-gnu", "/workspace/.apt/root/usr/lib/x86_64-linux-gnu"):
    if Path(_lib).exists() and _lib not in os.environ.get("LD_LIBRARY_PATH", ""):
        os.environ["LD_LIBRARY_PATH"] = _lib + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else "")

from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SHOTS = ROOT / "screenshots_v2"
SHOTS.mkdir(parents=True, exist_ok=True)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server():
    handler = functools.partial(QuietHandler, directory=str(DIST))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{port}"


def wait_ready(pg):
    try:
        pg.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass
    try:
        pg.evaluate("() => (document.fonts && document.fonts.ready) ? document.fonts.ready.then(() => true) : true")
    except Exception:
        pass
    pg.wait_for_timeout(350)


def metrics(pg):
    return pg.evaluate("""() => {
      const de = document.documentElement;
      const over = Math.max(de.scrollWidth, document.body.scrollWidth) - window.innerWidth;
      const pen = document.querySelector('.hero-title .pen');
      let underline = null;
      if (pen) {
        const pr = pen.getBoundingClientRect();
        const cs = getComputedStyle(pen);
        let n = pen.nextSibling;
        while (n && n.nodeType === 1 && n.tagName === 'BR') n = n.nextSibling;
        while (n && n.nodeType === 3 && !n.textContent.trim()) n = n.nextSibling;
        if (n) {
          const rg = document.createRange();
          rg.selectNodeContents(n);
          const nr = rg.getBoundingClientRect();
          underline = { penBottom: Math.round(pr.bottom * 100) / 100, nextTop: Math.round(nr.top * 100) / 100,
                        gap: Math.round((nr.top - pr.bottom) * 100) / 100, fontSize: cs.fontSize,
                        borderBottom: cs.borderBottomWidth, paddingBottom: cs.paddingBottom };
        }
      }
      return { overflow: Math.round(over * 100) / 100, underline,
               h1: document.querySelector('h1') ? document.querySelector('h1').innerText : null,
               title: document.title, viewport: [window.innerWidth, window.innerHeight] };
    }""")


def underline_px(pg):
    """Pixel check of the hand-drawn rule under 'AI가 1등이라던': the blue rule must not touch
    the ink of the next headline line. Returns the vertical gap in CSS pixels and whether any
    dark glyph pixel falls inside the blue rule band."""
    box = pg.evaluate("""() => {
      const h1 = document.querySelector('.hero-title');
      const pen = document.querySelector('.hero-title .pen');
      if (!h1 || !pen) return null;
      const r = h1.getBoundingClientRect();
      return {x: r.left, y: r.top, width: r.width, height: r.height,
              penBottom: pen.getBoundingClientRect().bottom};
    }""")
    if not box:
        return None
    clip = {"x": max(0, box["x"] - 4), "y": max(0, box["y"] - 4), "width": box["width"] + 8, "height": box["height"] + 8}
    png = pg.screenshot(clip=clip)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    W, H = img.size
    px = img.load()
    blue_rows, dark_rows = [], []
    for y in range(H):
        nb = nd = 0
        for x in range(W):
            r, g, b = px[x, y]
            if b > r + 35 and b > g + 20 and b > 90:
                nb += 1
            if r < 70 and g < 70 and b < 70:
                nd += 1
        if nb > 20:
            blue_rows.append(y)
        if nd > 3:
            dark_rows.append(y)
    if not blue_rows:
        return {"gap": None, "error": "blue underline not found"}
    yb0, yb1 = min(blue_rows), max(blue_rows)
    below = [y for y in dark_rows if y > yb1]
    first_below = min(below) if below else None
    dark_in_band = [y for y in dark_rows if yb0 <= y <= yb1]
    return {
        "gap": (first_below - yb1 - 1) if first_below is not None else None,
        "blue_rows": [yb0, yb1], "first_dark_below": first_below,
        "dark_in_band_rows": len(dark_in_band),
    }


def main():
    httpd, base = start_server()
    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "base": base, "desktop": {}, "mobile": {},
        "console_errors": [], "page_errors": [], "interaction_errors": [], "issues": [],
    }

    def wire(pg, label):
        pg.on("console", lambda m: report["console_errors"].append(f"{label}: {m.text}") if m.type == "error" else None)
        pg.on("pageerror", lambda e: report["page_errors"].append(f"{label}: {e}"))

    def goto(pg, path):
        pg.goto(base + path, wait_until="domcontentloaded", timeout=30000)
        wait_ready(pg)

    def snap(pg, name, label, bucket, full_page=False):
        m = metrics(pg)
        pg.screenshot(path=str(SHOTS / name), full_page=full_page)
        report[bucket][label] = m
        if m["overflow"] > 0.5:
            report["issues"].append(f"{label}: horizontal overflow {m['overflow']}px")
        return m

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # ------------------------------------------------------------------ Desktop
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1, locale="ko-KR")
        pg = ctx.new_page()
        wire(pg, "desktop")

        # 1. Home above the fold
        goto(pg, "/")
        m = snap(pg, "01-home-desktop-1280.png", "home", "desktop")
        report["desktop"]["home"].update({
            "receipts": pg.locator(".audit-receipt").count(),
            "search_top": round(pg.locator("#auditSearch").bounding_box()["y"] + pg.locator("#auditSearch").bounding_box()["height"], 1),
            "first_receipt_top": round(pg.locator("#receipt-r1").bounding_box()["y"], 1),
            "hero_lede": pg.locator(".hero-lede").inner_text(),
            "quick_chips": pg.locator(".quick-chip").all_inner_texts(),
        })
        if m["underline"] is None:
            report["issues"].append("home: hero underline element not measured")
        ux = underline_px(pg)
        report["desktop"]["home"]["underline_px"] = ux
        report["desktop"]["home"]["underline_gap_px"] = ux.get("gap") if ux else None
        if not ux or ux.get("gap") is None or ux["gap"] < 0 or ux.get("dark_in_band_rows", 0) > 0:
            report["issues"].append(f"home: underline pixel gap issue {ux}")

        # receipts section in view
        pg.locator("#todayReceipts").scroll_into_view_if_needed()
        pg.wait_for_timeout(250)
        pg.screenshot(path=str(SHOTS / "11-home-receipts-desktop-1280.png"), full_page=False)
        report["desktop"]["home"]["receipt_texts"] = [pg.locator(f"#receipt-{r} .ar-gap-big").inner_text() for r in ("r1", "r2", "r3")]

        # 2. Search -> suggestion -> Enter -> compare
        goto(pg, "/")
        pg.fill("#auditSearch", "커피")
        pg.wait_for_timeout(300)
        sug = pg.locator("#auditSuggest .sg-name").all_inner_texts()
        report["desktop"]["search"] = {"suggestions": sug[:6]}
        pg.press("#auditSearch", "Enter")
        try:
            pg.wait_for_url("**/compare/#cat=products-food-coffee", timeout=8000)
            wait_ready(pg)
            report["desktop"]["search"].update({
                "url_after_enter": pg.url, "cp_title": pg.locator(".cp-title").inner_text(),
                "cp_audit": pg.locator(".cp-audit").inner_text().replace("\n", " "),
                "cp_next": pg.locator(".cp-next").inner_text().replace("\n", " "),
            })
            pg.locator('input[name="cpB-dyn"][value="2"]').check(force=True)
            pg.wait_for_timeout(250)
            report["desktop"]["search"]["after_pick_B3"] = pg.locator(".cp-col").nth(1).inner_text().replace("\n", " | ")
            if "커피" not in report["desktop"]["search"]["cp_title"]:
                report["issues"].append("search: compare panel didn't switch to 커피")
        except Exception as e:
            report["interaction_errors"].append(f"search enter: {e}")

        # 3. Compare invalid #cat=
        goto(pg, "/compare/#cat=__no_such_category__")
        report["desktop"]["compare_invalid"] = {
            "title": pg.locator(".compare-panel .empty-receipt .er-title").inner_text() if pg.locator(".compare-panel .empty-receipt .er-title").count() else None,
            "visible": pg.locator(".compare-panel .empty-receipt").first.is_visible() if pg.locator(".compare-panel .empty-receipt").count() else False,
        }
        if not report["desktop"]["compare_invalid"]["visible"]:
            report["issues"].append("compare: invalid #cat= empty state not shown")

        # 4. Home: empty search, bad ?c=, bad ?p=, legacy ?p= redirect
        goto(pg, "/")
        pg.fill("#auditSearch", "없는분야zzz")
        pg.wait_for_timeout(300)
        report["desktop"]["empty_search"] = {
            "visible": pg.locator("#searchEmpty").is_visible(),
            "title": pg.locator("#searchEmptyTitle").inner_text(),
            "msg": pg.locator("#auditSearchMsg").inner_text(),
        }
        if not report["desktop"]["empty_search"]["visible"]:
            report["issues"].append("home: empty search state not shown")

        goto(pg, "/?c=__nope__")
        report["desktop"]["bad_c"] = {"visible": pg.locator("#linkError").is_visible(), "title": pg.locator("#linkErrorTitle").inner_text()}
        if not report["desktop"]["bad_c"]["visible"]:
            report["issues"].append("home: bad ?c= link error not shown")

        goto(pg, "/?p=abc")
        report["desktop"]["bad_p"] = {"visible": pg.locator("#linkError").is_visible(), "title": pg.locator("#linkErrorTitle").inner_text()}
        if not report["desktop"]["bad_p"]["visible"]:
            report["issues"].append("home: bad ?p= link error not shown")

        goto(pg, "/?p=01210")
        try:
            pg.wait_for_url("**/quiz/?p=01210", timeout=8000)
            pg.wait_for_selector("#resultReceipt", timeout=8000)
            wait_ready(pg)
            report["desktop"]["legacy_p_redirect"] = {
                "url": pg.url, "rate": pg.locator(".total-rate").inner_text(),
                "lines": pg.locator(".result-line").count(), "stamp": pg.locator(".stamp-title").inner_text(),
            }
            if report["desktop"]["legacy_p_redirect"]["lines"] != 5:
                report["issues"].append("legacy ?p=: shared receipt lines != 5")
        except Exception as e:
            report["interaction_errors"].append(f"legacy ?p= redirect: {e}")

        # 5. Saved slip + PNG export + quick chip
        goto(pg, "/")
        save_btn = pg.locator("#receipt-r1 [data-save-key]")
        save_btn.click()
        pg.wait_for_timeout(250)
        report["desktop"]["save"] = {
            "cards": pg.locator("#savedList .saved-card").count(),
            "status": pg.locator("#saveStatus").inner_text(),
            "pressed": save_btn.get_attribute("aria-pressed"),
        }
        if report["desktop"]["save"]["cards"] != 1:
            report["issues"].append("home: saved slip not added")
        goto(pg, "/")
        report["desktop"]["save"]["cards_after_reload"] = pg.locator("#savedList .saved-card").count()
        if report["desktop"]["save"]["cards_after_reload"] != 1:
            report["issues"].append("home: saved slip didn't persist in localStorage")
        # remove again to leave clean state? keep one saved card for screenshot evidence
        try:
            with pg.expect_download(timeout=15000) as dl_info:
                pg.locator('#receipt-r1 [data-png-receipt="r1"]').click()
            dl = dl_info.value
            dl.save_as(str(SHOTS / "audit_receipt_r1.png"))
            report["desktop"]["png_export"] = {"filename": dl.suggested_filename, "bytes": (SHOTS / "audit_receipt_r1.png").stat().st_size}
        except Exception as e:
            report["interaction_errors"].append(f"home PNG export: {e}")
        pg.locator('[data-quick="close"]').click()
        pg.wait_for_timeout(350)
        report["desktop"]["quick_close"] = {"flash": pg.locator("#receipt-r2.is-flash").count(), "msg": pg.locator("#auditSearchMsg").inner_text()}

        # 6. /audit/
        goto(pg, "/audit/")
        snap(pg, "02-audit-desktop-1280.png", "audit", "desktop")
        pg.locator('[data-audit-filter="close"]').click()
        pg.wait_for_timeout(200)
        close_count = pg.locator("#auditCount").inner_text()
        close_visible = pg.locator("#auditAll tbody tr:not([hidden])").count()
        pg.fill("#auditSearch", "커피")
        pg.wait_for_timeout(200)
        close_q_visible = pg.locator("#auditAll tbody tr:not([hidden])").count()
        pg.fill("#auditSearch", "")
        pg.locator('[data-audit-filter="all"]').click()
        pg.locator('[data-audit-sort="gap-asc"]').click()
        pg.wait_for_timeout(250)
        first_asc = pg.locator("#auditAll tbody tr:not([hidden]) th a").first.inner_text()
        report["desktop"]["audit"].update({
            "count_close": close_count, "visible_close": close_visible, "visible_close_coffee": close_q_visible,
            "first_gap_asc": first_asc,
            "hist_bars": pg.locator(".hist-col").count(),
            "breaking_bad_rows": None,
        })
        if close_visible != 103:
            report["issues"].append(f"audit: close filter visible rows {close_visible} != 103")
        if first_asc != "커피":
            report["issues"].append(f"audit: gap-asc first row {first_asc} != 커피")

        # 7. /sources/
        goto(pg, "/sources/")
        snap(pg, "03-sources-desktop-1280.png", "sources", "desktop")
        report["desktop"]["sources"].update({
            "stats": pg.locator(".stat-ledger").inner_text().replace("\n", " ")[:260],
            "model_rows": pg.locator("#models tbody tr").count(),
            "brand_rows": pg.locator("#brands tbody tr").count(),
        })

        # 8. Category page
        goto(pg, "/c/products-food-coffee/")
        snap(pg, "04-category-desktop-1280.png", "category_coffee", "desktop")
        report["desktop"]["category_coffee"].update({
            "audit_gap": pg.locator(".audit-gap").inner_text().replace("\n", " "),
            "seal": pg.locator(".audit-block .seal").inner_text(),
            "next": pg.locator(".audit-next").inner_text().replace("\n", " "),
            "cp_verdict": pg.locator(".cp-result .cp-verdict").inner_text().replace("\n", " | "),
            "genrank_links": pg.locator('a[href*="genrank.com"]').count(),
        })
        pg.locator('input[name="cpB-static"][value="2"]').check(force=True)
        pg.wait_for_timeout(250)
        report["desktop"]["category_coffee"]["after_pick_B3"] = pg.locator(".cp-col").nth(1).inner_text().replace("\n", " | ")

        # 9. /compare/
        goto(pg, "/compare/")
        snap(pg, "05-compare-desktop-1280.png", "compare", "desktop")
        report["desktop"]["compare"].update({
            "initial_title": pg.locator(".cp-title").inner_text(),
            "initial_audit": pg.locator(".cp-audit").inner_text().replace("\n", " "),
            "next": pg.locator(".cp-next").inner_text().replace("\n", " "),
        })
        pg.fill("#catSearch", "호텔")
        pg.wait_for_timeout(300)
        pg.locator("#catResults .cat-result button").first.click()
        pg.wait_for_timeout(350)
        report["desktop"]["compare"].update({
            "after_search_title": pg.locator(".cp-title").inner_text(),
            "after_search_audit": pg.locator(".cp-audit").inner_text().replace("\n", " "),
            "after_search_next": pg.locator(".cp-next").inner_text().replace("\n", " "),
        })

        # 10. /brands/, entity, quiz, 404
        goto(pg, "/brands/")
        snap(pg, "08-brands-desktop-1280.png", "brands", "desktop")
        report["desktop"]["brands"].update({"rows": pg.locator("table tbody tr").count(),
                                            "penetration_cards": pg.locator(".penetration-card").count()})

        goto(pg, "/e/" + "%EC%BF%A0%ED%8C%A1" + "/")
        snap(pg, "09-entity-desktop-1280.png", "entity_coupang", "desktop")
        report["desktop"]["entity_coupang"].update({
            "tiles": pg.locator(".audit-tile").count(),
            "summary": pg.locator(".audit-summary").inner_text().replace("\n", " ")[:220],
        })

        goto(pg, "/quiz/")
        snap(pg, "10-quiz-desktop-1280.png", "quiz", "desktop")
        uxq = underline_px(pg)
        report["desktop"]["quiz"]["underline_px"] = uxq
        if not uxq or uxq.get("gap") is None or uxq["gap"] < 0 or uxq.get("dark_in_band_rows", 0) > 0:
            report["issues"].append(f"quiz: underline pixel gap issue {uxq}")
        report["desktop"]["quiz"].update({"choices": pg.locator(".choice-btn").count(), "round_prompt": pg.locator("#roundPrompt").inner_text()})
        try:
            for i in range(5):
                pg.locator(".choice-btn").first.click()
                pg.wait_for_timeout(420)
            pg.wait_for_selector("#resultReceipt", timeout=8000)
            report["desktop"]["quiz"]["result_rate"] = pg.locator(".total-rate").inner_text()
            report["desktop"]["quiz"]["result_lines"] = pg.locator(".result-line").count()
        except Exception as e:
            report["interaction_errors"].append(f"quiz 5 rounds: {e}")
        goto(pg, "/quiz/?p=99999")
        report["desktop"]["quiz_invalid_p"] = {
            "visible": pg.locator("#quizLinkError").is_visible(),
            "body": pg.locator("#quizLinkErrorBody").inner_text(),
            "choices": pg.locator(".choice-btn").count(),
        }
        if not report["desktop"]["quiz_invalid_p"]["visible"]:
            report["issues"].append("quiz: invalid ?p= warning not shown")

        goto(pg, "/404.html")
        report["desktop"]["404"] = {"h1": pg.locator("h1").inner_text()}
        ctx.close()

        # ------------------------------------------------------------------ Mobile
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True, has_touch=True, locale="ko-KR")
        mp = mctx.new_page()
        wire(mp, "mobile")

        goto(mp, "/")
        snap(mp, "06-home-mobile-390.png", "home", "mobile")
        report["mobile"]["home"]["receipts"] = mp.locator(".audit-receipt").count()
        uxm = underline_px(mp)
        report["mobile"]["home"]["underline_px"] = uxm
        report["mobile"]["home"]["underline_gap_px"] = uxm.get("gap") if uxm else None
        if not uxm or uxm.get("gap") is None or uxm["gap"] < 0 or uxm.get("dark_in_band_rows", 0) > 0:
            report["issues"].append(f"mobile home: underline pixel gap issue {uxm}")
        mp.locator("#receipt-r1").scroll_into_view_if_needed()
        mp.wait_for_timeout(250)
        mp.screenshot(path=str(SHOTS / "12-home-receipts-mobile-390.png"), full_page=False)
        # search dropdown doesn't overflow on mobile
        mp.evaluate("window.scrollTo(0, 0)")
        mp.fill("#auditSearch", "커피")
        mp.wait_for_timeout(300)
        report["mobile"]["search"] = {
            "suggestions": mp.locator("#auditSuggest .sg-name").all_inner_texts()[:5],
            "overflow_after_open": mp.evaluate("Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth"),
        }
        if report["mobile"]["search"]["overflow_after_open"] > 0.5:
            report["issues"].append("mobile: search suggestions overflow")

        goto(mp, "/audit/")
        snap(mp, "07-audit-mobile-390.png", "audit", "mobile")
        report["mobile"]["audit"]["hist_bars"] = mp.locator(".hist-col").count()

        goto(mp, "/sources/")
        snap(mp, "13-sources-mobile-390.png", "sources", "mobile")

        goto(mp, "/c/products-food-coffee/")
        snap(mp, "14-category-mobile-390.png", "category_coffee", "mobile")

        goto(mp, "/compare/")
        snap(mp, "15-compare-mobile-390.png", "compare", "mobile")

        goto(mp, "/brands/")
        snap(mp, "16-brands-mobile-390.png", "brands", "mobile")

        goto(mp, "/e/" + "%EC%BF%A0%ED%8C%A1" + "/")
        snap(mp, "17-entity-mobile-390.png", "entity_coupang", "mobile")

        goto(mp, "/quiz/")
        snap(mp, "18-quiz-mobile-390.png", "quiz", "mobile")
        mctx.close()
        browser.close()

    httpd.shutdown()

    # ---------------- verdict ----------------
    report["console_error_count"] = len(report["console_errors"])
    report["page_error_count"] = len(report["page_errors"])
    if report["console_errors"]:
        report["issues"].append(f"console errors: {report['console_errors'][:5]}")
    if report["page_errors"]:
        report["issues"].append(f"page errors: {report['page_errors'][:5]}")
    if report["interaction_errors"]:
        report["issues"].append(f"interaction errors: {report['interaction_errors'][:5]}")

    report["passed"] = len(report["issues"]) == 0
    (SHOTS / "visual_report_v2.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "passed": report["passed"],
        "console_errors": report["console_error_count"],
        "page_errors": report["page_error_count"],
        "interaction_errors": report["interaction_errors"],
        "issues": report["issues"],
        "desktop_overflow": {k: v.get("overflow") for k, v in report["desktop"].items() if isinstance(v, dict)},
        "mobile_overflow": {k: v.get("overflow") for k, v in report["mobile"].items() if isinstance(v, dict)},
        "underline_gap_desktop": report["desktop"].get("home", {}).get("underline_gap_px"),
        "underline_gap_mobile": report["mobile"].get("home", {}).get("underline_gap_px"),
        "underline_gap_quiz": report["desktop"].get("quiz", {}).get("underline_px"),
        "search": report["desktop"].get("search"),
        "save": report["desktop"].get("save"),
        "png_export": report["desktop"].get("png_export"),
        "legacy_p_redirect": report["desktop"].get("legacy_p_redirect"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
