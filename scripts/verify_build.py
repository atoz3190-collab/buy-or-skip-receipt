#!/usr/bin/env python3
"""Verify the built 《살까 말까 영수증》 v2 site against the snapshot and audit metrics.

Run after scripts/analyze_insights.py and scripts/build_site.py:
    python3 scripts/verify_build.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SNAPSHOT = ROOT / "data" / "genrank_snapshot.json"
METRICS = ROOT / "data" / "audit_metrics.json"
SITE_URL = "https://atoz3190-collab.github.io/buy-or-skip-receipt"

sys.path.insert(0, str(ROOT / "scripts"))
from privacy_filter import BLOCKED, AI_CLICHE  # noqa: E402

FAILS: list[str] = []
PASSES = 0


def check(cond: bool, msg: str):
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append(msg)


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def parse_attr(tag: str, name: str) -> str | None:
    m = re.search(rf'{name}\s*=\s*"([^"]*)"', tag, re.I) or re.search(rf"{name}\s*=\s*'([^']*)'", tag, re.I)
    return m.group(1) if m else None


EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u2B00-\u2BFF]")


def main():
    for p in (DIST / "index.html", DIST / "audit/index.html", DIST / "sources/index.html", DIST / "brands/index.html",
              DIST / "compare/index.html", DIST / "quiz/index.html", DIST / "about/index.html", DIST / "404.html",
              DIST / "sitemap.xml", DIST / "robots.txt", DIST / ".nojekyll",
              DIST / "assets/style.css", DIST / "assets/home.js", DIST / "assets/audit.js", DIST / "assets/compare.js",
              DIST / "assets/app.js", DIST / "assets/data.js", DIST / "assets/audit-data.js", DIST / "assets/favicon.svg",
              DIST / "assets/og/home.png", DIST / "assets/og/audit.png", DIST / "assets/og/sources.png",
              DIST / "assets/og/brands.png", DIST / "assets/og/compare.png", DIST / "assets/og/quiz.png",
              DIST / "assets/og/about.png"):
        check(p.exists() and (p.stat().st_size > 0 or p.name == ".nojekyll"), f"missing or empty: {p.relative_to(ROOT)}")

    snap = json.loads(read(SNAPSHOT))
    met = json.loads(read(METRICS))
    counts = met["counts"]
    week = snap["meta"]["week_label"]

    # ---------- data integrity: recompute from snapshot ----------
    check(met["meta"]["week_label"] == week == "2026-53", "measurement week mismatch")
    check(counts["raw_categories"] == len(snap["categories"]["categories"]) == 622, "raw category count")
    check(counts["safe_categories"] == len(met["categories"]) == 621, "safe category count")
    check(counts["entities"] == len(met["brands"]) == 30, "brand count")
    check(counts["safe_gap_ready"] == sum(1 for c in met["categories"] if c["gap_ready"]) == 559, "gap_ready count")
    check(counts["safe_ranked"] == sum(1 for c in met["categories"] if c["ranking"]) == 560, "ranked count")

    raw_by_key = {c["key"]: c for c in snap["categories"]["categories"]}
    bad_gap = 0
    bad_verdict = 0
    for c in met["categories"]:
        if not c["gap_ready"]:
            continue
        raw = raw_by_key[c["key"]]
        lead = raw["leaders"]
        s1, s2 = float(lead[0]["score"]), float(lead[1]["score"])
        gp = round((s1 - s2) / s1 * 100.0, 2)
        if abs(gp - c["gap_pct"]) > 0.011 or abs(round(s1 - s2, 2) - c["gap_points"]) > 0.011:
            bad_gap += 1
        expect = "concentration" if gp >= 40 else ("advantage" if gp >= 20 else ("contest" if gp >= 5 else "close"))
        if expect != c["verdict"]:
            bad_verdict += 1
    check(bad_gap == 0, f"gap recomputation mismatches: {bad_gap}")
    check(bad_verdict == 0, f"verdict label mismatches: {bad_verdict}")
    check(sum(v["count"] for v in met["verdicts"]) == counts["safe_gap_ready"], "verdict counts sum")
    check(sum(h["count"] for h in met["gap_summary"]["histogram"]) == counts["safe_gap_ready"], "histogram sum")

    src = snap["sources"]
    doms = src["domains"]
    top50 = sum(int(d["responses"]) for d in doms)
    all_total = sum(int(x["responses"]) for t in src["types"] for x in t["by_model"])
    s = met["sources"]
    check(top50 == s["top50_total_responses"], "top50 total mismatch")
    check(all_total == s["all_citations_total"], "all citations total mismatch")
    check(abs(round(top50 / all_total * 100, 2) - s["top50_coverage_pct"]) <= 0.01, "coverage pct mismatch")
    check(abs(round(int(doms[0]["responses"]) / top50 * 100, 2) - s["top1_share_pct"]) <= 0.01, "top1 share mismatch")
    hhi = round(sum((int(d["responses"]) / top50 * 100) ** 2 for d in doms), 1)
    check(abs(hhi - s["hhi"]) <= 0.05, "HHI mismatch")
    # every cross-analysis category exists in snapshot
    check(all(c["key"] in raw_by_key for c in met["categories"]), "metrics category not in snapshot")
    # monthly? no — weekly question total
    check(met["meta"]["questions_total"] == snap["meta"]["run"]["questions_total"] == 2939, "question total mismatch")

    # ---------- file inventory ----------
    html_files = sorted(DIST.rglob("*.html"))
    c_pages = sorted((DIST / "c").glob("*/index.html"))
    e_pages = sorted((DIST / "e").glob("*/index.html"))
    check(len(c_pages) == 621, f"category page count {len(c_pages)}")
    check(len(e_pages) == 30, f"entity page count {len(e_pages)}")
    check(len(html_files) == 621 + 30 + 7 + 1, f"html file total {len(html_files)}")

    # ---------- banned terms across everything public ----------
    scan_files = html_files + [DIST / "assets" / n for n in ("style.css", "home.js", "audit.js", "compare.js", "app.js", "data.js", "audit-data.js")]
    for readme in (ROOT / "README.md", ROOT / "submit_fields.md"):
        if readme.exists():
            scan_files.append(readme)
    banned_hits = []
    key_prefix = "gr" + "k_"
    for f in scan_files:
        text = read(f)
        for w in list(BLOCKED) + list(AI_CLICHE) + [key_prefix]:
            if w and w in text:
                banned_hits.append(f"{f.relative_to(ROOT)} :: {w}")
        if EMOJI_RE.search(text):
            banned_hits.append(f"{f.relative_to(ROOT)} :: emoji")
    check(not banned_hits, f"banned terms found: {banned_hits[:8]}")

    # ---------- per-page meta / canonical / JSON-LD / links ----------
    titles: dict[str, str] = {}
    descs: dict[str, str] = {}
    canons: dict[str, str] = {}
    link_errors = []
    jsonld_errors = []
    meta_errors = []
    external_links = set()
    for f in html_files:
        t = read(f)
        rel = f.relative_to(DIST).as_posix()
        title = parse_attr(re.search(r"<title>.*?</title>", t, re.S).group(0) if re.search(r"<title>.*?</title>", t, re.S) else "", "x")
        mt = re.search(r"<title>(.*?)</title>", t, re.S)
        title = mt.group(1).strip() if mt else ""
        md = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', t)
        desc = md.group(1) if md else ""
        mc = re.search(r'<link\s+rel="canonical"\s+href="([^"]*)"', t)
        canon = mc.group(1) if mc else ""
        if not title or not desc or not canon:
            meta_errors.append(f"{rel}: missing title/desc/canonical")
        if 'property="og:title"' not in t or 'property="og:description"' not in t or 'property="og:image"' not in t:
            meta_errors.append(f"{rel}: missing og tags")
        if 'name="viewport"' not in t:
            meta_errors.append(f"{rel}: missing viewport")
        if rel == "404.html":
            pass
        else:
            expected_path = "" if rel == "index.html" else rel[:-len("index.html")]
            exp_canon = SITE_URL + "/" + expected_path
            if unquote(canon) != exp_canon:
                meta_errors.append(f"{rel}: canonical {canon} != {exp_canon}")
            if title in titles:
                meta_errors.append(f"duplicate title: {rel} == {titles[title]}")
            titles[title] = rel
            if desc in descs:
                meta_errors.append(f"duplicate description: {rel} == {descs[desc]}")
            descs[desc] = rel
            if canon in canons:
                meta_errors.append(f"duplicate canonical: {rel} == {canons[canon]}")
            canons[canon] = rel
        if t.count("<h1") != 1:
            meta_errors.append(f"{rel}: h1 count {t.count('<h1')}")
        if week not in t:
            meta_errors.append(f"{rel}: measurement week missing")
        if "GenRank.com" not in t:
            meta_errors.append(f"{rel}: GenRank.com attribution missing")
        if 'https://www.genrank.com' not in t:
            meta_errors.append(f"{rel}: GenRank.com direct link missing")

        # JSON-LD parses
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
            try:
                json.loads(block)
            except Exception as e:
                jsonld_errors.append(f"{rel}: {e}")
        if rel.startswith("c/") or rel.startswith("e/") or rel in ("index.html", "audit/index.html", "sources/index.html", "brands/index.html"):
            if "BreadcrumbList" not in t:
                jsonld_errors.append(f"{rel}: BreadcrumbList missing")
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
            try:
                data = json.loads(m.group(1))
            except Exception:
                continue
            graph = data.get("@graph", [data])
            if rel.startswith("c/"):
                types = [g.get("@type") for g in graph]
                if "BreadcrumbList" not in types:
                    jsonld_errors.append(f"{rel}: ld graph has no BreadcrumbList")
                if not any(("Dataset" in g.get("@type", []) if isinstance(g.get("@type"), list) else g.get("@type") == "Dataset") for g in graph):
                    jsonld_errors.append(f"{rel}: ld graph has no Dataset")

        # internal links
        for href in re.findall(r'(?:href|src)="([^"]+)"', t):
            href = href.replace("&amp;", "&")
            if href.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
                if href.startswith("https://") and "genrank.com" not in href:
                    external_links.add(urlparse(href).netloc)
                continue
            if href.startswith("#") or href == "":
                continue
            target = unquote(href.split("#")[0].split("?")[0])
            if not target:
                continue
            if target.startswith("/"):
                dest = DIST / target.lstrip("/")
            else:
                dest = (f.parent / target).resolve()
            try:
                dest.relative_to(DIST.resolve())
            except ValueError:
                link_errors.append(f"{rel}: escapes dist: {href}")
                continue
            if dest.is_dir():
                dest = dest / "index.html"
            if not dest.exists():
                link_errors.append(f"{rel}: broken {href}")
        # count GenRank links
        if rel.startswith("c/"):
            if t.count('https://www.genrank.com') < 4:
                link_errors.append(f"{rel}: too few GenRank links ({t.count('https://www.genrank.com')})")
        if rel.startswith("e/"):
            if t.count('https://www.genrank.com') < 5:
                link_errors.append(f"{rel}: too few GenRank links ({t.count('https://www.genrank.com')})")

    check(not meta_errors, f"meta/canonical errors: {meta_errors[:10]}")
    check(not jsonld_errors, f"JSON-LD errors: {jsonld_errors[:10]}")
    check(not link_errors, f"internal link errors: {link_errors[:10]}")
    check(len(titles) == len(html_files) - 1, "unique title count != html-1")
    check(len(canons) == len(html_files) - 1, "unique canonical count != html-1")

    # ---------- required feature markers ----------
    home = read(DIST / "index.html")
    for needle in ("id=\"auditSearchForm\"", "id=\"auditSearch\"", "id=\"auditSuggest\"", "id=\"auditSearchMsg\"",
                   "id=\"searchEmpty\"", "id=\"linkError\"", "id=\"dataError\"", "id=\"storageError\"", "id=\"savedList\"",
                   "data-quick=\"concentration\"", "data-quick=\"close\"", "data-quick=\"sources\"",
                   "나 혼자" if False else "AI가 1등이라던"):
        check(needle in home, f"home missing {needle}")
    check(home.count('class="receipt audit-receipt"') == 3, "home audit receipts != 3")
    check(home.count("data-png-receipt=") == 3, "home PNG buttons != 3")
    check(home.count("data-save-key=") >= 2, "home save buttons < 2")
    for w in (met["top_concentration"][0]["name"], met["top_close"][0]["name"], "blog.naver.com",
              f"{met['gap_summary']['max_pct']:.1f}", f"{met['top_close'][0]['gap_pct']:.2f}"):
        check(w in home, f"home missing key figure {w}")
    check("assets/audit-data.js" in home and 'onerror="window.__auditDataFailed=true"' in home, "home data load error hook missing")
    check(home.count("empty-receipt") >= 3, "home empty-state blocks < 3")

    audit = read(DIST / "audit/index.html")
    check('id="auditAll"' in audit and audit.count("<tr data-verdict=") == 621, "audit full table rows != 621")
    check('id="auditEmpty"' in audit and 'id="auditSearch"' in audit, "audit controls missing")
    check(audit.count('class="hist-col"') == 8, "histogram bars != 8")
    check(audit.count('<section class="section-tight" id="top15"') == 1, "top15 missing")
    check("id=\"blindspots\"" in audit and "id=\"all\"" in audit, "audit sections missing")

    sources = read(DIST / "sources/index.html")
    for needle in ('id="domains"', 'id="types"', 'id="models"', 'id="brands"', "https://www.genrank.com/ko-kr/sources", "HHI"):
        check(needle in sources, f"sources missing {needle}")
    check(sources.count("<tr>") >= 60, "sources tables too small")

    compare = read(DIST / "compare/index.html")
    for needle in ('data-compare-widget', 'class="cp-result"', 'class="cp-audit"', 'class="cp-next"', 'id="compareDataError"', 'id="compareStorageError"', 'id="catEmpty"'):
        check(needle in compare, f"compare missing {needle}")

    quiz = read(DIST / "quiz/index.html")
    for needle in ('id="quizDataError"', 'id="quizLinkError"', 'id="duel"', 'window.GENRANK_ROUNDS', 'id="choiceList"'):
        check(needle in quiz, f"quiz missing {needle}")

    brands = read(DIST / "brands/index.html")
    for needle in ('id="co-mentions"', "쿠팡", "GenRank.com 원문"):
        check(needle in brands, f"brands missing {needle}")

    about = read(DIST / "about/index.html")
    for needle in ("빈 결과·오류·차단 처리", "API 호출 34회", "390×844", "1280×800", "screenshots_v2", "HHI"):
        check(needle in about, f"about missing {needle}")

    # category pages: gap labels + empty states
    gap_pages = 0
    seal_pages = 0
    for f in c_pages:
        t = read(f)
        if 'class="audit-block"' in t:
            gap_pages += 1
        if 'class="seal' in t:
            seal_pages += 1
        if 'data-save-key=' not in t and 'class="empty-receipt"' not in t:
            FAILS.append(f"{f.relative_to(DIST)}: no audit actions or empty state")
    check(gap_pages == 621, f"category audit-block pages {gap_pages}")
    check(seal_pages == 559, f"category seal pages {seal_pages} != 559")

    # entity pages summary
    ent_ok = 0
    for f in e_pages:
        t = read(f)
        if 'class="audit-summary"' in t and "tile-kicker" in t:
            ent_ok += 1
    check(ent_ok == 30, f"entity audit summaries {ent_ok}")

    # css responsive + underline rule
    css = read(DIST / "assets/style.css")
    check("@media (max-width: 620px)" in css and "@media (max-width: 980px)" in css, "responsive breakpoints missing")
    check(".hero-title .pen" in css and "border-bottom" in css and "padding-bottom" in css, "underline rule missing")
    check("prefers-reduced-motion" in css, "reduced motion missing")
    check(".seal" in css and ".verdict-chip" in css and ".empty-receipt" in css, "v2 css components missing")

    # assets contain error handling hooks
    homejs = read(DIST / "assets/home.js")
    comparejs = read(DIST / "assets/compare.js")
    auditjs = read(DIST / "assets/audit.js")
    appjs = read(DIST / "assets/app.js")
    check("dataError" in homejs and "storageError" in homejs and "searchEmpty" in homejs, "home.js error hooks missing")
    check("compareDataError" in comparejs and "compareStorageError" in comparejs and "invalidHtml" in comparejs, "compare.js error hooks missing")
    check("auditEmpty" in auditjs, "audit.js empty hook missing")
    check("quizLinkError" in appjs and "quizDataError" in appjs, "app.js error hooks missing")

    # sitemap
    sm = read(DIST / "sitemap.xml")
    check(sm.count("<loc>") == 1 + 6 + 621 + 30, f"sitemap loc count {sm.count('<loc>')}")
    for page in ("audit/", "sources/", "brands/", "compare/", "quiz/", "about/"):
        check(f"{SITE_URL}/{page}</loc>" in sm, f"sitemap missing {page}")

    # README / submit_fields consistency (optional if files exist)
    for doc in (ROOT / "README.md", ROOT / "submit_fields.md"):
        if doc.exists():
            dt = read(doc)
            for token in ("2026-53", "559", "621", "30곳"):
                check(token in dt, f"{doc.name} missing {token}")

    print(f"checks passed: {PASSES}")
    if FAILS:
        print(f"FAILED: {len(FAILS)}")
        for f in FAILS[:40]:
            print(" -", f)
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
