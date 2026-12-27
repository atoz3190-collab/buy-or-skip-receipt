#!/usr/bin/env python3
"""Build the static 《살까 말까 영수증》 v2 site from the GenRank.com snapshot
and the cross-analysis metrics produced by scripts/analyze_insights.py.

Pages in dist/:
  index.html                  — 감사 영수증 첫 화면 (검색·실측 영수증 3장·발견·주간 변동·관심 전표)
  audit/index.html            — 독식 vs 박빙 전체 리포트 (558/559개 격차 분포·TOP 15·사각지대·전체 표)
  sources/index.html          — AI 인용 출처 쏠림 리포트
  brands/index.html           — 대표 브랜드 30곳 감사 영수증 목차·동반 언급 네트워크
  compare/index.html          — 두 후보 정산 (격차 판정 + 다음 행동)
  quiz/index.html             — 5라운드 블라인드 대결 (기존 ?p= 링크 호환)
  about/index.html            — 설명서·방법론·오류 처리·AI 도구 사용 범위
  c/{key}/index.html          — 공개 분야 621개 정적 페이지
  e/{slug}/index.html         — 대표 브랜드 30곳 상세 감사 영수증
  404.html, robots.txt, sitemap.xml, .nojekyll
  assets/style.css, app.js, compare.js, home.js, audit.js, data.js, audit-data.js
  assets/og/*.png             — 1200x630 공유 카드
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

from privacy_filter import is_blocked, clean_str, clean_public_text, AI_CLICHE

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DIST = ROOT / "dist"
SNAPSHOT = ROOT / "data" / "genrank_snapshot.json"
AUDIT_PATH = ROOT / "data" / "audit_metrics.json"
SITE_URL = os.environ.get("SITE_URL", "https://atoz3190-collab.github.io/buy-or-skip-receipt").rstrip("/")

SOURCE_TYPES = {
    "portal": "포털", "social": "소셜", "community": "커뮤니티", "directory": "디렉터리",
    "shopping": "쇼핑", "media": "언론", "reference": "참고 자료", "public": "공공", "other": "그 외",
}
MODEL_KO = {
    "openai/gpt-6-luna": "ChatGPT (GPT-6 Luna)",
    "serpapi/naver-ai-overview": "네이버 AI 브리핑",
    "anthropic/claude-haiku-5.5": "Claude (Haiku 5.5)",
    "google/gemini-3.5-flash-lite": "Gemini (3.5 Flash-Lite)",
    "serpapi/google-ai-overview": "구글 AI 개요",
    "serpapi/naver-ai-mode": "네이버 AI탭",
}
VERDICT_KO = {"concentration": "독식", "advantage": "우세", "contest": "경합", "close": "박빙"}
ARROW = ('<svg class="arrow-icon" viewBox="0 0 12 12" fill="none" aria-hidden="true">'
         '<path d="M1 6h9M6.5 2.5 10 6l-3.5 3.5" stroke="currentColor" stroke-width="1.1" stroke-linecap="square"/></svg>')
FONT_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=Noto+Serif+KR:wght@400;600;700;800;900&display=swap" rel="stylesheet">'
)
GENRANK_HOME = "https://www.genrank.com/ko-kr"
GENRANK_SOURCES = "https://www.genrank.com/ko-kr/sources"
GENRANK_DOCS = "https://www.genrank.com/api/v2/docs.md"


def h(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def enc(s: str) -> str:
    return quote(str(s), safe="")


def fmt_score(n) -> str:
    if n is None:
        return "—"
    return f"{float(n):.2f}"


def fmt_int(n) -> str:
    if n is None:
        return "—"
    return f"{int(round(float(n))):,}"


def fmt_pct1(n) -> str:
    if n is None:
        return "—"
    return f"{float(n):.2f}%"


def fmt_delta(n, suffix="") -> str:
    if n is None:
        return "—"
    if n > 0:
        return f'<span class="delta-up">▲ {int(n)}{suffix}</span>'
    if n < 0:
        return f'<span class="delta-down">▼ {abs(int(n))}{suffix}</span>'
    return '<span class="delta-flat">0</span>'


def abs_url(rel: str = "") -> str:
    if not rel:
        return SITE_URL + "/"
    return SITE_URL + "/" + rel.lstrip("/")


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def json_for_script(obj) -> str:
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return s.replace("</", "<\\/").replace("<!--", "<\\!--")


if not SNAPSHOT.exists():
    sys.exit("Missing data/genrank_snapshot.json. Run scripts/fetch_genrank.py first.")
if not AUDIT_PATH.exists():
    sys.exit("Missing data/audit_metrics.json. Run scripts/analyze_insights.py first.")

SNAP = read_json(SNAPSHOT)
AUDIT = read_json(AUDIT_PATH)
META = SNAP["meta"]
WEEK = META["week_label"]
WEEK_START = META["week_start"]
METHOD = META["methodology_version"]
Q_TOTAL = META["run"]["questions_total"]
RAW_TOTAL = META["category_total"]
FETCHED_AT = META["fetched_at"]
RUN = META["run"]
OV = SNAP["overviews"]

if AUDIT["meta"]["week_label"] != WEEK:
    sys.exit(f"audit_metrics.json is for {AUDIT['meta']['week_label']}, snapshot is {WEEK}. Re-run scripts/analyze_insights.py.")

COUNTS = AUDIT["counts"]
GAP = AUDIT["gap_summary"]
SRC = AUDIT["sources"]
WEEKLY = AUDIT["weekly"]
BLIND = AUDIT["blind_spots"]
PEN = AUDIT["penetration"]
CO_NET = AUDIT["co_mention_network"]
CONTRADICTIONS = AUDIT["contradictions"]
VERDICTS = AUDIT["verdicts"]
VERDICT_BY_KEY = {v["key"]: v for v in VERDICTS}
MET_CAT = {c["key"]: c for c in AUDIT["categories"]}
MET_BRAND_BY_SLUG = {b["slug"]: b for b in AUDIT["brands"]}

# ---------------------------------------------------------------------------
# 1. Clean & index categories (same privacy filter as analyze_insights.py)
# ---------------------------------------------------------------------------
excluded_categories: list[str] = []
excluded_leaders: list[dict] = []
safe_cats: list[dict] = []
for raw in SNAP["categories"]["categories"]:
    if is_blocked(raw.get("key"), raw.get("name_ko"), raw.get("name_en"), raw.get("name_ja")):
        excluded_categories.append(raw["key"])
        continue
    leaders = []
    for i, l in enumerate(raw.get("leaders") or []):
        if is_blocked(l.get("id"), l.get("slug"), l.get("name")):
            excluded_leaders.append({"category": raw["key"], "name": l.get("name")})
            continue
        item = {
            "rank": i + 1, "id": l["id"], "slug": l["slug"], "name": l["name"],
            "score": l["score"], "total": raw.get("brands", 0),
            "mentions": None, "questions": None, "has_detail": False,
        }
        ov = OV.get(l["id"])
        if ov:
            row = next((x for x in ov.get("categories", []) if x.get("key") == raw["key"]), None)
            if row:
                item["rank"] = row.get("rank", item["rank"])
                item["total"] = row.get("total", item["total"])
                item["score"] = row.get("score", item["score"])
                item["mentions"] = row.get("mentions_4w")
                item["questions"] = row.get("questions")
                item["has_detail"] = True
        leaders.append(item)
    m = MET_CAT.get(raw["key"], {})
    safe_cats.append({
        "key": raw["key"], "name_ko": raw["name_ko"], "name_en": raw.get("name_en"),
        "level": raw.get("level"), "parent_key": raw.get("parent_key"),
        "questions": raw.get("questions", 0), "brands": raw.get("brands", 0),
        "leaders": leaders,
        "verdict": m.get("verdict"), "gap_pct": m.get("gap_pct"), "gap_points": m.get("gap_points"),
        "multiple": m.get("multiple"), "gap_ready": bool(m.get("gap_ready")),
        "top3_spread_pct": m.get("top3_spread_pct"), "second_share_pct": m.get("second_share_pct"),
    })

assert len(safe_cats) == COUNTS["safe_categories"], (len(safe_cats), COUNTS["safe_categories"])
CAT_BY_KEY = {c["key"]: c for c in safe_cats}
if len([c for c in safe_cats if c["gap_ready"]]) != COUNTS["safe_gap_ready"]:
    sys.exit("Category gap counts differ between build and analyze script. Re-run scripts/analyze_insights.py.")

CHILDREN: dict[str, list[dict]] = {}
for c in safe_cats:
    CHILDREN.setdefault(c.get("parent_key") or "", []).append(c)


def ancestors_of(c):
    out = []
    p = c.get("parent_key")
    seen = set()
    while p and p in CAT_BY_KEY and p not in seen:
        seen.add(p)
        a = CAT_BY_KEY[p]
        out.append(a)
        p = a.get("parent_key")
    out.reverse()
    return out


def path_string(c):
    an = ancestors_of(c)
    if not an:
        return "전체 지수"
    return " › ".join(a["name_ko"] for a in an)


def genrank_cat_url(key):
    return "https://www.genrank.com/ko-kr/c/" + quote(str(key), safe="")


def genrank_entity_url(slug):
    return "https://www.genrank.com/ko-kr/e/" + quote(str(slug), safe="")


FEATURED_KEYS = [k for k in META["featured_categories"] if k in CAT_BY_KEY]
ROUND_KEYS = [k for k in META["round_categories"] if k in CAT_BY_KEY]
DETAIL_KEYS = [k for k in META["detail_categories"] if k in CAT_BY_KEY]
FEATURED_SET = set(FEATURED_KEYS)

# Which featured category is the "home" of each detailed entity?
ENTITY_HOME: dict[str, dict] = {}
for k in FEATURED_KEYS:
    c = CAT_BY_KEY[k]
    for l in c["leaders"]:
        if l["id"] in OV and l["id"] not in ENTITY_HOME and l.get("has_detail") and l["rank"] <= 3:
            ENTITY_HOME[l["id"]] = {"category": k, "rank": l["rank"], "total": l["total"],
                                    "score": l["score"], "mentions": l["mentions"],
                                    "questions": l["questions"]}
assert len(ENTITY_HOME) == len(OV), (len(ENTITY_HOME), len(OV))

# ---------------------------------------------------------------------------
# 2. Sanitised entity overviews
# ---------------------------------------------------------------------------
def clean_overview(eid: str) -> dict:
    ov = OV[eid]
    e = ov["entity"]
    info = ENTITY_HOME[eid]
    catrow = next((x for x in ov.get("categories", []) if x.get("key") == info["category"]), None) or {}
    cats = []
    for x in ov.get("categories", []):
        if x.get("key") not in CAT_BY_KEY:
            continue
        if is_blocked(x.get("name_ko"), x.get("name_en"), x.get("name_ja")):
            continue
        cats.append({
            "key": x["key"], "name": CAT_BY_KEY[x["key"]]["name_ko"], "rank": x.get("rank"),
            "total": x.get("total"), "score": x.get("score"),
            "mentions": x.get("mentions_4w"), "questions": x.get("questions"),
        })
    cats.sort(key=lambda x: (x["rank"] if x["rank"] is not None else 10 ** 9, -(x["score"] or 0)))
    questions = []
    for q in ov.get("questions", []):
        if is_blocked(q.get("text")):
            continue
        questions.append({
            "slug": q.get("slug"), "text": q.get("text"),
            "inclusion": q.get("inclusion_rate_4w"), "mean_rank": q.get("mean_rank"),
            "status": q.get("status"),
        })
    co = []
    for x in ov.get("co_mentions", []):
        if is_blocked(x.get("name"), x.get("slug")):
            continue
        co.append({"name": x["name"], "slug": x.get("slug"), "id": x.get("id"),
                   "answers": x.get("answers"), "questions": x.get("questions")})
    sources = [{"domain": x.get("domain"), "type": SOURCE_TYPES.get(x.get("type"), x.get("type")),
                "answers": x.get("answers"), "questions": x.get("questions")}
               for x in ov.get("sources", []) if not is_blocked(x.get("domain"))]
    trend = []
    for t in ov.get("trend", []):
        ckey = t.get("category", {}).get("key")
        if ckey not in CAT_BY_KEY or is_blocked(t.get("category", {}).get("name_ko")):
            continue
        trend.append({"key": ckey, "name": CAT_BY_KEY[ckey]["name_ko"],
                      "points": [{"week": p.get("week_start"), "rank": p.get("rank"),
                                  "total": p.get("total"), "mv": p.get("methodology_version")}
                                 for p in t.get("points", [])]})
    ss = e.get("score_summary") or {}
    return {
        "id": eid, "slug": e["slug"], "name": e["name"], "type": clean_str(e.get("type")),
        "description": clean_public_text(e.get("description")),
        "mentions": ss.get("mentions_4w"), "trials": ss.get("trials_4w"),
        "inclusion": ss.get("inclusion_rate_4w"), "questions_scored": ss.get("questions"),
        "home": dict(info),
        "home_rank": catrow.get("rank", info["rank"]), "home_total": catrow.get("total", info["total"]),
        "home_score": catrow.get("score", info["score"]),
        "home_mentions": catrow.get("mentions_4w", info["mentions"]),
        "home_questions": catrow.get("questions", info["questions"]),
        "home_category_name": CAT_BY_KEY[info["category"]]["name_ko"],
        "categories": cats, "questions": questions, "co_mentions": co,
        "sources": sources, "trend": trend,
        "runs": [{"week": r.get("week_start"), "status": r.get("status")} for r in ov.get("runs", [])[:2]],
    }


ENTITIES = {eid: clean_overview(eid) for eid in OV}
ENTITY_BY_SLUG = {e["slug"]: e for e in ENTITIES.values()}
WEEK_POINTS = sorted({p["week"] for e in ENTITIES.values() for t in e["trend"] for p in t["points"]})
WEEK_COLS = WEEK_POINTS[-4:] if len(WEEK_POINTS) >= 4 else WEEK_POINTS

# ---------------------------------------------------------------------------
# 3. Shared helpers for audit labels and client payloads
# ---------------------------------------------------------------------------
def next_action_text(verdict, questions=None):
    qtxt = f"질문 {questions}개" if questions is not None else "질문 수"
    return {
        "concentration": f"1위 독주 분야입니다. 순위판은 1위로 굳어져 있지만 {qtxt}로 만든 점수차인지 GenRank.com 원문에서 확인하고, 2위와 나란히 정산해 보세요.",
        "advantage": f"1위 우세 분야입니다. 2위도 비교 후보로 남겨 두고 점수·언급·출처를 나란히 보세요. ({qtxt})",
        "contest": f"경합 분야입니다. 1·2위 차이가 크지 않아 가격·후기 같은 다른 기준이 결정을 가릅니다. ({qtxt})",
        "close": f"박빙 분야입니다. 사실상 동점이라 2·3위까지 함께 비교해야 합니다. ({qtxt})",
    }.get(verdict, "이 분야는 1·2위 격차를 계산할 수 없습니다. GenRank.com 원문 순위를 직접 확인하세요.")


def audit_payload(m):
    if not m:
        return {"gapReady": False, "verdict": None, "verdictLabel": None, "gapPoints": None, "gapPct": None,
                "multiple": None, "questions": None, "brands": None, "nextAction": next_action_text(None)}
    v = m.get("verdict")
    return {
        "gapReady": bool(m.get("gap_ready")), "verdict": v, "verdictLabel": VERDICT_KO.get(v),
        "gapPoints": m.get("gap_points"), "gapPct": m.get("gap_pct"), "multiple": m.get("multiple"),
        "questions": m.get("questions"), "brands": m.get("brands"),
        "top3SpreadPct": m.get("top3_spread_pct"),
        "nextAction": next_action_text(v, m.get("questions")),
    }


def verdict_chip(v, extra=""):
    if not v:
        return f'<span class="verdict-chip v-none{extra}">미판정</span>'
    return f'<span class="verdict-chip v-{v}{extra}">{VERDICT_KO[v]}</span>'


def seal(v, extra=""):
    if not v:
        return f'<span class="seal v-none{extra}">미판정</span>'
    return f'<span class="seal v-{v}{extra}" aria-label="판정 {VERDICT_KO[v]}">{VERDICT_KO[v]}</span>'


def candidates_for(cat: dict, prefix: str):
    out = []
    for l in cat["leaders"]:
        item = {
            "rank": l["rank"], "name": l["name"], "slug": l["slug"], "id": l["id"],
            "score": l["score"], "total": l["total"], "mentions": l["mentions"],
            "questions": l["questions"], "genrankEntityUrl": genrank_entity_url(l["slug"]),
        }
        if l["id"] in OV:
            item["localEntityPath"] = prefix + "e/" + enc(l["slug"]) + "/"
        out.append(item)
    return out


PAGE_TITLE_HOME = f"살까 말까 영수증 — AI 추천 1·2위 격차와 출처 쏠림을 찍는 감사 영수증 ({WEEK})"
PAGE_DESC_HOME = (
    f"GenRank.com {WEEK} 공개 순위 {COUNTS['safe_categories']}개 분야를 교차 분석한 AI 추천 감사 영수증. "
    "분야를 검색하면 1·2위 격차 판정(독식·우세·경합·박빙)과 AI가 인용한 출처 쏠림을 한 장에 찍습니다."
)


def build_rounds_payload():
    rounds = []
    for r in SNAP["rounds"]:
        key = r["key"]
        cat = CAT_BY_KEY[key]
        cands = []
        for l in cat["leaders"][:3]:
            item = {
                "id": l["id"], "slug": l["slug"], "name": l["name"],
                "rank": l["rank"], "total": l["total"], "score": l["score"],
                "mentions": l["mentions"], "questions": l["questions"],
                "genrankEntityUrl": genrank_entity_url(l["slug"]),
                "entityPath": ("e/" + enc(l["slug"]) + "/") if l["id"] in OV else None,
            }
            cands.append(item)
        assert len(cands) >= 2
        rounds.append({
            "key": key, "label": r["label"], "prompt": r["prompt"], "candidates": cands,
            "genrankCategoryUrl": genrank_cat_url(key),
        })
    return {
        "meta": {
            "weekLabel": WEEK, "weekStart": WEEK_START, "methodologyVersion": METHOD,
            "questionsTotal": Q_TOTAL, "pageTitle": PAGE_TITLE_HOME,
        },
        "rounds": rounds,
    }


ROUNDS_PAYLOAD = build_rounds_payload()


def compare_category_payload(c, candidates_prefix, category_path):
    m = MET_CAT.get(c["key"], {})
    return {
        "key": c["key"], "name": c["name_ko"], "level": c["level"],
        "questions": c["questions"], "brands": c["brands"],
        "path": path_string(c),
        "candidates": candidates_for(c, candidates_prefix),
        "genrankCategoryUrl": genrank_cat_url(c["key"]),
        "categoryPath": category_path,
        "audit": audit_payload(m),
        "weekLabel": WEEK,
    }


def build_compare_payload():
    def sort_key(c):
        return (
            0 if c["key"] in FEATURED_SET else (1 if len(c["leaders"]) >= 2 else 2),
            0 if c["level"] == 3 else 1,
            -(c.get("questions") or 0),
            c["name_ko"],
        )
    cats = []
    for c in sorted(safe_cats, key=sort_key):
        item = {
            "key": c["key"], "name": c["name_ko"], "level": c["level"],
            "questions": c["questions"], "brands": c["brands"],
            "path": path_string(c),
            "candidates": candidates_for(c, "../"),
            "genrankCategoryUrl": genrank_cat_url(c["key"]),
            "categoryPath": "../c/" + enc(c["key"]) + "/",
            "audit": audit_payload(MET_CAT.get(c["key"], {})),
        }
        cats.append(item)
    preferred = ROUND_KEYS[0] if ROUND_KEYS else (cats[0]["key"] if cats else "")
    return {"meta": {"weekLabel": WEEK, "weekStart": WEEK_START}, "preferredKey": preferred, "categories": cats}


COMPARE_PAYLOAD = build_compare_payload()
COMPARE_BY_KEY = {c["key"]: c for c in COMPARE_PAYLOAD["categories"]}


def build_home_data():
    cats = []
    for c in safe_cats:
        m = MET_CAT.get(c["key"], {})
        cats.append({
            "key": c["key"], "name": c["name_ko"], "path": path_string(c), "level": c["level"],
            "questions": c["questions"], "brands": c["brands"],
            "ranking": bool(c["leaders"]), "gapReady": bool(m.get("gap_ready")),
            "verdict": m.get("verdict"), "verdictLabel": VERDICT_KO.get(m.get("verdict")),
            "gapPct": m.get("gap_pct"), "gapPoints": m.get("gap_points"), "multiple": m.get("multiple"),
            "leaders": [{"rank": l["rank"], "name": l["name"], "slug": l["slug"], "score": round(l["score"], 2)} for l in c["leaders"]],
            "genrankUrl": genrank_cat_url(c["key"]),
        })
    brands = []
    for e in ENTITIES.values():
        bm = MET_BRAND_BY_SLUG.get(e["slug"], {})
        brands.append({
            "name": e["name"], "slug": e["slug"], "homeName": e["home_category_name"],
            "homeKey": e["home"]["category"], "homeRank": e["home_rank"],
            "nCategories": bm.get("n_categories"), "verdict": bm.get("home_verdict"),
            "verdictLabel": VERDICT_KO.get(bm.get("home_verdict")), "gapPct": bm.get("home_gap_pct"),
        })
    return {
        "meta": {"weekLabel": WEEK, "weekStart": WEEK_START, "methodology": METHOD, "source": "GenRank.com",
                 "questionsTotal": Q_TOTAL, "gapReady": COUNTS["safe_gap_ready"]},
        "savedKey": "bosr_saved_v2",
        "quick": {"concentration": AUDIT["top_concentration"][0]["key"], "close": AUDIT["top_close"][0]["key"]},
        "categories": cats,
        "brands": brands,
        "sources": {
            "allTotal": SRC["all_citations_total"], "top50Total": SRC["top50_total_responses"],
            "coveragePct": SRC["top50_coverage_pct"], "top1SharePct": SRC["top1_share_pct"],
            "top5SharePct": SRC["top5_share_pct"], "top10SharePct": SRC["top10_share_pct"],
            "hhi": SRC["hhi"], "effective": SRC["effective_domains"],
            "topDomain": SRC["top_domains"][0]["domain"], "topDomainResponses": SRC["top_domains"][0]["responses"],
        },
    }


HOME_DATA = build_home_data()

# ---------------------------------------------------------------------------
# 4. Shared HTML chrome
# ---------------------------------------------------------------------------
def header_html(prefix: str, current: str = "") -> str:
    def cur(k):
        return ' aria-current="page"' if current == k else ""
    nav = [
        ("home", "홈", "index.html"),
        ("audit", "감사 리포트", "audit/"),
        ("sources", "출처 쏠림", "sources/"),
        ("brands", "브랜드 30", "brands/"),
        ("compare", "정산 비교", "compare/"),
        ("quiz", "5판 대결", "quiz/"),
        ("about", "설명서", "about/"),
    ]
    nav_html = "\n      ".join(f'<a href="{prefix}{path}"{cur(k)}>{label}</a>' for k, label, path in nav)
    return f'''
<div class="issue-strip">
  <div class="wrap-wide">
    <span><b>출품작</b> · GENRANK.COM 개발·영상 공모전 2027</span>
    <span class="strip-right">측정 주 <b>{h(WEEK)}</b> · {h(WEEK_START)} · 출처 <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span>
  </div>
</div>
<header class="site-header">
  <div class="wrap-wide">
    <a class="wordmark" href="{prefix}index.html" aria-label="살까 말까 영수증 홈">
      <span class="wm-name">살까 말까 영수증</span><span class="wm-tag">NIAOFFICE</span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">
      {nav_html}
    </nav>
  </div>
</header>'''


def footer_html(prefix: str) -> str:
    return f'''
<footer class="site-footer">
  <div class="wrap-wide">
    <div class="footer-grid">
      <div>
        <div class="footer-brand">살까 말까 영수증</div>
        <p class="footer-note">AI 추천 1·2위 격차와 인용 출처 쏠림을 감사 영수증 한 장에 찍습니다.
        데이터 출처 <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a> · 측정 주 {h(WEEK)} ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</p>
      </div>
      <nav class="footer-links" aria-label="바닥글 메뉴">
        <a href="{prefix}index.html">홈</a>
        <a href="{prefix}audit/">감사 리포트</a>
        <a href="{prefix}sources/">출처 쏠림</a>
        <a href="{prefix}brands/">브랜드 30</a>
        <a href="{prefix}compare/">정산 비교</a>
        <a href="{prefix}quiz/">5판 대결</a>
        <a href="{prefix}about/">설명서</a>
        <a href="{GENRANK_DOCS}" target="_blank" rel="noopener">GenRank API v2 문서</a>
      </nav>
    </div>
    <p class="footer-note">이 서비스는 GenRank.com과 제휴·후원 관계가 없는 독립 출품작입니다. 격차·비율·집중도·판정 라벨은 공개 수치로 이 서비스가 계산한 값이며 GenRank.com의 점수·평가가 아닙니다. 순위·점수·언급·출처는 API 응답 원문입니다. 제작: NIAOFFICE.</p>
  </div>
</footer>'''


def shell(*, title, description, path_rel, prefix, current, body, scripts="", og_image, jsonld=None, body_class=""):
    canonical = abs_url(path_rel)
    og_url = abs_url(og_image)
    ld = ""
    if jsonld:
        ld = '<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{h(title)}</title>
<meta name="description" content="{h(description)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<link rel="canonical" href="{h(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="살까 말까 영수증">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{h(title)}">
<meta property="og:description" content="{h(description)}">
<meta property="og:url" content="{h(canonical)}">
<meta property="og:image" content="{h(og_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{h(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{h(title)}">
<meta name="twitter:description" content="{h(description)}">
<meta name="twitter:image" content="{h(og_url)}">
<meta name="theme-color" content="#EAE6DF">
<link rel="icon" type="image/svg+xml" href="{prefix}assets/favicon.svg">
{FONT_LINK}
<link rel="stylesheet" href="{prefix}assets/style.css">
{ld}
</head>
<body{f' class="{body_class}"' if body_class else ''}>
{header_html(prefix, current)}
{body}
{footer_html(prefix)}
{scripts}
</body>
</html>
'''


# ---------------------------------------------------------------------------
# 5. Open Graph PNG generator (Pillow; 1200x630 receipt cards)
# ---------------------------------------------------------------------------
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

OG_DIR = DIST / "assets" / "og"
FONT_CANDIDATES = {
    "serif": [
        "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
    ],
    "sans": [
        "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ],
    "mono": [
        "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
    ],
}
_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}
_FACE: dict[str, tuple[str, int | None]] = {}


def pick_face(kind: str):
    if kind in _FACE:
        return _FACE[kind]
    for path in FONT_CANDIDATES[kind]:
        p = Path(path)
        if not p.exists():
            continue
        if p.suffix.lower() == ".ttc":
            for idx in range(0, 6):
                try:
                    f = ImageFont.truetype(str(p), 20, index=idx)
                    name = " ".join(f.getname())
                    if "KR" in name or "Korea" in name:
                        _FACE[kind] = (str(p), idx)
                        return _FACE[kind]
                except Exception:
                    break
            try:
                ImageFont.truetype(str(p), 20, index=0)
                _FACE[kind] = (str(p), 0)
                return _FACE[kind]
            except Exception:
                continue
        try:
            ImageFont.truetype(str(p), 20)
            _FACE[kind] = (str(p), None)
            return _FACE[kind]
        except Exception:
            continue
    raise RuntimeError(f"No usable font found for {kind}")


def font(kind: str, size: int):
    key = (kind, size)
    if key not in _FONT_CACHE:
        path, idx = pick_face(kind)
        _FONT_CACHE[key] = ImageFont.truetype(path, size, index=idx) if idx is not None else ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def pil_wrap(draw, text, fnt, max_width):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return [""]
    tokens = re.findall(r"\S+\s*", text)
    lines, cur = [], ""
    for tok in tokens:
        trial = cur + tok
        if draw.textlength(trial.rstrip(), font=fnt) <= max_width or not cur:
            if draw.textlength(tok, font=fnt) > max_width:
                if cur:
                    lines.append(cur.rstrip())
                    cur = ""
                piece = ""
                for ch in tok:
                    if piece and draw.textlength(piece + ch, font=fnt) > max_width:
                        lines.append(piece)
                        piece = ch
                    else:
                        piece += ch
                cur = piece
            else:
                cur = trial
        else:
            lines.append(cur.rstrip())
            cur = tok
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def fit_title(draw, text, max_width, max_lines=2, start=88, minimum=44):
    size = start
    while size >= minimum:
        f = font("serif", size)
        lines = pil_wrap(draw, text, f, max_width)
        if len(lines) <= max_lines:
            return f, lines, size
        size -= 4
    f = font("serif", minimum)
    return f, pil_wrap(draw, text, f, max_width)[:max_lines], minimum


def make_stamp(tag, color="#B83227", size=(224, 126), fsize=50):
    layer = Image.new("RGBA", (size[0] + 40, size[1] + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = 20, 20, 20 + size[0], 20 + size[1]
    d.rectangle([x0, y0, x1, y1], outline=color, width=5)
    d.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], outline=color, width=2)
    f = font("serif", fsize)
    d.text(((x0 + x1) / 2, (y0 + y1) / 2 + 1), tag, font=f, fill=color, anchor="mm", stroke_width=1, stroke_fill=color)
    return layer.rotate(-6, expand=True, resample=Image.Resampling.BICUBIC)


def dashed(draw, x0, y, x1, fill="#CFC8BC", width=2, dash=10, gap=8):
    x = x0
    while x < x1:
        draw.line([(x, y), (min(x + dash, x1), y)], fill=fill, width=width)
        x += dash + gap


def make_og(out: Path, title, lines_sub, bottom, tag, small_top="AUDIT RECEIPT · SOURCE: GENRANK.COM 2026-53", tag_color="#B83227"):
    W, H = 1200, 630
    DESK, PAPER, INK, MUTED, RED, SOFT = "#EAE6DF", "#FAF8F3", "#1A1A18", "#5C5953", "#B83227", "#CFC8BC"
    img = Image.new("RGB", (W, H), DESK)
    d = ImageDraw.Draw(img)
    d.rectangle([56, 36, 1164, 604], fill="#D6D0C5")
    d.rectangle([44, 26, 1156, 594], fill=PAPER, outline=INK, width=2)
    dashed(d, 66, 56, 1134, SOFT)
    dashed(d, 66, 566, 1134, SOFT)
    d.text((76, 76), small_top, font=font("mono", 18), fill=MUTED)
    max_w = 800
    tf, tlines, tsize = fit_title(d, title, max_w, max_lines=2, start=90, minimum=44)
    y = 130
    for line in tlines:
        d.text((76, y), line, font=tf, fill=INK, stroke_width=1, stroke_fill=INK)
        y += int(tsize * 1.14)
    y += 10
    sf = font("sans", 27)
    sub_y = max(y + 6, 330 if len(tlines) == 1 else y + 4)
    sub_y = min(sub_y, 424)
    for line in lines_sub:
        if sub_y > 496:
            break
        d.text((78, sub_y), line, font=sf, fill=INK)
        sub_y += 39
    d.text((78, 526), bottom, font=font("mono", 19), fill=MUTED)
    st = make_stamp(tag, tag_color if tag_color != "#B83227" else RED)
    img.paste(st, (884, 334), st)
    mark = "SOURCE: GENRANK.COM"
    mf = font("mono", 17)
    d.text((1128 - d.textlength(mark, font=mf), 526), mark, fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").quantize(colors=32, method=Image.Quantize.MEDIANCUT).save(out, "PNG", optimize=True)


def gap_pct_str(v):
    if v is None:
        return "—"
    return f"{float(v):.2f}%" if float(v) < 1 else f"{float(v):.1f}%"


CONC = MET_CAT[AUDIT["top_concentration"][0]["key"]]
CLOSE = MET_CAT[AUDIT["top_close"][0]["key"]]
TOP_DOMAIN = SRC["top_domains"][0]


def hero_receipts():
    """Static audit receipts for the home hero + matching payload for PNG export."""
    def leaders_of(m):
        return sorted(m["leaders"], key=lambda x: x["rank"])

    c1, c2 = leaders_of(CONC), leaders_of(CLOSE)
    conc_no = c1[0]
    conc_two = c1[1]
    close_no = c2[0]
    close_two = c2[1]
    s = SRC
    receipts = {
        "r1": {
            "id": "r1", "no": "01", "kicker": "CONCENTRATION AUDIT", "label": "독식 감사", "stamp": VERDICT_KO[CONC["verdict"]],
            "verdict": CONC["verdict"], "title": CONC["name"], "path": CONC["path"],
            "lines": [
                ["분야", f"질문 {CONC['questions']}개 · 브랜드 {CONC['brands']:,}개"],
                ["1위", f"{conc_no['name']} · {fmt_score(conc_no['score'])}점"],
                ["2위", f"{conc_two['name']} · {fmt_score(conc_two['score'])}점"],
            ],
            "big": gap_pct_str(CONC["gap_pct"]),
            "bigLabel": f"1·2위 격차 · {fmt_score(CONC['gap_points'])}점 · 1위가 2위의 {float(CONC['multiple']):.2f}배",
            "note": f"1위만 보고 들어가도 순위판은 흔들리지 않는 분야. 다만 질문 {CONC['questions']}개로 만든 차이인지 GenRank.com 원문에서 확인하세요.",
            "genrankUrl": genrank_cat_url(CONC["key"]),
            "compareUrl": "compare/#cat=" + enc(CONC["key"]),
            "categoryUrl": "c/" + enc(CONC["key"]) + "/",
        },
        "r2": {
            "id": "r2", "no": "02", "kicker": "CLOSE-CALL AUDIT", "label": "박빙 감사", "stamp": VERDICT_KO[CLOSE["verdict"]],
            "verdict": CLOSE["verdict"], "title": CLOSE["name"], "path": CLOSE["path"],
            "lines": [
                ["분야", f"질문 {CLOSE['questions']}개 · 브랜드 {CLOSE['brands']:,}개"],
                ["1위", f"{close_no['name']} · {fmt_score(close_no['score'])}점"],
                ["2위", f"{close_two['name']} · {fmt_score(close_two['score'])}점"],
            ],
            "big": f"{fmt_score(CLOSE['gap_points'])}점",
            "bigLabel": f"1·2위 격차 {gap_pct_str(CLOSE['gap_pct'])} · 사실상 동점",
            "note": f"{close_no['name']} {fmt_score(close_no['score'])}점과 {close_two['name']} {fmt_score(close_two['score'])}점, 차이 {fmt_score(CLOSE['gap_points'])}점. 2·3위까지 같이 봐야 하는 박빙 분야입니다.",
            "genrankUrl": genrank_cat_url(CLOSE["key"]),
            "compareUrl": "compare/#cat=" + enc(CLOSE["key"]),
            "categoryUrl": "c/" + enc(CLOSE["key"]) + "/",
        },
        "r3": {
            "id": "r3", "no": "03", "kicker": "SOURCE CONCENTRATION AUDIT", "label": "출처 쏠림 감사", "stamp": "쏠림",
            "verdict": None, "title": "AI 인용 출처 쏠림", "path": "AI 6곳 · 전체 질문 2,939개 답변",
            "lines": [
                ["전체 인용 응답", f"{s['all_citations_total']:,}건"],
                ["상위 50개 도메인", f"{s['top50_total_responses']:,}건 · {s['top50_coverage_pct']:.2f}%"],
                ["1위 " + TOP_DOMAIN["domain"], f"{TOP_DOMAIN['responses']:,}건 · {s['top1_share_pct']:.2f}%"],
            ],
            "big": f"{s['top5_share_pct']:.1f}%",
            "bigLabel": f"상위 5개 도메인 점유율 (상위 50개 도메인 기준) · HHI {s['hhi']:,.1f} · 유효 도메인 {s['effective_domains']}곳",
            "note": "AI 6곳이 답을 만들 때 근거로 삼은 인용이 소수 도메인에 쏠려 있습니다. 상위 5개 도메인이 전체의 60%를 넘고, 1위 blog.naver.com만 26.95%입니다.",
            "genrankUrl": GENRANK_SOURCES,
            "compareUrl": "sources/",
            "categoryUrl": "sources/",
        },
    }
    return receipts


HERO = hero_receipts()
HOME_DATA["hero"] = HERO


def hero_receipt_html(r, extra_actions="", source_tag=True):
    rid = r["id"]
    lines_html = "".join(
        f'<li><span class="ar-label">{h(a)}</span><span class="ar-val">{h(b)}</span></li>' for a, b in r["lines"]
    )
    if r["id"] == "r3":
        actions = f'''<a class="btn btn-primary" href="sources/">출처 쏠림 리포트 보기</a>
        <a class="btn btn-blue" href="{h(r['genrankUrl'])}" target="_blank" rel="noopener">출처 인덱스 원문</a>
        <button type="button" class="btn" data-png-receipt="{rid}">PNG 영수증 저장</button>'''
        title_html = f'<h3 class="ar-cat">{h(r["title"])}</h3>'
    else:
        actions = f'''<a class="btn btn-primary" href="{h(r['compareUrl'])}">이 분야 1·2위 정산하기</a>
        <a class="btn btn-blue" href="{h(r['genrankUrl'])}" target="_blank" rel="noopener">원본 출처 보기</a>
        <button type="button" class="btn" data-save-key="{h(r['compareUrl'].split('=')[-1])}" data-save-name="{h(r['title'])}" aria-pressed="false">관심 전표에 저장</button>
        <button type="button" class="btn" data-png-receipt="{rid}">PNG 영수증 저장</button>'''
        title_html = f'<h3 class="ar-cat"><a href="{h(r["categoryUrl"])}">{h(r["title"])}</a></h3>'
    return f'''
<article class="receipt audit-receipt" id="receipt-{rid}" data-receipt="{rid}">
  <div class="tearline top" aria-hidden="true"></div>
  <div class="receipt-in">
    <div class="receipt-head">
      <div class="r-brand">살까 말까 영수증</div>
      <div class="r-sub">{h(r["kicker"])} · {h(WEEK)}</div>
    </div>
    <hr class="rule-dash">
    <div class="duel-meta"><span>{h(r["label"])} NO.{h(r["no"])}</span><span>측정 주 {h(WEEK)}</span></div>
    {title_html}
    <p class="ar-path">{h(r["path"])}</p>
    <ul class="ar-rows">{lines_html}</ul>
    <div class="ar-gap">
      <div class="ar-gap-big">{h(r["big"])}</div>
      <div class="ar-gap-label">{h(r["bigLabel"])}</div>
    </div>
    <div class="ar-verdict">
      {seal(r["verdict"]) if r["verdict"] else '<span class="seal v-none">쏠림</span>'}
      <p>{h(r["note"])}</p>
    </div>
    <div class="ar-actions">{actions}</div>
    <p class="receipt-small">출처 GenRank.com · 측정 주 {h(WEEK)} ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</p>
  </div>
  <div class="tearline bottom" aria-hidden="true"></div>
</article>'''


def build_facts():
    f = {}
    f["gap"] = {
        "title": f"1·2위 격차는 {fmt_score(GAP['min_pct_category'] and CLOSE['gap_points'])}점부터 {fmt_score(CONC['gap_points'])}점까지",
        "big": f"{GAP['n']}개 분야",
        "body": (f"공개 분야 {COUNTS['safe_categories']}개 중 1·2위를 모두 공개한 {GAP['n']}개에서 격차를 계산했습니다. "
                 f"중앙값 {GAP['median_pct']:.2f}%, 5% 미만 박빙 {GAP['n_close_5']}개({GAP['n_close_5_pct']}%), 40% 이상 독식 {GAP['n_conc_40']}개({GAP['n_conc_40_pct']}%). "
                 f"1위가 2위의 {float(CONC['multiple']):.2f}배인 {CONC['name']}과 차이 {fmt_score(CLOSE['gap_points'])}점인 {CLOSE['name']}이 양 끝입니다."),
        "links": [(f"c/{enc(CONC['key'])}/", f"{CONC['name']} 영수증"), ("audit/", "전체 격차 리포트")],
    }
    disc = next((c for c in CONTRADICTIONS if c["category_key"] == "products-home-cleaning" and c["type"] == "mention_leader_not_rank1"), None)
    disc_top = next((c for c in CONTRADICTIONS if c["category_key"] == "products-home-cleaning" and c["type"] == "rank1_without_mention_lead"), None)
    ramen = next((c for c in CONTRADICTIONS if c["category_key"] == "products-food-instant" and c["type"] == "mention_leader_not_rank1"), None)
    ramen_top = next((c for c in CONTRADICTIONS if c["category_key"] == "products-food-instant" and c["type"] == "rank1_without_mention_lead"), None)
    if disc and disc_top and ramen and ramen_top:
        f["mention"] = {
            "title": "4주 언급이 가장 많은데 1위는 아니다",
            "big": disc["category"],
            "body": (f"4주 언급은 {disc['brand']}이 {disc['home_mentions_4w']}회로 이 분야 3곳 중 가장 많지만 순위는 {disc['home_rank']}위({fmt_score(disc['home_score'])}점). "
                     f"1위 {disc_top['brand']}은 언급 {disc_top['home_mentions_4w']}회입니다. "
                     f"{ramen['category']}도 {ramen['brand']} {ramen['home_mentions_4w']}회가 {ramen_top['brand']} {ramen_top['home_mentions_4w']}회보다 많지만 순위는 {ramen_top['brand']}이 1위({fmt_score(ramen_top['home_score'])}점 vs {fmt_score(ramen['home_score'])}점)."),
            "links": [("c/products-home-cleaning/", "세제 및 청소용품 영수증"), ("c/products-food-instant/", "라면 및 간편식 영수증")],
        }
    f["sources"] = {
        "title": "AI 6곳이 인용한 근거가 소수 도메인에 쏠려 있다",
        "big": f"상위 50개 도메인 {SRC['top50_coverage_pct']:.2f}%",
        "body": (f"전체 인용 응답 {SRC['all_citations_total']:,}건 가운데 상위 50개 도메인이 {SRC['top50_total_responses']:,}건({SRC['top50_coverage_pct']:.2f}%). "
                 f"1위 blog.naver.com이 {TOP_DOMAIN['responses']:,}건으로 상위 50개 인용의 {SRC['top1_share_pct']:.2f}%를 차지하고, 상위 5개 도메인을 합치면 {SRC['top5_share_pct']:.2f}%입니다. "
                 f"상위 10개는 {SRC['top10_share_pct']:.2f}%, HHI {SRC['hhi']:,.1f} → 유효 도메인 {SRC['effective_domains']}곳."),
        "links": [("sources/", "출처 쏠림 리포트"), (GENRANK_SOURCES, "GenRank.com 출처 인덱스")],
    }
    mc = {x["model_id"]: x for x in SRC["model_concentration"]}
    def model_bite(mid):
        x = mc.get(mid)
        if not x or not x.get("top_domains"):
            return None
        return f"{MODEL_KO.get(mid, x['name'])}는 {x['top1_domain']}가 {x['top1_share_pct']:.2f}%"
    parts = [model_bite("serpapi/naver-ai-overview"), model_bite("google/gemini-3.5-flash-lite"), model_bite("openai/gpt-6-luna"), model_bite("anthropic/claude-haiku-5.5")]
    parts = [p for p in parts if p]
    f["models"] = {
        "title": "같은 질문도 AI마다 베끼는 출처가 다르다",
        "big": "AI 6곳",
        "body": (", ".join(parts) + ". 각 AI별 상위 50개 공개 도메인에 잡힌 인용 기준입니다."),
        "links": [("sources/#models", "AI별 출처 비교"), (GENRANK_SOURCES, "GenRank.com 출처 인덱스")],
    }
    one = BLIND["one_question_categories"][0] if BLIND["one_question_categories"] else None
    if one:
        l1 = next((x for x in one["leaders"] if x["rank"] == 1), None)
        l2 = next((x for x in one["leaders"] if x["rank"] == 2), None)
        f["blind"] = {
            "title": f"질문 1개가 {one['brands']}개 브랜드의 순위를 가른다",
            "big": f"질문 {one['questions']}개",
            "body": (f"질문이 1개뿐인데 순위가 공개된 분야가 {len(BLIND['one_question_categories'])}곳. {one['name']}은 질문 1개로 브랜드 {one['brands']}개가 줄을 서서 "
                     f"{l1['name']}({fmt_score(l1['score'])}점)와 {l2['name']}({fmt_score(l2['score'])}점)이 갈렸습니다. "
                     f"질문 1개당 브랜드 수는 {BLIND['brands_per_question_top'][0]['name']} {BLIND['brands_per_question_top'][0]['brands_per_question']:.1f}곳, {BLIND['brands_per_question_top'][1]['name']} {BLIND['brands_per_question_top'][1]['brands_per_question']:.1f}곳."),
            "links": [("audit/#blindspots", "사각지대 전체 보기"), (f"c/{enc(one['key'])}/", f"{one['name']} 페이지")],
        }
    top_e = PEN["top_entities"]
    pair = CO_NET["mutual_pairs"][0] if CO_NET["mutual_pairs"] else None
    if len(top_e) >= 3 and pair:
        f["penetration"] = {
            "title": f"대표 30곳 중 {top_e[0]['name']}만 {top_e[0]['n_categories']}개 분야에 이름을 올렸다",
            "big": f"{top_e[0]['n_categories']}개 분야",
            "body": (f"30곳 평균 {PEN['avg_categories']}개. 2위 {top_e[1]['name']} {top_e[1]['n_categories']}개, 3위 {top_e[2]['name']} {top_e[2]['n_categories']}개. "
                     f"{top_e[0]['name']}은 {top_e[0]['rank1_count']}개 분야에서 1위, 평균 순위 {top_e[0]['avg_rank']}위. "
                     f"{pair['a']}와 {pair['b']}는 {pair['answers']}개 답변에서 함께 언급되어 30곳 중 가장 강한 동반 언급 쌍입니다."),
            "links": [("brands/", "대표 브랜드 30곳"), (f"e/{enc(top_e[0]['slug'])}/", f"{top_e[0]['name']} 상세 영수증")],
        }
    return [f[k] for k in ("gap", "mention", "sources", "models", "blind", "penetration") if k in f]


FACTS = build_facts()


def build_index():
    receipts_html = "".join(hero_receipt_html(HERO[k]) for k in ("r1", "r2", "r3"))
    facts_html = ""
    for i, fact in enumerate(FACTS, start=1):
        links = " ".join(f'<a class="ink-link" href="{h(u)}">{h(t)}</a>' for u, t in fact["links"])
        facts_html += f'''
      <li class="fact-row">
        <span class="fact-num">{i:02d}</span>
        <div class="fact-body">
          <span class="fact-big">{h(fact["big"])}</span>
          <h3>{h(fact["title"])}</h3>
          <p>{h(fact["body"])}</p>
          <p class="fact-links">{links}</p>
        </div>
      </li>'''

    def mover_rows(movers):
        out = ""
        for m in movers:
            out += (
                f'<li class="mover-row"><a href="e/{enc(m["slug"])}/">{h(m["name"])}</a>'
                f'<span class="mover-meta">{h(m["home_name"])} · {m["from_rank"]}위 → {m["to_rank"]}위</span>'
                f'<span class="mover-delta">{fmt_delta(m["delta_4w"])}</span></li>'
            )
        return out or '<li class="mover-row">변동 기록이 없습니다.</li>'

    runs_html = ""
    runs = WEEKLY["runs"]
    for i, r in enumerate(runs):
        prev = runs[i + 1]["questions_total"] if i + 1 < len(runs) else None
        delta = (r["questions_total"] - prev) if prev is not None else None
        delta_html = f' <span class="run-delta">({delta:+d})</span>' if delta is not None else ""
        runs_html += f'<li><b>{h(r["week_start"][5:])}</b> · 질문 {fmt_int(r["questions_total"])}개{delta_html}</li>'

    all_brand_rows = ""
    for b in sorted(AUDIT["brands"], key=lambda x: x["name"]):
        t = b["trend"]
        all_brand_rows += (
            f'<tr><th><a href="e/{enc(b["slug"])}/">{h(b["name"])}</a></th>'
            f'<td>{h(b["home_name"])} {b["home_rank"]}위</td>'
            f'<td class="num">{t["first_rank"]}위 → {t["last_rank"]}위</td>'
            f'<td class="num">{fmt_delta(t["delta_4w"])}</td>'
            f'<td class="num">{fmt_delta(t["delta_wow"])}</td></tr>\n'
        )

    body = f'''
<main>
<section class="wrap audit-hero" id="intro">
  <div class="audit-hero-copy">
    <p class="kicker">AI 추천 감사 영수증 · 측정 주 {h(WEEK)}</p>
    <h1 class="hero-title"><span class="pen">AI가 1등이라던</span><br>그 이름, 그냥 사도 될까.</h1>
    <p class="hero-lede">분야나 브랜드 이름을 넣으면, 1·2위 격차와 AI가 베낀 출처까지 영수증 한 장에 찍힙니다. GenRank.com {h(WEEK)} 공개 순위 {COUNTS['safe_categories']}개 분야를 교차 분석했습니다.</p>
    <form class="audit-search" id="auditSearchForm" role="search" action="compare/" method="get" novalidate>
      <label class="cat-search-label" for="auditSearch">분야·브랜드 찾기</label>
      <div class="audit-search-row">
        <input class="cat-search" id="auditSearch" name="q" type="search" autocomplete="off" placeholder="예: 커피, 호텔, 쿠팡, 다이소" aria-describedby="auditSearchHelp" aria-autocomplete="list" aria-controls="auditSuggest">
        <button type="submit" class="btn btn-primary">영수증 찍기</button>
      </div>
      <p class="cat-search-help" id="auditSearchHelp">공개 분야 {COUNTS['safe_categories']}개와 대표 브랜드 {len(ENTITIES)}곳에서 바로 찾습니다.</p>
      <ul class="suggest-list" id="auditSuggest" role="listbox" aria-label="검색 제안" hidden></ul>
      <p class="audit-msg" id="auditSearchMsg" role="status" aria-live="polite"></p>
      <div class="quick-chips" aria-label="빠른 예시">
        <span class="quick-label">바로 보기</span>
        <button type="button" class="quick-chip" data-quick="concentration">가장 독식 심한 분야</button>
        <button type="button" class="quick-chip" data-quick="close">가장 박빙인 분야</button>
        <button type="button" class="quick-chip" data-quick="sources">출처 쏠림 감사</button>
      </div>
    </form>
    <div class="empty-receipt" id="linkError" role="alert" hidden>
      <div class="er-head"><span>ERROR · LINK</span><span>살까 말까 영수증</span></div>
      <p class="er-title" id="linkErrorTitle">링크를 읽지 못했습니다.</p>
      <p class="er-body" id="linkErrorBody">주소의 선택값이 올바르지 않습니다.</p>
      <p class="er-actions"><a class="ink-link" href="index.html">첫 화면</a> <a class="ink-link" href="audit/">전체 감사 리포트</a> <a class="ink-link" href="compare/">분야 색인</a></p>
    </div>
    <div class="empty-receipt" id="searchEmpty" role="status" hidden>
      <div class="er-head"><span>EMPTY · SEARCH</span><span>살까 말까 영수증</span></div>
      <p class="er-title" id="searchEmptyTitle">이 이름의 영수증은 없습니다.</p>
      <p class="er-body" id="searchEmptyBody">‘커피’, ‘호텔’, ‘쿠팡’처럼 짧은 이름으로 검색하거나, 전체 분야 감사 리포트에서 찾아보세요.</p>
      <p class="er-actions"><a class="ink-link" href="audit/">전체 감사 리포트</a> <a class="ink-link" href="compare/">621개 분야 색인</a> <a class="ink-link" href="sources/">출처 쏠림 리포트</a></p>
    </div>
    <div class="empty-receipt" id="dataError" role="alert" hidden>
      <div class="er-head"><span>ERROR · DATA</span><span>살까 말까 영수증</span></div>
      <p class="er-title">데이터 파일을 불러오지 못했습니다.</p>
      <p class="er-body">검색과 저장 기능이 잠시 멈춰 있습니다. 새로고침하거나, 아래 정적 리포트는 그대로 볼 수 있습니다.</p>
      <p class="er-actions"><a class="ink-link" href="audit/">전체 감사 리포트</a> <a class="ink-link" href="sources/">출처 쏠림 리포트</a> <a class="ink-link" href="compare/">분야 색인</a></p>
    </div>
  </div>
  <aside class="audit-hero-figure" aria-label="측정 주 요약 영수증">
    <div class="receipt stub-receipt">
      <div class="tearline top" aria-hidden="true"></div>
      <div class="receipt-in">
        <div class="receipt-head"><div class="r-brand">살까 말까 영수증</div><div class="r-sub">WEEKLY AUDIT STUB · {h(WEEK)}</div></div>
        <hr class="rule-dash">
        <dl class="stub-ledger">
          <div><dt>측정 주</dt><dd>{h(WEEK)}</dd></div>
          <div><dt>측정 질문</dt><dd>{fmt_int(Q_TOTAL)}</dd></div>
          <div><dt>AI 패널</dt><dd>6곳</dd></div>
          <div><dt>공개 분야</dt><dd>{COUNTS['safe_categories']}</dd></div>
          <div><dt>격차 계산</dt><dd>{GAP['n']}</dd></div>
          <div><dt>대표 브랜드</dt><dd>{len(ENTITIES)}</dd></div>
        </dl>
        <hr class="rule-dash">
        <p class="receipt-small">출처 GenRank.com · 방법론 v{h(METHOD)} · {h(WEEK_START)}</p>
      </div>
      <div class="tearline bottom" aria-hidden="true"></div>
    </div>
  </aside>
</section>

<section class="wrap receipt-section" id="todayReceipts" aria-label="오늘 데이터로 인쇄한 감사 영수증 3장">
  <div class="section-line"><span class="kicker">TODAY'S AUDIT RECEIPTS</span><span class="section-meta">측정 주 {h(WEEK)} · {h(WEEK_START)} · 출처 <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span></div>
  <div class="receipt-grid">{receipts_html}</div>
</section>

<section class="section" id="facts">
  <div class="wrap">
    <p class="kicker">WHAT THE RANKINGS HIDE</p>
    <h2 class="section-title">순위표만 봐선<br>안 보이던 {len(FACTS)}가지.</h2>
    <p class="section-intro">모두 GenRank.com {h(WEEK)} API v2 응답 원문에서 이 감사소가 직접 계산한 수치입니다. 계산식과 한계는 <a class="ink-link" href="about/">설명서</a>에 적었습니다.</p>
    <ol class="fact-list">{facts_html}
    </ol>
  </div>
</section>

<section class="section" id="weekly">
  <div class="wrap">
    <p class="kicker">WEEKLY CHANGE LEDGER · {h(WEEK)}</p>
    <h2 class="section-title">주간 변동 전표.</h2>
    <p class="section-intro">매주 일요일 04:00 KST에 다음 측정 주가 인쇄됩니다. 30개 대표 브랜드의 홈 분야 최근 4주(2026-12-06 → {h(WEEK_START)}) 순위와 전주 대비 변동을 실었습니다. 저장한 관심 전표도 새 측정 주 숫자로 다시 계산됩니다.</p>
    <div class="weekly-top">
      <div class="weekly-runs"><span class="sub-meta">주간 측정 질문</span><ul class="run-list">{runs_html}</ul></div>
      <div class="mover-col">
        <h3 class="mover-head">4주 사이 오른 곳 {ARROW}</h3>
        <ul class="mover-list">{mover_rows(WEEKLY['movers_up_4w'][:6])}</ul>
      </div>
      <div class="mover-col">
        <h3 class="mover-head">4주 사이 내려간 곳 {ARROW}</h3>
        <ul class="mover-list">{mover_rows(WEEKLY['movers_down_4w'][:6])}</ul>
      </div>
    </div>
    <details class="all-cats weekly-all">
      <summary>대표 브랜드 30곳 변동 전표 전체 펼치기</summary>
      <div class="table-scroll"><table class="data-table">
        <caption>홈 분야 최근 4주 순위 · 출처 GenRank.com {h(WEEK)}</caption>
        <thead><tr><th scope="col">브랜드</th><th scope="col">홈 분야</th><th scope="col" class="num">4주 순위</th><th scope="col" class="num">4주 변동</th><th scope="col" class="num">전주 변동</th></tr></thead>
        <tbody>
{all_brand_rows}        </tbody>
      </table></div>
    </details>
  </div>
</section>

<section class="section" id="saved">
  <div class="wrap">
    <div class="sub-head"><h2>내 관심 전표</h2><span class="sub-meta" id="savedCount">저장한 전표 0장</span></div>
    <p class="section-intro">영수증의 ‘관심 전표에 저장’을 누르면 이 브라우저(localStorage)에만 저장되고, 이번 주 격차·판정과 함께 여기에 모입니다. 매주 새 측정 주가 인쇄되면 저장한 전표의 숫자도 새 값으로 다시 계산됩니다.</p>
    <div class="saved-list" id="savedList">
      <p class="empty-note" id="savedEmpty">아직 저장한 전표가 없습니다. 위 감사 영수증의 ‘관심 전표에 저장’을 누르거나, 다른 분야를 찾아 저장해 보세요.</p>
    </div>
    <div class="empty-receipt" id="storageError" role="alert" hidden>
      <div class="er-head"><span>ERROR · STORAGE</span><span>내 관심 전표</span></div>
      <p class="er-title">저장소가 막혀 있어 전표를 남길 수 없습니다.</p>
      <p class="er-body">브라우저의 사이트 데이터 차단을 해제하면 관심 전표가 이 기기에 쌓입니다. 이번 화면에서 누른 전표는 화면을 닫기 전까지는 그대로 볼 수 있습니다.</p>
    </div>
    <p class="save-status" id="saveStatus" role="status" aria-live="polite"></p>
  </div>
</section>

<section class="section" id="quiz-teaser">
  <div class="wrap editorial">
    <div>
      <p class="kicker">SIDE MENU · 5 ROUNDS</p>
      <h2 class="section-title">가려진 순위를 맞히는<br>5판 대결도 남겨 두었습니다.</h2>
      <p class="section-intro">커피·라면·호텔·강아지 사료·쇼핑 앱 다섯 분야에서 상위 3개 중 “내 돈이라면 이걸 산다”는 하나를 고르면, AI 1위와의 일치율과 칭호를 열감지 영수증으로 인쇄합니다. 기존 공유 링크(<code>?p=01210</code>)도 그대로 동작합니다.</p>
      <p class="section-action"><a class="btn btn-primary" href="quiz/">5판 대결 하러 가기 {ARROW}</a> <a class="btn" href="about/">설명서 보기</a></p>
    </div>
    <ol class="ledger-list">
      <li class="ledger-row"><span class="ledger-num">01</span><div><h3>감사 영수증</h3><p>1·2위 격차 판정과 출처 쏠림을 먼저 확인합니다. 이제 첫 화면의 주인공입니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">02</span><div><h3>두 후보 정산</h3><p>분야를 고르면 1·2위 격차와 다음 행동까지 정산 영수증에 찍힙니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">03</span><div><h3>5판 대결</h3><p>내 선택과 AI 1위의 일치율을 놀이로 확인하는 보조 메뉴로 남습니다.</p></div></li>
    </ol>
  </div>
</section>
</main>'''

    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url(""), "inLanguage": "ko-KR",
             "description": PAGE_DESC_HOME, "dateModified": WEEK_START,
             "publisher": {"@type": "Organization", "name": "NIAOFFICE"}, "isBasedOn": GENRANK_HOME},
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
            ]},
        ],
    }
    scripts = (
        '<script src="assets/audit-data.js" onerror="window.__auditDataFailed=true"></script>\n'
        '<script src="assets/home.js" defer></script>'
    )
    html_text = shell(
        title=PAGE_TITLE_HOME, description=PAGE_DESC_HOME, path_rel="", prefix="", current="home",
        body=body, scripts=scripts, og_image="assets/og/home.png", jsonld=jsonld,
    )
    write_text(DIST / "index.html", html_text)
    make_og(
        OG_DIR / "home.png", "AI 추천 감사 영수증",
        [f"1·2위 격차 {GAP['n']}개 분야 · 상위 50개 도메인 {SRC['top50_coverage_pct']:.1f}%",
         f"측정 주 {WEEK} · 출처 GenRank.com"],
        f"AUDIT RECEIPTS · {WEEK} · NIAOFFICE", "감사",
    )
    return PAGE_TITLE_HOME, PAGE_DESC_HOME


def _audit_row(i, r):
    l1 = next((x for x in r["leaders"] if x["rank"] == 1), None)
    l2 = next((x for x in r["leaders"] if x["rank"] == 2), None)
    key = r["key"]
    pct = gap_pct_str(r["gap_pct"])
    return (
        f'<tr><td class="num">{i}</td>'
        f'<th scope="row"><a href="../c/{enc(key)}/">{h(r["name"])}</a><span class="row-path">{h(r["path"])}</span></th>'
        f'<td>{verdict_chip(r["verdict"])}</td>'
        f'<td class="num"><b>{pct}</b><br><span class="muted">{fmt_score(r["gap_points"])}점</span></td>'
        f'<td class="vs-cell">{h(l1["name"])} <span class="muted">{fmt_score(l1["score"])}</span><br>vs {h(l2["name"])} <span class="muted">{fmt_score(l2["score"])}</span></td>'
        f'<td class="num">{r["questions"]}</td>'
        f'<td class="row-links"><a href="../compare/#cat={enc(key)}">1·2위 정산</a><a href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
    )


def build_audit():
    hist = GAP["histogram"]
    max_count = max(x["count"] for x in hist) or 1
    hist_html = ""
    for b in hist:
        height = max(2, round(b["count"] / max_count * 100))
        hist_html += (
            f'<div class="hist-col"><span class="hist-count">{b["count"]}</span>'
            f'<div class="hist-bar-wrap"><div class="hist-bar" style="height:{height}%"></div></div>'
            f'<span class="hist-label">{h(b["label"])}</span></div>'
        )
    legend_html = "".join(
        f'<li class="legend-row"><span class="legend-head">{verdict_chip(v["key"])}<span class="legend-range">{v["label"]} 기준 {v["min_pct"]}%+</span></span>'
        f'<span class="legend-count">{v["count"]}개 <small>({v["share_pct"]}%)</small></span><p>{h(v["desc"])}</p></li>'
        for v in sorted(VERDICTS, key=lambda x: x["min_pct"], reverse=True)
    )
    conc_rows = "".join(_audit_row(i, r) for i, r in enumerate(AUDIT["top_concentration"], start=1))
    close_rows = "".join(_audit_row(i, r) for i, r in enumerate(AUDIT["top_close"], start=1))

    one_rows = ""
    for r in BLIND["one_question_categories"]:
        l1 = next((x for x in r["leaders"] if x["rank"] == 1), None)
        l2 = next((x for x in r["leaders"] if x["rank"] == 2), None)
        one_rows += (
            f'<tr><th><a href="../c/{enc(r["key"])}/">{h(r["name"])}</a></th><td class="num">{r["questions"]}</td><td class="num">{r["brands"]}</td>'
            f'<td class="vs-cell">{h(l1["name"])} {fmt_score(l1["score"])} vs {h(l2["name"])} {fmt_score(l2["score"])}</td>'
            f'<td class="num">{gap_pct_str(r["gap_pct"])}</td><td>{verdict_chip(r["verdict"])}</td>'
            f'<td class="row-links"><a href="../compare/#cat={enc(r["key"])}">정산</a><a href="{h(genrank_cat_url(r["key"]))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
        )
    bpq_rows = ""
    for r in BLIND["brands_per_question_top"]:
        bpq_rows += (
            f'<tr><th><a href="../c/{enc(r["key"])}/">{h(r["name"])}</a></th><td class="num">{r["questions"]}</td><td class="num">{r["brands"]}</td>'
            f'<td class="num">{r["brands_per_question"]:.1f}</td><td>{verdict_chip(r["verdict"])}</td></tr>'
        )
    triple_rows = ""
    for r in BLIND["triple_close"]:
        ls = sorted(r["leaders"], key=lambda x: x["rank"])
        top3 = " / ".join(f'{l["name"]} {fmt_score(l["score"])}' for l in ls[:3])
        triple_rows += (
            f'<tr><th><a href="../c/{enc(r["key"])}/">{h(r["name"])}</a></th><td class="num">{r["top3_spread_pct"]:.2f}%</td>'
            f'<td class="vs-cell">{h(top3)}</td><td>{verdict_chip(r["verdict"])}</td>'
            f'<td class="row-links"><a href="../compare/#cat={enc(r["key"])}">정산</a><a href="{h(genrank_cat_url(r["key"]))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
        )

    all_sorted = sorted(AUDIT["categories"], key=lambda c: (0 if c["gap_ready"] else 1, -(c["gap_pct"] if c["gap_pct"] is not None else -1), -c["questions"], c["name"]))
    all_rows = ""
    for i, c in enumerate(all_sorted, start=1):
        ls = sorted(c["leaders"], key=lambda x: x["rank"])
        l1 = next((x for x in ls if x["rank"] == 1), None)
        l2 = next((x for x in ls if x["rank"] == 2), None)
        v = c["verdict"] or "none"
        gap_num = c["gap_pct"] if c["gap_pct"] is not None else -1
        idx_text = " ".join([c["name"], c["path"]] + [l["name"] for l in ls]).lower()
        if c["gap_ready"]:
            gap_cell = f'<b>{gap_pct_str(c["gap_pct"])}</b><br><span class="muted">{fmt_score(c["gap_points"])}점</span>'
            vs_cell = f'{h(l1["name"])} <span class="muted">{fmt_score(l1["score"])}</span> vs {h(l2["name"])} <span class="muted">{fmt_score(l2["score"])}</span>'
        elif c["ranking"]:
            gap_cell = '<span class="muted">—</span>'
            vs_cell = ' / '.join(f'{h(l["name"])} {fmt_score(l["score"])}' for l in ls[:2]) + ' <span class="muted">(상위 일부 비공개)</span>'
        else:
            gap_cell = '<span class="muted">—</span>'
            vs_cell = '<span class="muted">공개 순위 없음</span>'
        all_rows += (
            f'<tr data-verdict="{v}" data-gap="{gap_num}" data-questions="{c["questions"]}" data-name="{h(c["name"].lower())}" data-text="{h(idx_text)}">'
            f'<td class="num row-no">{i}</td>'
            f'<th scope="row"><a href="../c/{enc(c["key"])}/">{h(c["name"])}</a><span class="row-path">{h(c["path"])}</span></th>'
            f'<td>{verdict_chip(c["verdict"]) if c["verdict"] else "<span class=\"verdict-chip v-none\">순위없음</span>"}</td>'
            f'<td class="num">{gap_cell}</td><td class="vs-cell">{vs_cell}</td>'
            f'<td class="num">{c["questions"]}</td><td class="num">{c["brands"]:,}</td>'
            f'<td class="row-links"><a href="../compare/#cat={enc(c["key"])}">정산</a><a href="{h(genrank_cat_url(c["key"]))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
        )

    largest = BLIND["largest_category"]
    most_q = BLIND["most_questions_category"]
    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>감사 리포트</span></nav>
    <h1 class="page-title">독식인지, 박빙인지.</h1>
    <p class="page-dek">GenRank.com {h(WEEK)} 공개 순위에서 1위와 2위의 점수 차이를 분야마다 계산했습니다. 1위만 보고 사기 전에, 이 분야가 독주 분야인지 초접전 분야인지 먼저 확인하세요.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</span><span>출처: <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span><span>API 원본 {COUNTS['raw_categories']}개 분야 → 공개 {COUNTS['safe_categories']}개</span></p>
    <dl class="stat-ledger">
      <div><dt>공개 분야</dt><dd>{COUNTS['safe_categories']}<small>개</small></dd></div>
      <div><dt>순위 있음</dt><dd>{COUNTS['safe_ranked']}<small>개</small></dd></div>
      <div><dt>1·2위 격차 계산</dt><dd>{GAP['n']}<small>개</small></dd></div>
      <div><dt>중앙값</dt><dd>{GAP['median_pct']:.2f}<small>%</small></dd></div>
      <div><dt>박빙 (5% 미만)</dt><dd>{GAP['n_close_5']}<small>개 · {GAP['n_close_5_pct']}%</small></dd></div>
      <div><dt>독식 (40% 이상)</dt><dd>{GAP['n_conc_40']}<small>개 · {GAP['n_conc_40_pct']}%</small></dd></div>
    </dl>
  </header>

  <section class="section-tight" aria-label="격차 분포">
    <div class="sub-head"><h2>1·2위 격차 분포</h2><span class="sub-meta">{GAP['n']}개 분야 · 상대 격차 = (1위 점수 − 2위 점수) ÷ 1위 점수</span></div>
    <div class="hist-chart" role="img" aria-label="1·2위 격차 분포 막대 그래프: 0–2% 34개, 2–5% 69개, 5–10% 67개, 10–20% 147개, 20–30% 90개, 30–40% 72개, 40–50% 48개, 50%+ 32개">{hist_html}</div>
    <ul class="verdict-legend">{legend_html}</ul>
  </section>

  <section class="section-tight" id="top15" aria-label="독식과 박빙 TOP 15">
    <div class="audit-two-col">
      <div>
        <div class="sub-head"><h2>독식 분야 TOP 15</h2><span class="sub-meta">1·2위 격차가 가장 큰 분야</span></div>
        <div class="table-scroll"><table class="data-table audit-table">
          <caption>출처: GenRank.com · {h(WEEK)} · 격차 큰 순</caption>
          <thead><tr><th scope="col" class="num">#</th><th scope="col">분야</th><th scope="col">판정</th><th scope="col" class="num">격차</th><th scope="col">1위 vs 2위</th><th scope="col" class="num">질문</th><th scope="col">링크</th></tr></thead>
          <tbody>{conc_rows}</tbody>
        </table></div>
      </div>
      <div>
        <div class="sub-head"><h2>박빙 분야 TOP 15</h2><span class="sub-meta">1·2위 격차가 가장 작은 분야</span></div>
        <div class="table-scroll"><table class="data-table audit-table">
          <caption>출처: GenRank.com · {h(WEEK)} · 격차 작은 순</caption>
          <thead><tr><th scope="col" class="num">#</th><th scope="col">분야</th><th scope="col">판정</th><th scope="col" class="num">격차</th><th scope="col">1위 vs 2위</th><th scope="col" class="num">질문</th><th scope="col">링크</th></tr></thead>
          <tbody>{close_rows}</tbody>
        </table></div>
      </div>
    </div>
  </section>

  <section class="section-tight" id="blindspots" aria-label="분야 규모 사각지대">
    <p class="kicker">SCALE BLIND SPOTS</p>
    <h2 class="section-title">순위표 밖의 사각지대.</h2>
    <p class="section-intro">질문이 몇 개 없어도 순위는 공개됩니다. 질문 {BLIND['median_questions_ranked']}개(중앙값)로 브랜드 수백 곳의 순위가 갈리는 분야가 {len(BLIND['one_question_categories'])}곳 있습니다. 공개 순위가 없는 분야는 {BLIND['no_ranking_count']}곳(질문 0개)입니다.</p>
    <div class="blind-grid">
      <div>
        <div class="sub-head"><h3>질문 1개로 순위가 정해진 분야</h3><span class="sub-meta">{len(BLIND['one_question_categories'])}곳</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)}</caption><thead><tr><th scope="col">분야</th><th scope="col" class="num">질문</th><th scope="col" class="num">브랜드</th><th scope="col">1위 vs 2위</th><th scope="col" class="num">격차</th><th scope="col">판정</th><th scope="col">링크</th></tr></thead><tbody>{one_rows}</tbody></table></div>
      </div>
      <div>
        <div class="sub-head"><h3>질문 1개당 브랜드가 많은 분야</h3><span class="sub-meta">상위 10곳</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · 브랜드 수 ÷ 질문 수</caption><thead><tr><th scope="col">분야</th><th scope="col" class="num">질문</th><th scope="col" class="num">브랜드</th><th scope="col" class="num">질문당 브랜드</th><th scope="col">판정</th></tr></thead><tbody>{bpq_rows}</tbody></table></div>
      </div>
    </div>
    <div class="blind-notes">
      <p><b>1·2·3위가 5% 안에 든 삼파전 {len(BLIND['triple_close'])}곳</b> — 1·3위 격차가 5% 이내인 분야입니다. 2위만 비교하면 놓치는 후보가 있습니다.</p>
      <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · 1·3위 격차 5% 이내</caption><thead><tr><th scope="col">분야</th><th scope="col" class="num">1·3위 격차</th><th scope="col">상위 3개</th><th scope="col">판정</th><th scope="col">링크</th></tr></thead><tbody>{triple_rows}</tbody></table></div>
      <p><b>분야 규모</b> — 레벨1 {BLIND['level_counts'].get('1', 0)}개 분야의 질문 수 합계는 {fmt_int(BLIND['level_questions_sum'].get('1', 0))}개로 이번 주 측정 질문 {fmt_int(Q_TOTAL)}개와 같습니다. 레벨2 {BLIND['level_counts'].get('2', 0)}개, 레벨3 {BLIND['level_counts'].get('3', 0)}개. 가장 큰 분야는 {h(largest['name'])}({largest['brands']:,}개 브랜드 · 질문 {largest['questions']}개 · 질문당 {largest['brands_per_question']}개), 질문이 가장 많은 분야는 {h(most_q['name'])}(질문 {most_q['questions']}개 · 브랜드 {most_q['brands']:,}개).</p>
    </div>
  </section>

  <section class="section-tight" id="all" aria-label="전체 분야 격차 표">
    <div class="sub-head"><h2>공개 분야 {COUNTS['safe_categories']}개 전체 표</h2><span class="sub-meta" id="auditCount">전체 {COUNTS['safe_categories']}개 · 격차 계산 {GAP['n']}개</span></div>
    <div class="audit-controls" role="group" aria-label="필터와 정렬">
      <input class="cat-search audit-table-search" id="auditSearch" type="search" autocomplete="off" placeholder="분야·브랜드 검색 (예: 커피, 쿠팡)" aria-label="전체 표에서 분야 검색">
      <div class="filter-row">
        <button type="button" class="filter-btn is-active" data-audit-filter="all">전체</button>
        <button type="button" class="filter-btn" data-audit-filter="concentration">독식 80</button>
        <button type="button" class="filter-btn" data-audit-filter="advantage">우세 162</button>
        <button type="button" class="filter-btn" data-audit-filter="contest">경합 214</button>
        <button type="button" class="filter-btn" data-audit-filter="close">박빙 103</button>
        <button type="button" class="filter-btn" data-audit-filter="none">순위 없음 {COUNTS['safe_categories'] - COUNTS['safe_ranked']}</button>
      </div>
      <div class="filter-row">
        <span class="filter-label">정렬</span>
        <button type="button" class="filter-btn is-active" data-audit-sort="gap-desc">격차 큰 순</button>
        <button type="button" class="filter-btn" data-audit-sort="gap-asc">격차 작은 순</button>
        <button type="button" class="filter-btn" data-audit-sort="questions-desc">질문 많은 순</button>
        <button type="button" class="filter-btn" data-audit-sort="name">이름순</button>
      </div>
    </div>
    <p class="empty-receipt-inline" id="auditEmpty" role="status" hidden>조건에 맞는 분야가 없습니다. 검색어를 지우거나 다른 판정을 골라 보세요.</p>
    <div class="table-scroll"><table class="data-table audit-table audit-all" id="auditAll">
      <caption>출처: GenRank.com · {h(WEEK)} · 판정 라벨과 격차 비율은 이 서비스가 계산</caption>
      <thead><tr><th scope="col" class="num">#</th><th scope="col">분야</th><th scope="col">판정</th><th scope="col" class="num">1·2위 격차</th><th scope="col">1위 vs 2위</th><th scope="col" class="num">질문</th><th scope="col" class="num">브랜드</th><th scope="col">링크</th></tr></thead>
      <tbody>{all_rows}</tbody>
    </table></div>
  </section>
</main>'''
    desc = (f"GenRank.com {WEEK} 공개 분야 {COUNTS['safe_categories']}개 중 1·2위 격차를 계산한 {GAP['n']}개 분야의 "
            f"독식·우세·경합·박빙 분포와 TOP 15, 질문 1개로 순위가 정해진 사각지대 {len(BLIND['one_question_categories'])}곳을 정리했습니다.")
    title = f"독식 vs 박빙 — 1·2위 격차 감사 리포트 ({WEEK}) — 살까 말까 영수증"
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
                {"@type": "ListItem", "position": 2, "name": "감사 리포트", "item": abs_url("audit/")},
            ]},
            {"@type": "Dataset", "name": f"GenRank.com {WEEK} 1·2위 격차 감사 리포트", "description": desc,
             "url": abs_url("audit/"), "inLanguage": "ko-KR", "dateModified": WEEK_START,
             "temporalCoverage": WEEK, "isBasedOn": GENRANK_HOME, "creator": {"@type": "Organization", "name": "NIAOFFICE"},
             "variableMeasured": ["1·2위 상대 격차(%)", "판정 라벨(독식·우세·경합·박빙)", "질문 수", "브랜드 수"]},
        ],
    }
    scripts = '<script src="../assets/audit.js" defer></script>'
    write_text(DIST / "audit" / "index.html", shell(
        title=title, description=desc, path_rel="audit/", prefix="../", current="audit", body=body, scripts=scripts,
        og_image="assets/og/audit.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "audit.png", "독식인지, 박빙인지",
        [f"1·2위 격차 {GAP['n']}개 분야 · 중앙값 {GAP['median_pct']:.2f}%", f"박빙 {GAP['n_close_5']}개 · 독식 {GAP['n_conc_40']}개 · 출처 GenRank.com"],
        f"AUDIT REPORT · {WEEK} · NIAOFFICE", "격차",
    )
    return title, desc


def build_sources():
    ld = SRC["top_domains"]
    max_resp = max(d["responses"] for d in ld) or 1
    dom_rows = ""
    for d in ld:
        w = max(2, round(d["responses"] / max_resp * 100))
        dom_rows += (
            f'<tr><td class="num">{d["rank"]}</td>'
            f'<th scope="row"><span class="domain-name">{h(d["domain"])}</span><span class="type-tag">{h(SOURCE_TYPES.get(d["type"], d["type"]))}</span>'
            f'<div class="sbar" role="img" aria-label="{h(d["domain"])} 점유율 {d["share_top50_pct"]:.2f}%"><span style="width:{w}%"></span></div></th>'
            f'<td class="num">{d["responses"]:,}</td><td class="num"><b>{d["share_top50_pct"]:.2f}%</b></td>'
            f'<td class="num">{d["cum_share_pct"]:.2f}%</td><td class="num muted">{d["share_all_pct"]:.2f}%</td>'
            f'<td class="muted">{h(", ".join(m["name"] for m in d.get("main_models", [])))}</td></tr>'
        )
    type_max = max(t["responses"] for t in SRC["types"]) or 1
    type_rows = ""
    for t in SRC["types"]:
        w = max(2, round(t["responses"] / type_max * 100))
        type_rows += (
            f'<tr><th scope="row">{h(SOURCE_TYPES.get(t["type"], t["type"]))}</th><td class="num">{t["responses"]:,}</td><td class="num">{t["share_pct"]:.2f}%</td>'
            f'<td class="type-bar-cell"><div class="sbar"><span style="width:{w}%"></span></div></td></tr>'
        )
    surf_rows = ""
    for s in SRC["surfaces"]:
        surf_rows += (
            f'<tr><th scope="row">{h(MODEL_KO.get(s["model_id"], s["name"]))}</th><td class="num">{s["asked"]:,}</td><td class="num">{s["answers"]:,}</td>'
            f'<td class="num">{s["cited_answers"]:,}</td><td class="num"><b>{s["cited_rate_pct"]:.2f}%</b></td></tr>'
        )
    mc_rows = ""
    for m in SRC["model_concentration"]:
        top_doms = " / ".join(f'{x["domain"]} {x["share_pct"]:.1f}%' for x in m["top_domains"])
        mc_rows += (
            f'<tr><th scope="row">{h(MODEL_KO.get(m["model_id"], m["name"]))}</th><td class="num">{m["top50_total"]:,}</td>'
            f'<td><b>{h(m["top1_domain"])}</b> <span class="muted">{m["top1_share_pct"]:.2f}%</span></td>'
            f'<td class="num">{m["hhi"]:,.1f}</td><td class="num">{m["effective_domains"]}</td><td class="muted">{h(top_doms)}</td></tr>'
        )
    pen = SRC["brand_source_penetration"]
    pen_rows = ""
    for d in pen["top10_domains"]:
        pen_rows += (
            f'<tr><th scope="row">{h(d["domain"])}</th><td class="num">{d["brands"]} / {pen["n_brands"]}</td>'
            f'<td class="num">{d["share_brands_pct"]:.1f}%</td><td class="num">{d["answers"]:,}</td></tr>'
        )
    top1_rows = "".join(
        f'<li class="mini-ledger-row"><span>{h(d["domain"])}</span><b>{d["brands"]}곳</b></li>' for d in pen["top1_counts"]
    )
    brand_src_rows = ""
    for b in sorted(AUDIT["brands"], key=lambda x: x["name"]):
        ts = b.get("top_source") or {}
        top3 = " / ".join(f'{x["domain"]} {x["answers"]}' for x in (b.get("source_top10") or [])[:3])
        brand_src_rows += (
            f'<tr><th scope="row"><a href="../e/{enc(b["slug"])}/">{h(b["name"])}</a></th>'
            f'<td><b>{h(ts.get("domain", "—"))}</b> <span class="muted">{h(SOURCE_TYPES.get(ts.get("type"), ts.get("type")))}</span></td>'
            f'<td class="num">{b["top_source_share_pct"]:.1f}%</td><td class="num">{b["source_answers_total"]:,}</td>'
            f'<td class="muted">{h(top3)}</td>'
            f'<td class="row-links"><a href="../e/{enc(b["slug"])}/">영수증</a><a href="{h(genrank_entity_url(b["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
        )

    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>출처 쏠림 리포트</span></nav>
    <h1 class="page-title">AI가 베낀 출처는<br>몇 곳인가.</h1>
    <p class="page-dek">GenRank.com {h(WEEK)} 한국어 인덱스의 인용 출처 응답을 교차 분석했습니다. 같은 질문이라도 AI마다 근거로 삼는 사이트가 다르고, 전체로 보면 소수 도메인에 쏠려 있습니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</span><span>출처: <a href="{GENRANK_SOURCES}" target="_blank" rel="noopener">GenRank.com 출처 인덱스</a></span><span><a href="{GENRANK_DOCS}" target="_blank" rel="noopener">API v2 문서</a></span></p>
    <dl class="stat-ledger">
      <div><dt>전체 인용 응답</dt><dd>{SRC['all_citations_total']:,}<small>건</small></dd></div>
      <div><dt>상위 50개 도메인</dt><dd>{SRC['top50_total_responses']:,}<small>건 · {SRC['top50_coverage_pct']:.2f}%</small></dd></div>
      <div><dt>1위 blog.naver.com</dt><dd>{TOP_DOMAIN['responses']:,}<small>건 · {SRC['top1_share_pct']:.2f}%</small></dd></div>
      <div><dt>상위 5개 점유율</dt><dd>{SRC['top5_share_pct']:.2f}<small>%</small></dd></div>
      <div><dt>상위 10개 점유율</dt><dd>{SRC['top10_share_pct']:.2f}<small>%</small></dd></div>
      <div><dt>HHI · 유효 도메인</dt><dd>{SRC['hhi']:,.1f}<small> · {SRC['effective_domains']}곳</small></dd></div>
    </dl>
  </header>

  <section class="section-tight" aria-label="집계 범위">
    <div class="note-box">
      <b>무엇을 세나.</b> GenRank.com API v2 <code>/sources?language=ko</code> 응답은 이번 주 AI 6곳의 답변이 근거로 인용한 사이트를 셉니다. 한 답변이 같은 사이트를 여러 번 인용해도 한 번으로 셉니다(응답의 <code>responses</code> 필드).
      <code>types</code>의 전체 인용 응답 합이 {SRC['all_citations_total']:,}건이고, <code>domains</code>로 공개된 상위 {SRC['domains_listed']}개 도메인의 합이 {SRC['top50_total_responses']:,}건({SRC['top50_coverage_pct']:.2f}%)입니다.
      점유율·누적 점유율·HHI는 이 상위 50개 도메인 합을 분모로 계산했고, <b>전체 비중</b> 열만 전체 {SRC['all_citations_total']:,}건을 분모로 씁니다. HHI = Σ(점유율%²), 유효 도메인 수 = 10,000 ÷ HHI.
    </div>
  </section>

  <section class="section-tight" id="domains" aria-label="상위 인용 도메인">
    <div class="sub-head"><h2>상위 15개 도메인</h2><span class="sub-meta">상위 {SRC['domains_listed']}개 도메인 합 {SRC['top50_total_responses']:,}건 기준 · 출처: <a class="ink-link" href="{GENRANK_SOURCES}" target="_blank" rel="noopener">GenRank.com</a></span></div>
    <div class="table-scroll"><table class="data-table">
      <caption>출처: GenRank.com · {h(WEEK)} · domains 응답 1~15위</caption>
      <thead><tr><th scope="col" class="num">#</th><th scope="col">도메인 · 점유율</th><th scope="col" class="num">인용 응답</th><th scope="col" class="num">상위 50 내 점유율</th><th scope="col" class="num">누적</th><th scope="col" class="num">전체 비중</th><th scope="col">주로 인용한 AI</th></tr></thead>
      <tbody>{dom_rows}</tbody>
    </table></div>
  </section>

  <section class="section-tight" id="types" aria-label="출처 유형별 인용">
    <div class="audit-two-col">
      <div>
        <div class="sub-head"><h2>출처 유형별 인용</h2><span class="sub-meta">전체 {SRC['all_citations_total']:,}건 · types 응답</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · 전체 유형별</caption><thead><tr><th scope="col">유형</th><th scope="col" class="num">인용 응답</th><th scope="col" class="num">비중</th><th scope="col">분포</th></tr></thead><tbody>{type_rows}</tbody></table></div>
      </div>
      <div>
        <div class="sub-head"><h2>먼저 읽는 세 줄</h2><span class="sub-meta">같은 응답에서 계산</span></div>
        <ul class="finding-list">
          <li><b>한 도메인이 4분의 1.</b> blog.naver.com {TOP_DOMAIN['responses']:,}건은 상위 50개 도메인 인용의 {SRC['top1_share_pct']:.2f}%, 전체 {SRC['all_citations_total']:,}건의 {TOP_DOMAIN['share_all_pct']:.2f}%입니다.</li>
          <li><b>상위 5개가 60%를 넘음.</b> blog.naver.com·youtube.com·genrank.com·product.shopping.naver.com·reddit.com을 합치면 {SRC['top5_share_pct']:.2f}%. 상위 10개는 {SRC['top10_share_pct']:.2f}%.</li>
          <li><b>유효 도메인 {SRC['effective_domains']}곳.</b> HHI {SRC['hhi']:,.1f}은 상위 50개 도메인 점유율만으로 계산한 값입니다. 나머지 {100 - SRC['top50_coverage_pct']:.2f}%는 ‘그 외’ 사이트에 넓게 흩어져 있습니다.</li>
        </ul>
      </div>
    </div>
  </section>

  <section class="section-tight" id="models" aria-label="AI별 인용률과 출처">
    <p class="kicker">MODEL BY MODEL</p>
    <h2 class="section-title">같은 질문도 AI마다<br>베끼는 곳이 다릅니다.</h2>
    <div class="audit-two-col">
      <div>
        <div class="sub-head"><h3>AI 6곳 인용률</h3><span class="sub-meta">cited_answers ÷ answers</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · surfaces 응답</caption><thead><tr><th scope="col">AI</th><th scope="col" class="num">질문</th><th scope="col" class="num">답변</th><th scope="col" class="num">출처 인용 답변</th><th scope="col" class="num">인용률</th></tr></thead><tbody>{surf_rows}</tbody></table></div>
        <p class="source-note"><span>가장 높은 곳 {h(MODEL_KO.get(SRC['surfaces'][0]['model_id'], SRC['surfaces'][0]['name']))} {SRC['surfaces'][0]['cited_rate_pct']:.2f}% · 가장 낮은 곳 {h(MODEL_KO.get(SRC['surfaces'][-1]['model_id'], SRC['surfaces'][-1]['name']))} {SRC['surfaces'][-1]['cited_rate_pct']:.2f}%</span></p>
      </div>
      <div>
        <div class="sub-head"><h3>AI별 출처 쏠림</h3><span class="sub-meta">각 AI가 상위 50개 도메인에서 인용한 응답 기준</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · domains[].by_model</caption><thead><tr><th scope="col">AI</th><th scope="col" class="num">상위 50개 내 인용</th><th scope="col">1위 도메인 · 점유율</th><th scope="col" class="num">HHI</th><th scope="col" class="num">유효 도메인</th><th scope="col">상위 3개</th></tr></thead><tbody>{mc_rows}</tbody></table></div>
        <p class="footnote">GPT-6 Luna는 상위 50개 도메인에 잡힌 인용이 {SRC['model_concentration'][-1]['top50_total'] if False else next(x['top50_total'] for x in SRC['model_concentration'] if x['model_id']=='openai/gpt-6-luna'):,}건뿐이라 점유율이 다른 AI보다 거칠게 보일 수 있습니다. 상위 50개 밖 도메인은 응답에 포함되지 않습니다.</p>
      </div>
    </div>
  </section>

  <section class="section-tight" id="brands" aria-label="대표 브랜드 30곳의 인용 출처">
    <p class="kicker">30 BRANDS</p>
    <h2 class="section-title">대표 브랜드 30곳이 인용된 곳.</h2>
    <div class="audit-two-col">
      <div>
        <div class="sub-head"><h3>30곳의 상위 10개 출처에 자주 등장한 도메인</h3><span class="sub-meta">브랜드별 overview sources</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · 30곳의 source_top10</caption><thead><tr><th scope="col">도메인</th><th scope="col" class="num">들어간 브랜드</th><th scope="col" class="num">비율</th><th scope="col" class="num">인용 답변 합</th></tr></thead><tbody>{pen_rows}</tbody></table></div>
      </div>
      <div>
        <div class="sub-head"><h3>브랜드별 1위 출처</h3><span class="sub-meta">30곳 중 몇 곳의 첫 줄인가</span></div>
        <ul class="mini-ledger">{top1_rows}</ul>
        <p class="footnote">blog.naver.com은 30곳 중 {next((d['brands'] for d in pen['top10_domains'] if d['domain']=='blog.naver.com'), 0)}곳의 상위 10개 출처에 들어갔고, youtube.com은 {next((d['brands'] for d in pen['top10_domains'] if d['domain']=='youtube.com'), 0)}곳에 들어갔습니다. 출처: GenRank.com.</p>
      </div>
    </div>
    <div class="sub-head" style="margin-top:28px"><h3>브랜드 30곳 전체 출처 표</h3><span class="sub-meta">각 브랜드 overview sources 상위</span></div>
    <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · 브랜드별 1위 출처와 점유율</caption><thead><tr><th scope="col">브랜드</th><th scope="col">1위 출처</th><th scope="col" class="num">1위 출처 점유율</th><th scope="col" class="num">상위 출처 인용 합</th><th scope="col">상위 3개 (인용 답변)</th><th scope="col">링크</th></tr></thead><tbody>{brand_src_rows}</tbody></table></div>
  </section>
  <p class="source-note" style="padding-bottom:48px"><span>출처: <a href="{GENRANK_SOURCES}" target="_blank" rel="noopener">GenRank.com 출처 인덱스</a></span><span><a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com 한국어 인덱스</a></span><span><a href="{GENRANK_DOCS}" target="_blank" rel="noopener">API v2 문서</a></span></p>
</main>'''
    desc = (f"GenRank.com {WEEK} AI 6곳 인용 응답 {SRC['all_citations_total']:,}건 분석. 상위 50개 도메인이 {SRC['top50_coverage_pct']:.2f}%, "
            f"1위 blog.naver.com {SRC['top1_share_pct']:.2f}%, 상위 5개 {SRC['top5_share_pct']:.2f}%, AI별 출처 쏠림과 대표 브랜드 30곳의 인용 출처.")
    title = f"AI 인용 출처 쏠림 리포트 — 상위 5개 도메인 {SRC['top5_share_pct']:.1f}% ({WEEK}) — 살까 말까 영수증"
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
                {"@type": "ListItem", "position": 2, "name": "출처 쏠림 리포트", "item": abs_url("sources/")},
            ]},
            {"@type": "Dataset", "name": f"GenRank.com {WEEK} AI 인용 출처 쏠림", "description": desc,
             "url": abs_url("sources/"), "inLanguage": "ko-KR", "dateModified": WEEK_START, "temporalCoverage": WEEK,
             "isBasedOn": GENRANK_SOURCES, "creator": {"@type": "Organization", "name": "NIAOFFICE"}},
        ],
    }
    write_text(DIST / "sources" / "index.html", shell(
        title=title, description=desc, path_rel="sources/", prefix="../", current="sources", body=body, scripts="",
        og_image="assets/og/sources.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "sources.png", "AI가 베낀 출처",
        [f"인용 {SRC['all_citations_total']:,}건 중 상위 50개 도메인 {SRC['top50_coverage_pct']:.1f}%",
         f"상위 5개 도메인 {SRC['top5_share_pct']:.1f}% · blog.naver.com {SRC['top1_share_pct']:.1f}% · 출처 GenRank.com"],
        f"SOURCE CONCENTRATION · {WEEK} · NIAOFFICE", "출처",
    )
    return title, desc


def build_brands():
    # Top penetration cards
    cards = ""
    for b in AUDIT["brands"][:4]:
        cards += (
            f'<li class="penetration-card"><a href="../e/{enc(b["slug"])}/">'
            f'<span class="pc-name">{h(b["name"])}</span>'
            f'<span class="pc-num">{b["n_categories"]}<small>개 분야</small></span>'
            f'<span class="pc-meta">1위 {b["rank1_count"]}회 · 평균 {b["avg_rank"]}위</span></a></li>'
        )
    brand_rows = ""
    for b in AUDIT["brands"]:
        t = b["trend"]
        ts = b.get("top_source") or {}
        flags = " ".join(f'<span class="flag-chip">{h(f)}</span>' for f in b.get("flags", []))
        brand_rows += (
            f'<tr><th scope="row"><a href="../e/{enc(b["slug"])}/">{h(b["name"])}</a>{flags}</th>'
            f'<td><a href="../c/{enc(b["home_key"])}/">{h(b["home_name"])}</a> {b["home_rank"]}위<br>{verdict_chip(b["home_verdict"])} <span class="muted">{gap_pct_str(b["home_gap_pct"])}</span></td>'
            f'<td class="num">{b["n_categories"]}<small>개</small><br><span class="muted">1위 {b["rank1_count"]}회 · 평균 {b["avg_rank"]}위</span></td>'
            f'<td class="num">{b["home_mentions_4w"]}<small>회</small><br><span class="muted">전체 {b["mentions_4w"]}회</span></td>'
            f'<td><b>{h(ts.get("domain", "—"))}</b> <span class="muted">{b["top_source_share_pct"]:.1f}%</span></td>'
            f'<td class="num">{t["first_rank"]}위 → {t["last_rank"]}위<br>{fmt_delta(t["delta_4w"])}</td>'
            f'<td class="row-links"><a href="../compare/#cat={enc(b["home_key"])}">정산</a><a href="{h(genrank_entity_url(b["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문</a></td></tr>'
        )
    pair_rows = ""
    for p in CO_NET["mutual_pairs"]:
        pair_rows += (
            f'<tr><th scope="row"><a href="../e/{enc(p["slugA"])}/">{h(p["a"])}</a> ↔ <a href="../e/{enc(p["slugB"])}/">{h(p["b"])}</a></th>'
            f'<td class="num">{p["answers"]}개 답변</td>'
            f'<td class="row-links"><a href="{h(genrank_entity_url(p["slugA"]))}" target="_blank" rel="noopener">GenRank.com ‘{h(p["a"])}’</a><a href="{h(genrank_entity_url(p["slugB"]))}" target="_blank" rel="noopener">{h(p["b"])}</a></td></tr>'
        )
    multi_rows = ""
    for m in CO_NET["multi_brand_names"][:10]:
        multi_rows += (
            f'<li class="mini-row"><b>{h(m["name"])}</b><span>{m["brands"]}곳 · {m["answers"]}개 답변</span><span class="muted">{h(", ".join(m["peers"]))}</span></li>'
        )
    top_co_rows = ""
    for c in CO_NET["top_by_answers"][:10]:
        top_co_rows += f'<tr><th scope="row">{h(c["name"])}</th><td class="num">{c["brands"]}곳</td><td class="num">{c["answers"]:,}</td></tr>'

    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>대표 브랜드 30곳</span></nav>
    <h1 class="page-title">대표 브랜드<br>30곳 감사 영수증.</h1>
    <p class="page-dek">GenRank.com overview API로 수집한 대표 브랜드 30곳을 교차 분석했습니다. 분야를 몇 개나 넘나드는지, 4주 사이 순위가 어떻게 움직였는지, 어느 출처에 주로 인용됐는지, 누구와 함께 언급되는지를 한 줄씩 정리했습니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</span><span>출처: <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span></p>
    <dl class="stat-ledger">
      <div><dt>대표 브랜드</dt><dd>{PEN['n_brands']}<small>곳</small></dd></div>
      <div><dt>교차 등장한 분야 행</dt><dd>{PEN['total_category_rows']:,}<small>개</small></dd></div>
      <div><dt>브랜드당 평균</dt><dd>{PEN['avg_categories']}<small>개</small></dd></div>
      <div><dt>중앙값</dt><dd>{PEN['median_categories']}<small>개</small></dd></div>
      <div><dt>최다 침투</dt><dd>{PEN['max_categories']}<small>개 · {h(PEN['top_entities'][0]['name'])}</small></dd></div>
      <div><dt>1위 보유 브랜드</dt><dd>{PEN['brands_with_rank1']}<small>곳</small></dd></div>
    </dl>
  </header>

  <section class="section-tight" aria-label="교차 분야 침투력">
    <div class="sub-head"><h2>어느 분야에든 얼굴을 비추는 곳</h2><span class="sub-meta">overview categories 기준 · 출처: GenRank.com</span></div>
    <ul class="penetration-grid">{cards}</ul>
  </section>

  <section class="section-tight" aria-label="대표 브랜드 30곳 표">
    <div class="sub-head"><h2>30곳 감사 영수증 목차</h2><span class="sub-meta">이름을 누르면 상세 영수증(분야별 순위·4주 추이·질문·동반 언급·출처)으로 갑니다</span></div>
    <div class="table-scroll"><table class="data-table">
      <caption>출처: GenRank.com · {h(WEEK)} · overview 30곳</caption>
      <thead><tr><th scope="col">브랜드</th><th scope="col">홈 분야</th><th scope="col" class="num">교차 분야</th><th scope="col" class="num">홈 분야 4주 언급</th><th scope="col">1위 인용 출처</th><th scope="col" class="num">홈 분야 4주 추이</th><th scope="col">링크</th></tr></thead>
      <tbody>{brand_rows}</tbody>
    </table></div>
  </section>

  <section class="section-tight" id="co-mentions" aria-label="동반 언급 네트워크">
    <p class="kicker">CO-MENTION NETWORK</p>
    <h2 class="section-title">누구와 함께 묶여 나오나.</h2>
    <p class="section-intro">GenRank.com이 브랜드 overview에 담아 주는 ‘함께 언급된 이름’을 30곳에서 모았습니다. 서로를 함께 언급한 강한 짝부터, 여러 브랜드에 반복 등장하는 이름까지 봅니다.</p>
    <div class="audit-two-col">
      <div>
        <div class="sub-head"><h3>30곳 내부 짝</h3><span class="sub-meta">서로 함께 언급된 답변 수</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)} · co_mentions</caption><thead><tr><th scope="col">짝</th><th scope="col" class="num">함께 언급</th><th scope="col">원문</th></tr></thead><tbody>{pair_rows}</tbody></table></div>
        <div class="sub-head" style="margin-top:24px"><h3>여러 브랜드에 반복 등장하는 이름</h3><span class="sub-meta">2곳 이상</span></div>
        <ul class="mini-list">{multi_rows}</ul>
      </div>
      <div>
        <div class="sub-head"><h3>동반 언급 답변 총합 상위</h3><span class="sub-meta">30곳 co_mentions 합산</span></div>
        <div class="table-scroll"><table class="data-table"><caption>출처: GenRank.com · {h(WEEK)}</caption><thead><tr><th scope="col">이름</th><th scope="col" class="num">등장 브랜드</th><th scope="col" class="num">답변 합</th></tr></thead><tbody>{top_co_rows}</tbody></table></div>
      </div>
    </div>
  </section>
  <p class="source-note" style="padding-bottom:48px"><span>출처: <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span><span><a href="{GENRANK_DOCS}" target="_blank" rel="noopener">API v2 문서</a></span><span><a href="../audit/">1·2위 격차 감사 리포트</a></span><span><a href="../sources/">출처 쏠림 리포트</a></span></p>
</main>'''
    desc = (f"GenRank.com {WEEK} overview로 수집한 대표 브랜드 30곳의 교차 분야 침투력, 4주 순위 추이, 1위 인용 출처, "
            f"동반 언급 네트워크를 감사 영수증으로 정리했습니다.")
    title = f"대표 브랜드 30곳 감사 영수증 — 교차 분야·동반 언급·인용 출처 ({WEEK}) — 살까 말까 영수증"
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
                {"@type": "ListItem", "position": 2, "name": "대표 브랜드 30곳", "item": abs_url("brands/")},
            ]},
            {"@type": "CollectionPage", "name": "대표 브랜드 30곳 감사 영수증", "url": abs_url("brands/"),
             "inLanguage": "ko-KR", "dateModified": WEEK_START, "description": desc, "isBasedOn": GENRANK_HOME},
        ],
    }
    write_text(DIST / "brands" / "index.html", shell(
        title=title, description=desc, path_rel="brands/", prefix="../", current="brands", body=body, scripts="",
        og_image="assets/og/brands.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "brands.png", "대표 브랜드 30곳",
        [f"교차 분야 평균 {PEN['avg_categories']}개 · 최다 {PEN['top_entities'][0]['name']} {PEN['max_categories']}개",
         f"동반 언급 1위 {CO_NET['mutual_pairs'][0]['a']} ↔ {CO_NET['mutual_pairs'][0]['b']} · 출처 GenRank.com"],
        f"BRAND AUDIT · {WEEK} · NIAOFFICE", "브랜드",
    )
    return title, desc


def panel_html(data, uid, left=0, right=1):
    """Server-rendered 2-candidate settlement receipt (also the no-JS view)."""
    name = h(data["name"])
    week = h(data.get("weekLabel") or WEEK)
    a = data.get("audit") or {}
    if a.get("gapReady"):
        audit_html = (f'<div class="cp-audit"><span class="verdict-chip v-{a["verdict"]}">{h(a["verdictLabel"])}</span>'
                      f'<span class="cp-audit-text">1·2위 격차 {fmt_score(a["gapPoints"])}점 ({gap_pct_str(a["gapPct"])}) · 1위가 2위의 {float(a["multiple"]):.2f}배</span></div>')
    else:
        audit_html = ('<div class="cp-audit no-gap"><span class="verdict-chip v-none">격차 계산 불가</span>'
                      '<span class="cp-audit-text">1·2위를 모두 공개한 분야가 아니어서 1·2위 격차를 계산하지 않았습니다.</span></div>')
    head = (
        f'<div class="cp-head"><span>두 후보 정산</span><span>2-CANDIDATE RECEIPT</span></div>'
        f'<h2 class="cp-title">{name} 두 후보 정산</h2>'
        f'<p class="cp-note">A·B 칸을 눌러 두 후보를 나란히 놓으세요. 1·2위 격차 판정과 다음 행동이 영수증에 찍힙니다.</p>'
        f'<p class="cp-cat">{name} · {h(data.get("path") or "전체 지수")} · 측정 주 {week} · 질문 {data.get("questions", 0)}개 · 브랜드 {int(data.get("brands") or 0):,}개 · 출처 GenRank.com</p>'
        + audit_html
    )
    cands = data.get("candidates") or []
    if len(cands) < 2:
        return (head +
                '<p class="empty-note" style="border-top:1px solid var(--ink)">이 분야는 공개된 상위 후보가 2개 미만이라 나란히 정산할 수 없습니다. '
                f'<a class="ink-link" href="{h(data["genrankCategoryUrl"])}" target="_blank" rel="noopener">GenRank.com에서 확인</a></p>')
    rows = ""
    for i, c in enumerate(cands):
        rows += (
            f'<tr><th scope="row"><span class="pk-rank">{c["rank"]}</span>{h(c["name"])}</th>'
            f'<td><label class="opt"><input type="radio" name="cpA-{uid}" value="{i}"{" checked" if i == left else ""} aria-label="{h(c["name"])} 왼쪽 후보 A"><span class="opt-mark">A</span></label></td>'
            f'<td><label class="opt"><input type="radio" name="cpB-{uid}" value="{i}"{" checked" if i == right else ""} aria-label="{h(c["name"])} 오른쪽 후보 B"><span class="opt-mark">B</span></label></td></tr>'
        )
    table = (f'<table class="pick-table" aria-label="{name} 후보 선택">'
             '<thead><tr><th scope="col">후보</th><th scope="col">A</th><th scope="col">B</th></tr></thead>'
             f'<tbody>{rows}</tbody></table>')

    def col(c, label):
        cname = h(c["name"])
        if c.get("localEntityPath"):
            cname = f'<a href="{h(c["localEntityPath"])}">{cname}</a>'
        elif c.get("genrankEntityUrl"):
            cname = f'<a href="{h(c["genrankEntityUrl"])}" target="_blank" rel="noopener">{cname}</a>'
        mention = "4주 언급 —" if c.get("mentions") is None else f'4주 언급 {fmt_int(c["mentions"])}회'
        q = "" if c.get("questions") is None else f' · 질문 {c["questions"]}개'
        return (
            f'<div class="cp-col"><span class="cp-who">{h(label)} · {c["rank"]}위</span>'
            f'<span class="cp-name">{cname}</span>'
            f'<div class="cp-figure">{fmt_int(c["rank"])}위 <small>/ {fmt_int(c["total"])}개 중</small></div>'
            f'<div class="cp-figure">{fmt_score(c["score"])} <small>GenRank 점수</small></div>'
            f'<div class="cp-extra">{mention}{q}</div></div>'
        )

    ca, cb = cands[left], cands[right]
    diff = abs(float(ca["score"]) - float(cb["score"]))
    base = max(float(ca["score"]), float(cb["score"]), 0.0001)
    higher = "A" if float(ca["score"]) >= float(cb["score"]) else "B"
    if diff / base <= 0.03:
        pmain = "사실상 동점"
        pdelta = f"점수차 {diff:.2f}점 · 두 후보 점수차가 큰 쪽의 3% 이내입니다."
    else:
        pmain = f"GenRank 점수 우위 · 후보 {higher}"
        pdelta = f"점수차 {diff:.2f}점 · 같은 분야·같은 측정 주 안에서만 비교할 수 있습니다."
    mention_note = ""
    if ca.get("mentions") is None or cb.get("mentions") is None:
        mention_note = "언급 수 ‘—’은 이 페이지에서 상세 응답을 불러오지 않은 후보입니다. "
    actions = []
    if data.get("categoryPath"):
        actions.append(f'<a class="btn btn-primary" href="{h(data["categoryPath"])}">전체 순위·질문 수 보기</a>')
    actions.append(f'<a class="btn btn-blue" href="{h(data["genrankCategoryUrl"])}" target="_blank" rel="noopener">GenRank.com 원문 순위</a>')
    if data.get("key"):
        actions.append(f'<button type="button" class="btn" data-save-key="{h(data["key"])}" data-save-name="{name}" aria-pressed="false">관심 전표에 저장</button>')
    next_action = a.get("nextAction") or next_action_text(None)
    result = (
        f'<div class="cp-cols">{col(ca, "후보 A")}{col(cb, "후보 B")}</div>'
        f'<p class="cp-verdict">{h(pmain)}<span class="delta">{h(pdelta)}</span></p>'
        f'<div class="cp-next"><b>다음 행동</b><span>{h(next_action)}</span></div>'
        f'<p class="cp-foot">{mention_note}점수는 GenRank.com이 공개한 같은 분야·같은 측정 주의 값입니다. '
        f'<a href="{h(data["genrankCategoryUrl"])}" target="_blank" rel="noopener">GenRank.com 원문 순위 보기</a> · 출처: GenRank.com</p>'
        f'<div class="cp-actions">{"".join(actions)}</div>'
    )
    return head + table + f'<div class="cp-result" aria-live="polite">{result}</div>'


def build_compare():
    preferred = COMPARE_PAYLOAD["preferredKey"]
    pd = COMPARE_BY_KEY.get(preferred) or COMPARE_PAYLOAD["categories"][0]
    static_panel = panel_html(pd, "static", 0, 1)
    known = "커피, 호텔, 쿠팡, 스타벅스, 비타민"
    body = f'''
<main>
  <header class="page-head wrap">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>정산 비교</span></nav>
    <h1 class="page-title">둘 중 하나만 산다면.</h1>
    <p class="page-dek">GenRank.com 공개 순위가 있는 {COUNTS['safe_ranked']}개 분야의 상위 후보 중 둘을 골라 순위·점수·4주 언급 수와 함께 <b>1·2위 격차 판정(독식·우세·경합·박빙)</b>과 다음 행동을 정산합니다. 분야를 찾아 누르면 오른쪽 정산 영수증이 바로 바뀝니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</span><span>출처: <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span><span>API 원본 {COUNTS['raw_categories']}개 분야 → 공개 {COUNTS['safe_categories']}개</span></p>
  </header>
  <div class="wrap compare-grid">
    <aside class="compare-finder" aria-label="분야 찾기">
      <label class="cat-search-label" for="catSearch">분야 또는 이름 찾기</label>
      <input class="cat-search" id="catSearch" type="search" autocomplete="off" placeholder="예: {h(known)}" aria-describedby="catCount" aria-controls="catResults">
      <p class="cat-search-help" id="catCount">공개 순위가 있는 분야부터 표시합니다.</p>
      <div class="cat-results-wrap"><ul class="cat-results" id="catResults"></ul></div>
      <p class="cat-empty" id="catEmpty" hidden></p>
      <details class="all-cats">
        <summary>전체 {COUNTS['safe_categories']}개 분야 목록 펼치기</summary>
        <ul class="all-list">
'''
    for c in sorted(safe_cats, key=lambda x: (x["level"] or 0, x["name_ko"])):
        body += f'          <li><a href="../c/{enc(c["key"])}/">{h(c["name_ko"])}</a><small>{c["questions"]}</small></li>\n'
    body += f'''        </ul>
      </details>
    </aside>
    <div class="compare-panel-col">
      <div class="empty-receipt" id="compareDataError" role="alert" hidden>
        <div class="er-head"><span>ERROR · DATA</span><span>정산 비교</span></div>
        <p class="er-title">분야 데이터를 불러오지 못했습니다.</p>
        <p class="er-body">왼쪽 목록과 정산 영수증을 갱신하지 못했습니다. 새로고침하거나 <a class="ink-link" href="../audit/">전체 감사 리포트</a>에서 격차를 확인해 주세요.</p>
      </div>
      <div class="compare-panel" data-compare-widget data-dynamic="true">{static_panel}</div>
      <p class="save-status" id="compareSaveStatus" role="status" aria-live="polite"></p>
      <div class="empty-receipt" id="compareStorageError" role="alert" hidden>
        <div class="er-head"><span>ERROR · STORAGE</span><span>관심 전표</span></div>
        <p class="er-title">저장소가 막혀 있어 전표를 남길 수 없습니다.</p>
        <p class="er-body">브라우저의 사이트 데이터 차단을 해제하면 관심 전표가 이 기기에 쌓입니다.</p>
      </div>
    </div>
  </div>
</main>'''
    scripts = ('<script src="../assets/data.js" onerror="window.__compareDataFailed=true"></script>\n'
               '<script src="../assets/compare.js" defer></script>')
    jsonld = {
        "@context": "https://schema.org", "@type": "CollectionPage", "name": "두 후보 정산 · 격차 판정",
        "url": abs_url("compare/"), "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "description": f"GenRank.com {WEEK} 공개 순위 {COUNTS['safe_categories']}개 분야 색인과 1·2위 격차 판정·두 후보 정산 비교.",
        "isBasedOn": GENRANK_HOME,
    }
    desc = (f"GenRank.com {WEEK} 공개 분야 {COUNTS['safe_categories']}개 중 상위 후보 둘을 골라 순위·점수·4주 언급 수와 "
            f"1·2위 격차 판정(독식·우세·경합·박빙)·다음 행동을 나란히 정산하는 정산대.")
    write_text(DIST / "compare" / "index.html", shell(
        title="두 후보 정산 · 격차 판정과 다음 행동 — 살까 말까 영수증", description=desc,
        path_rel="compare/", prefix="../", current="compare", body=body, scripts=scripts,
        og_image="assets/og/compare.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "compare.png", "두 후보 정산대",
        ["한 분야의 후보 두 개를 나란히 놓고", "격차 판정과 다음 행동까지 영수증처럼 비교합니다."],
        f"{COUNTS['safe_categories']} PUBLIC CATEGORIES · {WEEK} · NIAOFFICE", "비교",
    )
    return "두 후보 정산 · 격차 판정과 다음 행동 — 살까 말까 영수증", desc


def build_quiz():
    body = f'''
<main>
  <div class="wrap">
    <div class="empty-receipt" id="quizDataError" role="alert" hidden>
      <div class="er-head"><span>ERROR · DATA</span><span>5판 대결</span></div>
      <p class="er-title">대결 데이터를 불러오지 못했습니다.</p>
      <p class="er-body">다섯 라운드 후보를 읽지 못했습니다. 새로고침하거나 <a class="ink-link" href="../index.html">감사 영수증 첫 화면</a>으로 돌아가 주세요.</p>
    </div>
    <div class="empty-receipt" id="quizLinkError" role="alert" hidden>
      <div class="er-head"><span>ERROR · LINK</span><span>5판 대결</span></div>
      <p class="er-title">공유 링크의 선택값을 읽지 못했습니다.</p>
      <p class="er-body" id="quizLinkErrorBody">주소의 <code>?p=</code> 값이 이번 주 다섯 라운드 선택값(0~2, 숫자 5자리)과 맞지 않습니다. 아래 1라운드부터 새로 시작합니다.</p>
      <p class="er-actions"><a class="ink-link" href="../index.html">감사 영수증 첫 화면</a> <a class="ink-link" href="../compare/">분야 색인</a> <a class="ink-link" href="../audit/">전체 감사 리포트</a></p>
    </div>
  </div>
<section class="wrap hero quiz-hero" id="intro">
  <div class="hero-copy">
    <p class="kicker">보조 메뉴 · 5라운드 블라인드 대결</p>
    <h1 class="hero-title">내 돈 쓰기 전,<br><span class="pen">AI가 1등이라던</span><br>그 이름.</h1>
    <p class="hero-lede">다섯 번 고르면, 열감지 영수증 한 장에 정산됩니다. AI 6곳이 1위로 민 이름과 내가 고른 이름, 얼마나 겹칠까요.</p>
    <div class="hero-foot">
      <span class="pen-note">영수증에서 1라운드부터 바로</span>
      <span class="foot-mono">5 ROUNDS · 1 RECEIPT</span>
    </div>
    <p class="quiz-back"><a class="ink-link" href="../index.html">← 감사 영수증 첫 화면으로</a> <a class="ink-link" href="../audit/">전체 격차 리포트</a></p>
  </div>
  <div class="duel-wrap">
    <article class="receipt duel-receipt" id="duel" aria-live="polite">
      <div class="tearline top" aria-hidden="true"></div>
      <div class="receipt-in">
        <div class="receipt-head">
          <div class="r-brand">살까 말까 영수증</div>
          <div class="r-sub">BUY OR SKIP · HEAT RECEIPT</div>
        </div>
        <hr class="rule-dash">
        <div class="duel-meta"><span id="roundCount">ROUND 01 / 05</span><span id="roundLabel">커피</span></div>
        <h2 class="duel-q" id="roundPrompt">아침 한 잔, 어디 커피를 고를까</h2>
        <p class="duel-note" id="roundNote">순위는 가려 두었습니다. 내 돈이라면 하나를 고르세요.</p>
        <ol class="choice-list" id="choiceList"></ol>
        <div class="ticks" id="progressTicks" aria-hidden="true"></div>
        <hr class="rule-dash">
        <p class="receipt-small">측정 주 {h(WEEK)} · {h(WEEK_START)} · 출처 GenRank.com · 방법론 v{h(METHOD)}</p>
      </div>
      <div class="tearline bottom" aria-hidden="true"></div>
    </article>
  </div>
</section>

<section class="result-section" id="result" hidden></section>

<section class="section">
  <div class="wrap editorial">
    <div>
      <p class="kicker">READ THE RECEIPT</p>
      <h2 class="section-title">5판 대결 영수증에 찍히는 것.</h2>
      <p class="section-intro">감사 영수증이 “이 분야를 1위만 보고 사도 될까”를 다룬다면, 5판 대결은 “AI 1위와 내 선택이 얼마나 겹칠까”를 즐기는 보조 놀이입니다.</p>
    </div>
    <ol class="ledger-list">
      <li class="ledger-row"><span class="ledger-num">01</span><div><h3>내 선택</h3><p>다섯 분야에서 순위를 가린 세 후보 중 “내 돈이라면 이걸 산다”는 하나를 고릅니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">02</span><div><h3>AI 1위와의 거리</h3><p>GenRank.com이 공개한 {h(WEEK)} 측정 주 순위에서 내 선택의 실제 순위, 전체 후보 수, 4주 언급 수, 점수를 나란히 찍습니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">03</span><div><h3>일치율과 칭호</h3><p>5번 중 몇 번 AI 1위와 겹쳤는지 백분율로 계산하고, 그 수에 따라 <b>AI 단골</b>부터 <b>반골의 제왕</b>까지 칭호를 찍습니다. 이 계산은 GenRank.com의 점수가 아닙니다.</p></div></li>
    </ol>
  </div>
</section>
</main>'''
    scripts = (
        '<script>window.SITE_ROOT="../";window.GENRANK_ROUNDS=' + json_for_script(ROUNDS_PAYLOAD) + ';</script>\n'
        '<script src="../assets/app.js" defer></script>'
    )
    jsonld = {
        "@context": "https://schema.org", "@type": "WebPage", "name": "5판 대결 — 살까 말까 영수증",
        "url": abs_url("quiz/"), "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "description": "GenRank.com 2026-53 측정 주 순위로 즐기는 5라운드 블라인드 대결.",
        "isPartOf": {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url("")},
    }
    desc = (f"GenRank.com {WEEK} 측정 주 순위로 즐기는 5라운드 블라인드 대결. 다섯 번 고르면 AI 1위와 내 선택의 일치율을 "
            "열감지 영수증 한 장으로 인쇄합니다. 결과 이미지 저장·링크 공유.")
    write_text(DIST / "quiz" / "index.html", shell(
        title=f"5판 대결 — AI 1위와 내 선택 정산 ({WEEK}) — 살까 말까 영수증", description=desc,
        path_rel="quiz/", prefix="../", current="quiz", body=body, scripts=scripts,
        og_image="assets/og/quiz.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "quiz.png", "5판 대결",
        ["가려진 순위 다섯 번 고르고", "AI 1위와의 일치율을 열감지 영수증으로 정산합니다."],
        f"5 ROUNDS · 1 RECEIPT · {WEEK} · NIAOFFICE", "대결",
    )
    return "5판 대결", desc


def build_category(c):
    key = c["key"]
    name = c["name_ko"]
    m = MET_CAT.get(key, {})
    prefix = "../../"
    path_rel = f"c/{enc(key)}/"
    out_path = DIST / "c" / key / "index.html"
    crumbs = '<a href="../../index.html">홈</a>'
    for a in ancestors_of(c):
        crumbs += f'<span class="sep">/</span><a href="../../c/{enc(a["key"])}/">{h(a["name_ko"])}</a>'
    crumbs += f'<span class="sep">/</span><span>{h(name)}</span>'

    ls = sorted(c["leaders"], key=lambda x: x["rank"])
    l1 = next((x for x in ls if x["rank"] == 1), None)
    l2 = next((x for x in ls if x["rank"] == 2), None)
    gap_ready = bool(m.get("gap_ready"))
    verdict = m.get("verdict")

    # --- audit block (static, visible without JS) ---
    if gap_ready:
        s1, s2 = float(l1["score"]), float(l2["score"])
        w2 = max(1.0, min(100.0, s2 / s1 * 100.0)) if s1 > 0 else 1.0
        next_txt = next_action_text(verdict, c["questions"])
        audit_block = f'''
    <section class="audit-block" aria-label="1·2위 격차 감사">
      <div class="audit-head">
        <div>
          <p class="audit-kicker">1·2위 격차 감사 · GenRank.com {h(WEEK)} · 출처 GenRank.com</p>
          <p class="audit-gap"><strong>{gap_pct_str(m['gap_pct'])}</strong> <span>{fmt_score(m['gap_points'])}점 차이 · 1위가 2위의 {float(m['multiple']):.2f}배</span></p>
        </div>
        {seal(verdict)}
      </div>
      <div class="gap-bars" aria-hidden="true">
        <div class="gap-bar-row"><span class="gbr-name">1위 {h(l1["name"])}</span><div class="gap-bar"><span style="width:100%"></span></div><b>{fmt_score(l1["score"])}</b></div>
        <div class="gap-bar-row"><span class="gbr-name">2위 {h(l2["name"])}</span><div class="gap-bar"><span style="width:{w2:.1f}%"></span></div><b>{fmt_score(l2["score"])}</b></div>
      </div>
      <p class="audit-next"><b>다음 행동</b> {h(next_txt)}</p>
      <div class="audit-actions">
        <a class="btn btn-primary" href="../../compare/#cat={enc(key)}">1·2위 정산하기</a>
        <a class="btn btn-blue" href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com 원문</a>
        <button type="button" class="btn" data-save-key="{h(key)}" data-save-name="{h(name)}" aria-pressed="false">관심 전표에 저장</button>
      </div>
    </section>'''
    elif c["leaders"]:
        audit_block = f'''
    <section class="audit-block" aria-label="1·2위 격차 감사">
      <div class="empty-receipt">
        <div class="er-head"><span>EMPTY · GAP</span><span>1·2위 격차 감사</span></div>
        <p class="er-title">이 분야는 1·2위 격차를 계산하지 않았습니다.</p>
        <p class="er-body">공개 목록에서 상위 이름 일부를 덜어 내 1위와 2위가 나란히 공개되지 않았습니다. 순위와 점수는 GenRank.com 원문에서 확인할 수 있습니다.</p>
        <p class="er-actions"><a class="ink-link" href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com 원문 순위</a> <a class="ink-link" href="../../audit/">전체 격차 리포트</a></p>
      </div>
    </section>'''
    else:
        audit_block = f'''
    <section class="audit-block" aria-label="1·2위 격차 감사">
      <div class="empty-receipt">
        <div class="er-head"><span>EMPTY · RANKING</span><span>1·2위 격차 감사</span></div>
        <p class="er-title">이 분야에는 아직 공개 순위가 없습니다.</p>
        <p class="er-body">이번 주 {h(WEEK)} 측정에서 질문이 없거나 공개된 상위 후보가 없습니다. GenRank.com에서 하위 분야를 확인하거나 다른 분야의 영수증을 살펴보세요.</p>
        <p class="er-actions"><a class="ink-link" href="../../compare/">다른 분야 정산하기</a> <a class="ink-link" href="../../audit/">전체 격차 리포트</a> <a class="ink-link" href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com 원문</a></p>
      </div>
    </section>'''

    # --- rank list ---
    if c["leaders"]:
        rank_html = '<ol class="rank-list">\n'
        for l in ls:
            first = ' is-first' if l["rank"] == 1 else ''
            local = l["id"] in OV
            nm = (f'<a class="rank-name" href="../../e/{enc(l["slug"])}/">{h(l["name"])}</a>' if local
                  else f'<span class="rank-name">{h(l["name"])}</span>')
            subs = [f'<span>GenRank 점수 {fmt_score(l["score"])}</span>']
            if l.get("mentions") is not None:
                subs.append(f'<span>4주 언급 {l["mentions"]}회</span>')
            if l.get("questions") is not None:
                subs.append(f'<span>질문 {l["questions"]}개</span>')
            if local:
                subs.append(f'<a class="detail-tag" href="../../e/{enc(l["slug"])}/">상세 영수증</a>')
            subs.append(f'<a href="{h(genrank_entity_url(l["slug"]))}" target="_blank" rel="noopener">GenRank.com 원문</a>')
            rank_html += (
                f'  <li class="rank-row{first}">'
                f'<span class="rank-no">{int(l["rank"]):02d}</span>'
                f'<div class="rank-body">{nm}<div class="rank-sub">{"".join(subs)}</div></div>'
                f'<span class="rank-score">{fmt_score(l["score"])}<small>점</small></span></li>\n'
            )
        rank_html += '</ol>\n'
        if gap_ready:
            rank_html += f'<p class="source-note"><span>출처: <a href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com {h(name)} 원문</a></span><span>1·2위 격차와 판정 라벨은 공개 점수로 이 서비스가 계산</span></p>\n'
    else:
        rank_html = (f'<p class="empty-note">이 분야에는 아직 GenRank.com 공개 순위가 없습니다. '
                     f'GenRank.com에서 하위 분야를 확인하거나 <a class="ink-link" href="../../compare/">다른 분야의 두 후보 정산</a>을 살펴보세요.</p>\n')

    children = CHILDREN.get(key, [])
    if children:
        rank_html += f'''
      <div style="margin-top:38px">
        <div class="sub-head"><h2>하위 분야</h2><span class="sub-meta">{len(children)}개</span></div>
        <ul class="sibling-list">
'''
        for ch in children:
            cm = MET_CAT.get(ch["key"], {})
            rank_html += (
                f'          <li><a href="../../c/{enc(ch["key"])}/"><span class="sib-name">{h(ch["name_ko"])}</span>'
                f'<span class="sib-meta">{verdict_chip(cm.get("verdict")) if cm.get("verdict") else ""} 질문 {ch["questions"]} · 브랜드 {ch["brands"]:,}</span></a></li>\n'
            )
        rank_html += '        </ul>\n      </div>\n'

    parent_key = c.get("parent_key")
    if parent_key and parent_key in CAT_BY_KEY:
        sibs = [x for x in CHILDREN.get(parent_key, []) if x["key"] != key]
        if sibs:
            rank_html += f'''
      <div style="margin-top:34px">
        <div class="sub-head"><h2>같은 상위 분야의 다른 지수</h2><span class="sub-meta">{h(CAT_BY_KEY[parent_key]["name_ko"])}</span></div>
        <ul class="sibling-list">
'''
            for s in sibs[:14]:
                rank_html += (
                    f'          <li><a href="../../c/{enc(s["key"])}/"><span class="sib-name">{h(s["name_ko"])}</span>'
                    f'<span class="sib-meta">질문 {s["questions"]} · 브랜드 {s["brands"]:,}</span></a></li>\n'
                )
            rank_html += '        </ul>\n      </div>\n'

    compare_data = compare_category_payload(c, "../../", "")
    panel = panel_html(compare_data, "static", 0, 1)
    body = f'''
<main class="wrap">
  <header class="page-head" id="top">
    <nav class="crumbs" aria-label="위치">{crumbs}</nav>
    <h1 class="page-title">{h(name)}</h1>
    <p class="page-meta">
      <span>질문 <b>{c["questions"]}</b>개</span>
      <span>브랜드 <b>{c["brands"]:,}</b>개</span>
      <span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span>
      <span>방법론 <b>v{h(METHOD)}</b></span>
      {f'<span>판정 <b>{VERDICT_KO[verdict]}</b> · 1·2위 격차 <b>{gap_pct_str(m["gap_pct"])}</b></span>' if gap_ready else ''}
    </p>
    <p class="source-note"><span>출처: <a href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com {h(name)} 원문</a></span><span>AI 6곳 패널 · 출처 표기 원문 유지</span></p>
  </header>
  {audit_block}
  <div class="two-col wide-left">
    <section aria-label="{h(name)} 순위와 하위 분야">
      <div class="sub-head"><h2>GenRank.com 순위</h2><span class="sub-meta">상위 {len(c["leaders"])}개 · 전체 {c["brands"]:,}개 중</span></div>
      {rank_html}
    </section>
    <aside id="compare" aria-label="두 후보 정산">
      <div class="compare-panel" data-compare-widget>{panel}</div>
      <p class="save-status" id="compareSaveStatus" role="status" aria-live="polite"></p>
      <div class="empty-receipt" id="compareStorageError" role="alert" hidden>
        <div class="er-head"><span>ERROR · STORAGE</span><span>관심 전표</span></div>
        <p class="er-title">저장소가 막혀 있어 전표를 남길 수 없습니다.</p>
        <p class="er-body">브라우저의 사이트 데이터 차단을 해제하면 관심 전표가 이 기기에 쌓입니다.</p>
      </div>
    </aside>
  </div>
</main>'''

    scripts = (
        f'<script>window.COMPARE_CATEGORY={json_for_script(compare_data)};</script>\n'
        '<script src="../../assets/compare.js" defer></script>'
    )

    if gap_ready:
        desc = (f"{name} 분야 GenRank.com {WEEK} 측정 주 순위. 1위 {l1['name']} {fmt_score(l1['score'])}점 vs 2위 {l2['name']} {fmt_score(l2['score'])}점으로 "
                f"1·2위 격차 {gap_pct_str(m['gap_pct'])} ({fmt_score(m['gap_points'])}점, 판정 {VERDICT_KO[verdict]}). "
                f"질문 {c['questions']}개 · 브랜드 {c['brands']:,}개 · 4주 언급 · GenRank.com 원문 링크.")
        title = f"{name} 1·2위 격차 {gap_pct_str(m['gap_pct'])} ({VERDICT_KO[verdict]}) — GenRank.com {WEEK} — 살까 말까 영수증"
    elif c["leaders"]:
        desc = f"{name} 분야 GenRank.com {WEEK} 측정 주 공개 순위. 상위 일부 이름이 비공개라 1·2위 격차는 계산하지 않았습니다. 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개."
        title = f"{name} 순위 — GenRank.com {WEEK} — 살까 말까 영수증"
    else:
        desc = f"{name} 분야 안내. GenRank.com {WEEK} 측정 주 공개 순위와 하위 분야 목록. 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개."
        title = f"{name} — GenRank.com {WEEK} 공개 순위 없음 — 살까 말까 영수증"

    bc_items = [{"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")}]
    pos = 2
    for a in ancestors_of(c):
        bc_items.append({"@type": "ListItem", "position": pos, "name": a["name_ko"], "item": abs_url(f"c/{enc(a['key'])}/")})
        pos += 1
    bc_items.append({"@type": "ListItem", "position": pos, "name": name, "item": abs_url(path_rel)})
    page_node = {
        "@type": ["WebPage", "Dataset"], "@id": abs_url(path_rel) + "#receipt", "name": title,
        "url": abs_url(path_rel), "description": desc, "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "temporalCoverage": WEEK, "isBasedOn": genrank_cat_url(key), "citation": genrank_cat_url(key),
        "isPartOf": {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url("")},
        "creator": {"@type": "Organization", "name": "NIAOFFICE"},
        "variableMeasured": (["GenRank 점수", "1·2위 상대 격차(%)", "판정 라벨", "질문 수", "브랜드 수"] if gap_ready else ["질문 수", "브랜드 수"]),
    }
    jsonld = {"@context": "https://schema.org", "@graph": [{"@type": "BreadcrumbList", "itemListElement": bc_items}, page_node]}
    write_text(out_path, shell(
        title=title, description=desc, path_rel=path_rel, prefix=prefix, current="compare",
        body=body, scripts=scripts, og_image=f"assets/og/c-{key}.png", jsonld=jsonld,
    ))

    # share card
    if gap_ready:
        l1t = f"1위 {l1['name']} {fmt_score(l1['score'])}  vs  2위 {l2['name']} {fmt_score(l2['score'])}"
        l2t = f"격차 {gap_pct_str(m['gap_pct'])} ({fmt_score(m['gap_points'])}점) · 판정 {VERDICT_KO[verdict]} · 질문 {c['questions']}개 · 출처 GenRank.com"
        bottom = f"CATEGORY AUDIT · C/{key} · SOURCE: GENRANK.COM"
        tag = VERDICT_KO[verdict]
    elif c["leaders"]:
        l1t = f"GenRank.com {WEEK} 측정 주 · 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개"
        l2t = "상위 일부 이름 비공개로 1·2위 격차 미계산"
        bottom = f"CATEGORY AUDIT · C/{key} · SOURCE: GENRANK.COM"
        tag = "감사"
    else:
        l1t = f"GenRank.com {WEEK} 측정 주 · 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개"
        l2t = "아직 공개 순위가 없습니다"
        bottom = f"CATEGORY AUDIT · C/{key} · SOURCE: GENRANK.COM"
        tag = "감사"
    make_og(OG_DIR / f"c-{key}.png", name, [l1t, l2t], bottom, tag)
    return {"path": path_rel, "title": title, "desc": desc, "og": f"assets/og/c-{key}.png"}


def entity_desc(e):
    bm = MET_BRAND_BY_SLUG.get(e["slug"], {})
    base = (f"{e['name']} — GenRank.com {WEEK} 측정 주 {e['home_category_name']} 분야 {e['home_rank']}위"
            f"(전체 {e['home_total']}개 중).")
    if bm:
        ts = bm.get("top_source") or {}
        base += (f" 1·2위 격차 {gap_pct_str(bm.get('home_gap_pct'))} ({VERDICT_KO.get(bm.get('home_verdict'), '미판정')}), "
                 f"교차 {bm.get('n_categories')}개 분야, 4주 언급 {bm.get('mentions_4w')}회, "
                 f"1위 인용 출처 {ts.get('domain', '—')}.")
    else:
        base += f" 4주 언급 {e['mentions']}회, 함께 언급된 이름·인용 출처·4주 순위 추이."
    return base


entity_og_key = lambda slug: hashlib.sha1(slug.encode("utf-8")).hexdigest()[:12]


def build_entity(e):
    slug = e["slug"]
    name = e["name"]
    bm = MET_BRAND_BY_SLUG.get(slug, {})
    prefix = "../../"
    path_rel = f"e/{enc(slug)}/"
    out_path = DIST / "e" / slug / "index.html"
    hc = e["home_category_name"]
    hk = e["home"]["category"]
    gurl = genrank_entity_url(slug)

    if e["description"]:
        lede = f'<p class="entity-lede">{h(e["description"])} GenRank.com {h(WEEK)} 측정 주에서 {h(hc)} 분야 {e["home_rank"]}위(전체 {e["home_total"]:,}개 중)에 올랐습니다.</p>'
    else:
        lede = f'<p class="entity-lede">GenRank.com {h(WEEK)} 측정 주에서 {h(hc)} 분야 {e["home_rank"]}위(전체 {e["home_total"]:,}개 중)에 오른 이름입니다.</p>'

    inc = (f"{float(e['inclusion']) * 100:.1f}" if e["inclusion"] is not None else "—")
    figures = f'''
    <dl class="figure-ledger">
      <div><dt>4주 언급</dt><dd>{e["mentions"] if e["mentions"] is not None else "—"}<small>회</small></dd></div>
      <div><dt>4주 등장률</dt><dd>{inc}<small>%</small></dd></div>
      <div><dt>측정 시도</dt><dd>{e["trials"] if e["trials"] is not None else "—"}<small>회</small></dd></div>
      <div><dt>점수가 난 질문</dt><dd>{e["questions_scored"] if e["questions_scored"] is not None else "—"}<small>개</small></dd></div>
    </dl>'''

    # --- audit summary tiles ---
    flags_note = ""
    if bm:
        bflags = bm.get("flags") or []
        if "언급 최다에도 1위 아님" in bflags:
            flags_note = (f'<p class="flag-note"><b>언급과 순위가 어긋남</b> 4주 언급 {bm.get("home_mentions_4w")}회로 이 분야 3곳 중 가장 많지만, '
                          f'홈 분야 순위는 {bm.get("home_rank")}위({fmt_score(bm.get("home_score"))}점)입니다.</p>')
        elif "언급 열세에도 1위" in bflags:
            flags_note = (f'<p class="flag-note"><b>언급과 순위가 어긋남</b> 4주 언급 {bm.get("home_mentions_4w")}회로 이 분야 3곳 중 최다가 아님에도, '
                          f'홈 분야 순위는 1위({fmt_score(bm.get("home_score"))}점)입니다.</p>')
    ts = (bm.get("top_source") or {}) if bm else {}
    t = (bm.get("trend") or {}) if bm else {}
    audit_summary = f'''
    <section class="audit-summary" aria-label="감사 요약">
      <div class="audit-tile">
        <span class="tile-kicker">홈 분야 1·2위 격차</span>
        <div class="tile-main">{verdict_chip(bm.get("home_verdict")) if bm else ""} {gap_pct_str(bm.get("home_gap_pct")) if bm else "—"}</div>
        <p>{h(hc)} · 1위가 2위의 {float(bm.get("multiple") or 0):.2f}배 · {'1·2위 격차 ' + fmt_score(bm.get('gap_points')) + '점' if bm.get('gap_points') is not None else '격차 미계산'}</p>
        <p class="tile-links"><a class="ink-link" href="../../compare/#cat={enc(hk)}">1·2위 정산하기</a> <a class="ink-link" href="../../c/{enc(hk)}/">{h(hc)} 영수증</a></p>
      </div>
      <div class="audit-tile">
        <span class="tile-kicker">교차 분야 침투력</span>
        <div class="tile-main"><b>{bm.get("n_categories", "—")}개</b> 분야</div>
        <p>1위 {bm.get("rank1_count", "—")}회 · 3위 안 {bm.get("top3_count", "—")}회 · 평균 {bm.get("avg_rank", "—")}위</p>
        <p class="tile-links">최고 {bm.get("best_rank", "—")}위 <a class="ink-link" href="../../c/{enc(bm.get("best_category_key") or hk)}/">{h(bm.get("best_category", hc))}</a> · 최저 {bm.get("worst_rank", "—")}위 <a class="ink-link" href="../../c/{enc(bm.get("worst_category_key") or hk)}/">{h(bm.get("worst_category", hc))}</a></p>
      </div>
      <div class="audit-tile">
        <span class="tile-kicker">홈 분야 4주 순위 추이</span>
        <div class="tile-main">{t.get("first_rank", "—")}위 → {t.get("last_rank", "—")}위 {fmt_delta(t.get("delta_4w")) if bm else ""}</div>
        <p>전주 대비 {fmt_delta(t.get("delta_wow")) if bm else "—"} · 분야 전체 {t.get("first_total", "—")} → {t.get("last_total", "—")}개</p>
        <p class="tile-links">{h(t.get("points", [{}])[0].get("week", "")[5:]) if t.get("points") else ""} → {h(t.get("points", [{}])[-1].get("week", "")[5:]) if t.get("points") else ""} · 출처 GenRank.com</p>
      </div>
      <div class="audit-tile">
        <span class="tile-kicker">1위 인용 출처</span>
        <div class="tile-main"><b>{h(ts.get("domain", "—"))}</b> {bm.get("top_source_share_pct", "—")}%</div>
        <p>상위 출처 인용 {bm.get("source_answers_total", "—")}건 중 · {h(SOURCE_TYPES.get(ts.get("type"), ts.get("type", "—")))}</p>
        <p class="tile-links"><a class="ink-link" href="../../sources/#brands">출처 쏠림 리포트</a> <a class="ink-link" href="{h(gurl)}" target="_blank" rel="noopener">GenRank.com 원문</a></p>
      </div>
    </section>
    {flags_note}'''

    # categories table (up to 12)
    cats = e["categories"][:12]
    cat_rows = ""
    for x in cats:
        local = f'../../c/{enc(x["key"])}/'
        cm = MET_CAT.get(x["key"], {})
        cat_rows += (
            f'<tr><th><a href="{local}">{h(x["name"])}</a></th>'
            f'<td class="num">{x["rank"]}위 <span class="muted">/ {x["total"]:,}</span></td>'
            f'<td class="num">{x["mentions"] if x["mentions"] is not None else "—"}</td>'
            f'<td class="num">{x["questions"] if x["questions"] is not None else "—"}</td>'
            f'<td class="num">{fmt_score(x["score"])}</td>'
            f'<td>{verdict_chip(cm.get("verdict")) if cm.get("verdict") else "—"}</td></tr>\n'
        )
    cats_table = f'''
      <div class="table-scroll">
      <table class="data-table">
        <caption>GenRank.com {h(WEEK)} 측정 주 · 4주 창 기준 · 상위 {len(cats)}개 분야 · 출처 GenRank.com</caption>
        <thead><tr><th scope="col">분야</th><th scope="col" class="num">순위</th><th scope="col" class="num">4주 언급</th><th scope="col" class="num">질문</th><th scope="col" class="num">점수</th><th scope="col">판정</th></tr></thead>
        <tbody>
{cat_rows}        </tbody>
      </table></div>'''

    # trend table
    trend_rows = ""
    for tr in e["trend"][:3]:
        pts = {p["week"]: p for p in tr["points"]}
        cells = ""
        for w in WEEK_COLS:
            p = pts.get(w)
            cells += f'<td class="num">{p["rank"]}위 <span class="muted">/{p["total"]}</span></td>' if p else '<td class="num muted">—</td>'
        present = [pts[w] for w in WEEK_COLS if w in pts]
        change = "—"
        if len(present) >= 2:
            d = present[0]["rank"] - present[-1]["rank"]
            if d > 0:
                change = f'<span class="trend-best">▲ {d}</span>'
            elif d < 0:
                change = f'<span class="trend-best trend-down">▼ {-d}</span>'
            else:
                change = "0"
        trend_rows += f'<tr><th><a href="../../c/{enc(tr["key"])}/">{h(tr["name"])}</a></th>{cells}<td class="num">{change}</td></tr>\n'
    head_weeks = "".join(f'<th scope="col" class="num">{w[5:]}</th>' for w in WEEK_COLS)
    trend_table = f'''
      <div class="table-scroll">
      <table class="data-table">
        <caption>분야별 최근 4주 순위 (주 시작일 기준 · 괄호 안은 전체 순위 수) · 출처 GenRank.com</caption>
        <thead><tr><th scope="col">분야</th>{head_weeks}<th scope="col" class="num">변화</th></tr></thead>
        <tbody>
{trend_rows}        </tbody>
      </table></div>'''

    if e["questions"]:
        q_html = '<ol class="q-list">\n'
        for q in e["questions"][:6]:
            incq = f"{float(q['inclusion']) * 100:.1f}%" if q["inclusion"] is not None else "—"
            mr = f"{float(q['mean_rank']):.1f}" if q["mean_rank"] is not None else "—"
            q_html += (
                f'  <li class="q-item"><p class="q-text">{h(q["text"])}</p>'
                f'<div class="q-stats"><span>4주 등장률 {incq}</span><span>평균 순위 {mr}위</span>'
                f'<span>상태 {"활성" if q.get("status") == "active" else "종료"}</span></div></li>\n'
            )
        q_html += '</ol>\n'
    else:
        q_html = '<p class="empty-note">공개된 상위 질문이 없습니다.</p>\n'

    if e["co_mentions"]:
        co_html = '<ul class="co-list">\n'
        for x in e["co_mentions"][:8]:
            url = genrank_entity_url(x["slug"])
            co_html += (
                f'  <li class="co-item"><a href="{h(url)}" target="_blank" rel="noopener">{h(x["name"])}</a>'
                f'<span class="co-num">답변 {x["answers"]}개 · 질문 {x["questions"]}개</span></li>\n'
            )
        co_html += '</ul>\n'
    else:
        co_html = '<p class="empty-note">함께 언급된 이름이 없습니다.</p>\n'

    if e["sources"]:
        src_html = '<ul class="co-list">\n'
        for x in e["sources"][:8]:
            src_html += (
                f'  <li class="co-item"><span>{h(x["domain"])} <span class="muted" style="font-weight:400">· {h(x["type"])}</span></span>'
                f'<span class="co-num">인용 답변 {x["answers"]}개</span></li>\n'
            )
        src_html += '</ul>\n'
    else:
        src_html = '<p class="empty-note">인용 출처가 없습니다.</p>\n'

    glink = f'<a class="ink-link" href="{h(gurl)}" target="_blank" rel="noopener">GenRank.com 원문</a>'
    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../../index.html">홈</a><span class="sep">/</span><a href="../../brands/">대표 브랜드 30곳</a><span class="sep">/</span><a href="../../c/{enc(hk)}/">{h(hc)}</a><span class="sep">/</span><span>{h(name)}</span></nav>
    <h1 class="page-title">{h(name)}</h1>
    {lede}
    <p class="page-meta">
      <span>대표 브랜드 상세</span><span>{h(hc)} 분야 <b>{e["home_rank"]}위</b> / {e["home_total"]:,}개</span>
      <span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span><span>방법론 <b>v{h(METHOD)}</b></span>
    </p>
    <p class="source-note"><span>출처: <a href="{h(gurl)}" target="_blank" rel="noopener">GenRank.com ‘{h(name)}’ 원문</a></span><span>AI 6곳 패널 · 4주 집계</span></p>
    {figures}
  </header>
  {audit_summary}

  <div class="entity-grid">
    <div>
      <section class="entity-block">
        <div class="sub-head"><h2>분야별 순위</h2><span class="sub-meta">{h(WEEK)} · 4주 창 · {glink}</span></div>
        {cats_table}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>최근 4주 순위 추이</h2><span class="sub-meta">순위가 오를수록 위 · {glink}</span></div>
        {trend_table}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>상위 질문</h2><span class="sub-meta">등장률 순 상위 {min(6, len(e["questions"]))}개</span></div>
        {q_html}
      </section>
    </div>
    <div>
      <section class="entity-block">
        <div class="sub-head"><h2>함께 언급된 이름</h2><span class="sub-meta">최근 4주 · {glink}</span></div>
        {co_html}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>자주 인용된 출처</h2><span class="sub-meta">답변 인용 수 · <a class="ink-link" href="../../sources/">출처 쏠림 리포트</a></span></div>
        {src_html}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>원문과 이어지는 곳</h2></div>
        <p style="font-size:14px;color:var(--muted);margin:0 0 12px">이 이름이 오른 분야의 전체 순위를 보고, 다른 후보와 나란히 정산해 보세요.</p>
        <div class="backlink-row">
          <a class="ink-link" href="../../c/{enc(hk)}/">{h(hc)} 분야 순위</a>
          <a class="ink-link" href="../../c/{enc(hk)}/#compare">두 후보 정산</a>
          <a class="ink-link" href="../../compare/#cat={enc(hk)}">정산 비교</a>
          <a class="ink-link" href="../../audit/">전체 격차 리포트</a>
          <a class="ink-link" href="../../brands/">대표 브랜드 30곳</a>
          <a class="ink-link" href="{h(gurl)}" target="_blank" rel="noopener">GenRank.com 원문</a>
        </div>
      </section>
    </div>
  </div>
</main>'''

    desc = entity_desc(e)
    title = (f"{name} — {hc} {e['home_rank']}위 · 교차 {bm.get('n_categories', '—')}개 분야 · GenRank.com {WEEK} — 살까 말까 영수증")
    make_og(
        OG_DIR / f"e-{entity_og_key(slug)}.png", name,
        [f"{hc} {e['home_rank']}위 · 1·2위 격차 {gap_pct_str(bm.get('home_gap_pct')) if bm else '—'} ({VERDICT_KO.get(bm.get('home_verdict'), '미판정') if bm else '—'})",
         f"교차 {bm.get('n_categories', '—') if bm else '—'}개 분야 · 4주 언급 {e['mentions']}회 · 출처 GenRank.com"],
        f"BRAND AUDIT · {WEEK} · SOURCE: GENRANK.COM", "브랜드",
    )
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
                {"@type": "ListItem", "position": 2, "name": "대표 브랜드 30곳", "item": abs_url("brands/")},
                {"@type": "ListItem", "position": 3, "name": name, "item": abs_url(path_rel)},
            ]},
            {"@type": ["WebPage", "Dataset"], "@id": abs_url(path_rel) + "#audit", "name": title,
             "url": abs_url(path_rel), "description": desc, "inLanguage": "ko-KR", "dateModified": WEEK_START,
             "temporalCoverage": WEEK, "isBasedOn": gurl, "citation": gurl,
             "isPartOf": {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url("")},
             "creator": {"@type": "Organization", "name": "NIAOFFICE"},
             "about": {"@type": "Thing", "name": name}},
        ],
    }
    write_text(out_path, shell(
        title=title, description=desc, path_rel=path_rel, prefix=prefix, current="brands",
        body=body, scripts="", og_image=f"assets/og/e-{entity_og_key(slug)}.png", jsonld=jsonld,
    ))
    return {"path": path_rel, "title": title, "desc": desc, "og": f"assets/og/e-{entity_og_key(slug)}.png"}


def build_about():
    panel = SNAP["models"]["models"]
    panel_rows = ""
    for m in panel:
        ko = MODEL_KO.get(m["model_id"], m["name"])
        w = f"{float(m['weight']) * 100:.0f}%"
        panel_rows += (
            f'<tr><th>{h(ko)}</th><td>{h(m["provider"])}</td><td class="num">{w}</td>'
            f'<td class="muted">{h(m["model_id"])}</td></tr>\n'
        )
    facts_li = "".join(f'<li><b>{h(f["big"])} — {h(f["title"])}</b> {h(f["body"])}</li>' for f in FACTS)
    excluded_note = (f"GenRank.com API가 돌려준 {COUNTS['raw_categories']}개 분야 가운데 공개 목록에서 분야 {COUNTS['excluded_categories']}개와 "
                     f"상위 브랜드 이름 {COUNTS['excluded_leaders']}개를 단어 필터로 덜어 냈습니다. 그래서 이 사이트의 공개 분야는 {COUNTS['safe_categories']}개, "
                     f"그중 순위가 있는 분야는 {COUNTS['safe_ranked']}개, 1·2위를 모두 공개해 격차를 계산한 분야는 {COUNTS['safe_gap_ready']}개입니다. "
                     "원본 수치를 바꾼 것이 아니라 해당 항목을 싣지 않은 것입니다.")
    vtable = "".join(
        f'<tr><th>{verdict_chip(v["key"])}</th><td class="num">{v["min_pct"]}% 이상</td><td class="num">{v["count"]}개 ({v["share_pct"]}%)</td><td>{h(v["desc"])}</td></tr>'
        for v in sorted(VERDICTS, key=lambda x: x["min_pct"], reverse=True)
    )
    runs_line = " · ".join(f'{h(r["week_start"][5:])} {fmt_int(r["questions_total"])}문항' for r in WEEKLY["runs"])
    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>설명서</span></nav>
    <h1 class="page-title">이 영수증은<br>이렇게 찍힙니다.</h1>
    <p class="page-dek">데이터 출처, 계산 방식, API 사용 경로, 빈 결과·오류 처리, 반응형 검증, AI 도구 사용 범위를 숨김 없이 적었습니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span><span>방법론 <b>v{h(METHOD)}</b></span><span>수집 시각 <b>{h(FETCHED_AT)}</b> KST</span><span>출처: <a href="{GENRANK_HOME}" target="_blank" rel="noopener">GenRank.com</a></span></p>
  </header>

  <div class="prose">
    <h2>무엇을 하는 서비스인가</h2>
    <p>《살까 말까 영수증》 v2는 GenRank.com이 매주 공개하는 AI 추천 순위를 <b>그대로 보여 주지 않고 교차 분석</b>해, “이 분야 1위를 그냥 사도 될까?”를 영수증 한 장으로 찍는 <b>AI 추천 쏠림·사각지대 감사소</b>입니다.</p>
    <ul>
      <li><b>결제·계약 직전 소비자</b> — 이 분야가 1위 독주(독식)인지, 2·3위까지 봐야 하는 박빙인지 1·2위 격차로 판정하고 다음 행동을 적어 줍니다.</li>
      <li><b>1인 사업자·브랜드 담당자</b> — 우리 분야 AI 추천은 몇 개 매체 말만 베끼고 있는지, 어떤 경쟁자와 함께 묶여 나오는지 브랜드 30곳 감사 영수증으로 확인합니다.</li>
    </ul>
    <p>첫 화면에서 분야·브랜드를 검색하거나, 바로 아래 실측 <b>감사 영수증 3장</b>(독식·박빙·출처 쏠림)을 읽고 <b>1·2위 정산</b>·<b>원본 출처</b>·<b>내 관심 전표 저장</b>·<b>PNG 영수증 저장</b>으로 이어집니다. 기존 5라운드 블라인드 대결은 <a class="ink-link" href="../quiz/">/quiz/</a> 보조 메뉴로 남겼고, 기존 공유 링크(<code>?p=01210</code>)도 그대로 동작합니다.</p>

    <h2>데이터로 새로 찾은 사실</h2>
    <ol>{facts_li}</ol>

    <h2>지표를 계산하는 방식</h2>
    <table class="data-table">
      <caption>격차·판정 라벨 · 이 서비스가 계산하며 GenRank.com의 평가가 아닙니다</caption>
      <thead><tr><th>판정</th><th class="num">상대 격차 기준</th><th class="num">분야 수</th><th>뜻</th></tr></thead>
      <tbody>{vtable}</tbody>
    </table>
    <ul>
      <li><b>1·2위 격차</b>: 1위 점수 − 2위 점수. <b>상대 격차(%)</b> = (1위 − 2위) ÷ 1위 × 100. <b>배수</b> = 1위 ÷ 2위.</li>
      <li><b>삼파전</b>: 1·3위 격차 = (1위 − 3위) ÷ 1위 × 100이 5% 이내인 분야.</li>
      <li><b>출처 점유율</b>: 도메인 인용 응답 ÷ 상위 {SRC['domains_listed']}개 도메인 인용 응답 합({SRC['top50_total_responses']:,}건) × 100. <b>전체 비중</b>만 전체 인용 응답 합({SRC['all_citations_total']:,}건)을 분모로 씁니다.</li>
      <li><b>HHI</b> = Σ(점유율%²). <b>유효 도메인 수</b> = 10,000 ÷ HHI. 상위 50개 도메인 점유율만으로 계산했습니다.</li>
      <li><b>AI별 출처 쏠림</b>: <code>sources.domains[].by_model</code>에서 각 AI가 상위 50개 도메인에 남긴 인용 응답만 합산해 1위 도메인 점유율과 HHI를 계산했습니다.</li>
      <li><b>교차 분야 침투력</b>: 브랜드 overview의 <code>categories</code> 중 공개 분야 개수, 1위 횟수, 평균·최고·최저 순위.</li>
      <li><b>언급과 순위 모순</b>: 같은 홈 분야 3곳의 4주 언급 수와 순위를 맞대어 “언급 최다인데 1위 아님 / 언급 열세인데 1위”를 표시했습니다.</li>
      <li><b>5판 대결 AI 일치율</b>: 다섯 라운드 중 내 선택이 해당 분야 1위와 같았던 횟수 ÷ 5 × 100. 칭호는 5회 <b>AI 단골</b>·4회 <b>AI 단골 예비</b>·3회 <b>소신파</b>·2회 <b>반골</b>·0~1회 <b>반골의 제왕</b>입니다.</li>
    </ul>
    <blockquote>격차·비율·집중도·판정 라벨은 공개 수치로 이 서비스가 계산한 값입니다. GenRank.com이 매긴 점수·평가가 아닙니다.</blockquote>

    <h2>데이터 출처·범위·한계</h2>
    <p>{excluded_note}</p>
    <ul>
      <li><b>측정 주 {h(WEEK)}</b> · 주 시작일 {h(WEEK_START)} · 주간 측정 질문 {fmt_int(Q_TOTAL)}개 완료 · 방법론 v{h(METHOD)} · 수집 {h(FETCHED_AT)} KST.</li>
      <li><b>주간 측정 기록</b>: {runs_line}.</li>
      <li>분야별 상위 후보와 점수는 <code>GET /categories</code> 응답의 상위 3개까지만 담겨 있습니다. 그 아래 순위는 각 페이지의 GenRank.com 원문에서 확인해야 합니다.</li>
      <li>4주 언급 수·함께 언급된 이름·인용 출처·4주 추이·상위 질문은 <code>GET /entities/{{id}}/overview</code>로 수집한 대표 후보 {len(ENTITIES)}곳에만 있습니다.</li>
      <li>출처 응답은 <code>/sources</code>의 <code>types</code> 합계 {SRC['all_citations_total']:,}건(전체 유형)과 <code>domains</code> 상위 {SRC['domains_listed']}개 도메인 합 {SRC['top50_total_responses']:,}건({SRC['top50_coverage_pct']:.2f}%)을 구분해 표시합니다. 상위 50개 밖 도메인은 응답에 없습니다.</li>
      <li>분야 질문 수는 레벨별로 합산 구조가 달라 서로 더하지 않았습니다. 레벨1 12개 분야의 질문 합계({fmt_int(BLIND['level_questions_sum'].get('1', 0))})가 이번 주 측정 질문 {fmt_int(Q_TOTAL)}개와 같고, 레벨3 {BLIND['level_counts'].get('3', 0)}개 분야의 질문 합계는 {fmt_int(BLIND['level_questions_sum'].get('3', 0))}개입니다.</li>
      <li>4주 추이 점은 각 주에 API가 돌려준 방법론 버전을 그대로 담았습니다. 같은 분야·같은 측정 주 안에서만 비교할 수 있습니다.</li>
      <li>이 사이트는 {h(FETCHED_AT)}에 수집한 스냅샷으로 만든 정적 페이지입니다. GenRank.com의 다음 측정 주가 공개되면 저장소의 <code>refresh-data.yml</code> 워크플로가 <code>analyze_insights.py</code>와 <code>build_site.py</code>를 실행해 다시 발행합니다.</li>
    </ul>

    <h2>사용한 GenRank.com API v2 경로</h2>
    <div class="api-list"><span class="comment"># 주간 측정 완료 여부·측정 주 확인</span>
GET /api/v2/runs?language=ko
<span class="comment"># 622개 분야와 분야별 상위 3개 (점수 포함)</span>
GET /api/v2/categories?language=ko&amp;limit=1000
<span class="comment"># 이번 주 전체 인용 출처 통계 (유형별·도메인 상위 50개·AI별)</span>
GET /api/v2/sources?language=ko
<span class="comment"># AI 6곳 패널과 가중치</span>
GET /api/v2/models?language=ko
<span class="comment"># 대표 후보 30곳 상세: 분야별 순위·함께 언급된 이름·인용 출처·4주 추이</span>
GET /api/v2/entities/{{id}}/overview?language=ko</div>
    <p><b>API 호출 34회</b>(목록 4회 + 대표 후보 상세 30회)로 받은 스냅샷을 사용했습니다. v2 대개편의 교차 분석은 같은 스냅샷을 다시 계산한 것으로 <b>추가 API 호출 0회</b>입니다. API 키는 수집 스크립트가 실행될 때 환경 변수로만 받고 저장소·브라우저·화면 어디에도 남기지 않습니다.</p>

    <table class="data-table">
      <caption>측정 패널 — AI 서비스 6곳과 가중치 ({h(WEEK)})</caption>
      <thead><tr><th>서비스</th><th>제공사</th><th class="num">가중치</th><th>모델 ID</th></tr></thead>
      <tbody>{panel_rows}</tbody>
    </table>

    <h2>빈 결과·오류·차단 처리</h2>
    <p>정적 사이트이지만 검색·비교·저장·PNG 내보내기에서 실패하거나 빈 결과가 나올 때 화면에 영수증 모양의 한국어 안내를 띄웁니다. 모두 HTML과 JS에 명시돼 있습니다.</p>
    <div class="table-scroll"><table class="data-table">
      <caption>예외 상황과 안내 위치</caption>
      <thead><tr><th>상황</th><th>화면 안내</th><th>구현 위치</th></tr></thead>
      <tbody>
        <tr><th>검색 결과 0건</th><td>‘이 이름의 영수증은 없습니다’ + 전체 리포트·색인 링크</td><td><code>#searchEmpty</code> · <code>home.js</code></td></tr>
        <tr><th>없는 <code>?c=</code> 분야</th><td>‘…분야를 찾지 못했습니다’ + 홈·검색 안내</td><td><code>#linkError</code> · <code>home.js</code></td></tr>
        <tr><th>잘못된 <code>?p=</code> 공유 링크</th><td>‘공유 링크의 선택값을 읽지 못했습니다’ 후 새 대결 안내 / 유효한 <code>?p=</code>는 <code>/quiz/?p=</code>로 연결</td><td><code>#linkError</code> · <code>home.js</code>, <code>#quizLinkError</code> · <code>app.js</code></td></tr>
        <tr><th>없는 <code>#cat=</code> 비교 분야</th><td>‘그런 분야는 없습니다’ + 검색·리포트 링크</td><td><code>compare.js</code> 빈 상태 패널</td></tr>
        <tr><th>데이터 파일 로드 실패</th><td>‘데이터 파일을 불러오지 못했습니다’ + 정적 리포트 링크</td><td><code>#dataError</code>·<code>#compareDataError</code>·<code>#quizDataError</code></td></tr>
        <tr><th>localStorage 차단</th><td>‘저장소가 막혀 있어 전표를 남길 수 없습니다’</td><td><code>#storageError</code>·<code>#compareStorageError</code> · <code>home.js</code>·<code>compare.js</code></td></tr>
        <tr><th>PNG 저장 실패</th><td>‘이미지 저장에 실패했습니다. 새로고침 후 다시 시도해 주세요’</td><td><code>#saveStatus</code> · <code>home.js</code>·<code>app.js</code></td></tr>
        <tr><th>순위 없는 분야(61곳)·상위 일부 비공개(1곳)</th><td>영수증 스타일 ‘공개 순위 없음’·‘격차 미계산’ 안내</td><td>분야 페이지 <code>.empty-receipt</code></td></tr>
        <tr><th>없는 주소</th><td>‘영수증을 찾지 못했습니다’ + 첫 화면·색인 링크</td><td><code>404.html</code></td></tr>
      </tbody>
    </table></div>

    <h2>모바일·반응형·디자인 검증</h2>
    <p>1280×800 데스크톱과 390×844 휴대폰(터치·모바일 뷰포트)에서 Playwright(Chromium)로 실제 화면을 캡처해 확인했습니다. <b>콘솔 오류 0건, 페이지 오류 0건, 가로 넘침 0px</b>이며 히어로 문장 <code>.pen</code> 밑줄과 다음 줄 사이 간격도 음수가 아닌지 픽셀로 측정했습니다. 결과는 <code>screenshots_v2/visual_report_v2.json</code>과 스크린샷 <code>screenshots_v2/01-home-desktop-1280.png</code>·<code>02-audit-desktop-1280.png</code>·<code>03-sources-desktop-1280.png</code>·<code>04-category-desktop-1280.png</code>·<code>05-compare-desktop-1280.png</code>·<code>06-home-mobile-390.png</code>·<code>07-audit-mobile-390.png</code>에 남겼습니다.</p>
    <ul>
      <li>CSS 브레이크포인트: 980px 이하 1열, 620px 이하 모바일 글자·간격 축소, 380px 이하 메뉴 간격 축소. 넓은 표는 <code>.table-scroll</code> 안에서만 가로 스크롤되어 페이지 자체는 넘치지 않습니다.</li>
      <li>디자인: 책상(#EAE6DF) 위 영수증 용지(#FAF8F3), 먹색(#1A1A18), 적색 도장(#B83227), 청색 볼펜 밑줄(#1F4A85)만 사용했습니다. 보라·파란 그라데이션, 반투명 유리 상자, 이모지, 상투어는 쓰지 않았습니다.</li>
      <li>접근성: 결과·검색·저장 상태에 <code>aria-live</code>, 장식용 막대에 <code>aria-hidden</code>, 폼 컨트롤에 <code>label</code>, <code>prefers-reduced-motion</code>에서 인쇄 애니메이션 해제.</li>
    </ul>

    <h2>AI 도구 사용 범위</h2>
    <p>이 출품작은 <b>NIAOFFICE</b>가 만들었고, 아이디어 정리·코드 구조 초안·화면 문구·디자인 검수에 Pickle AI 비서의 도움을 받았습니다. GenRank.com 순위·점수·언급·질문·출처는 100% API 응답 원문이며, AI가 새로 지어낸 수치나 후보는 없습니다. 교차 분석 수치는 <code>scripts/analyze_insights.py</code>가 같은 스냅샷에서 결정적으로 계산합니다.</p>
    <p>공유 카드 이미지(1200×630)는 생성형 이미지 모델이 아니라 Python Pillow 코드로 그렸고, 화면 글꼴은 무료 웹폰트(Noto Serif KR, IBM Plex Sans KR, IBM Plex Mono)를 씁니다.</p>

    <h2>출처 표기와 라이선스</h2>
    <p>GenRank.com Data(공개 순위·점수·API 응답)는 GenRank.com 이용약관 제3조에 따라 출처를 표기해 조회·연구·교육·분석·자체 서비스에 활용할 수 있습니다. 이 사이트는 원본 수치를 바꾸거나 재가중하지 않고, GenRank.com이 이 서비스를 보증한다고 주장하지 않습니다.</p>
    <p><b>Source: GenRank.com</b> · 데이터 및 API 문서: <a class="ink-link" href="{GENRANK_DOCS}" target="_blank" rel="noopener">genrank.com/api/v2/docs.md</a> · 출처 인덱스: <a class="ink-link" href="{GENRANK_SOURCES}" target="_blank" rel="noopener">genrank.com/ko-kr/sources</a> · 제작: NIAOFFICE · 2027 GenRank.com 개발·영상 공모전 출품작.</p>
  </div>
</main>'''
    desc = (f"《살까 말까 영수증》 v2의 데이터 출처·측정 주 {WEEK}·교차 분석 지표 계산식·API v2 사용 경로(34회)·"
            "빈 결과와 오류 처리·반응형 검증·AI 도구 사용 범위·라이선스를 투명하게 정리했습니다.")
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "살까 말까 영수증", "item": abs_url("")},
                {"@type": "ListItem", "position": 2, "name": "설명서", "item": abs_url("about/")},
            ]},
            {"@type": "AboutPage", "name": "설명서 — 살까 말까 영수증", "url": abs_url("about/"),
             "inLanguage": "ko-KR", "dateModified": WEEK_START, "description": desc, "isBasedOn": GENRANK_HOME},
        ],
    }
    write_text(DIST / "about" / "index.html", shell(
        title="설명서 · 데이터 출처와 계산 방식 — 살까 말까 영수증", description=desc,
        path_rel="about/", prefix="../", current="about", body=body, og_image="assets/og/about.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "about.png", "숫자는 어디서 왔나",
        ["GenRank.com API v2 사용 경로와 교차 분석 계산식,", "빈 결과·오류 처리·AI 도구 사용 범위를 그대로 적었습니다."],
        f"METHODOLOGY & SOURCES · {WEEK} · NIAOFFICE", "출처",
    )
    return "설명서 · 데이터 출처와 계산 방식 — 살까 말까 영수증", desc


def build_404():
    body = '''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="./index.html">살까 말까 영수증</a><span class="sep">/</span><span>404</span></nav>
    <h1 class="page-title">영수증을 찾지 못했습니다.</h1>
    <p class="page-dek">주소가 바뀌었거나 아직 인쇄하지 않은 분야일 수 있습니다. 첫 화면에서 분야를 검색하거나, 전체 감사 리포트에서 찾아보세요.</p>
    <p class="source-note"><a href="./index.html">감사 영수증 첫 화면</a> · <a href="./audit/">전체 격차 리포트</a> · <a href="./sources/">출처 쏠림 리포트</a> · <a href="./compare/">분야 색인</a> · <a href="./quiz/">5판 대결</a></p>
  </header>
</main>'''
    write_text(DIST / "404.html", shell(
        title="404 — 살까 말까 영수증",
        description="찾을 수 없는 페이지입니다. 살까 말까 영수증 첫 화면에서 분야별 AI 추천 감사 영수증을 찾아보세요.",
        path_rel="404.html", prefix="", current="", body=body, scripts="", og_image="assets/og/home.png",
    ))


# ---------------------------------------------------------------------------
# 7. Assets, sitemap, robots
# ---------------------------------------------------------------------------
def copy_assets():
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "compare.js", "home.js", "audit.js"):
        shutil.copyfile(WEB / name, DIST / "assets" / name)
    write_text(DIST / "assets" / "data.js", "window.GENRANK_COMPARE=" + json_for_script(COMPARE_PAYLOAD) + ";\n")
    write_text(DIST / "assets" / "audit-data.js", "window.AUDIT_DATA=" + json_for_script(HOME_DATA) + ";\n")
    favicon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
               '<rect width="64" height="64" fill="#EAE6DF"/>'
               '<path d="M18 7h28v50l-5-4-4 4-5-4-5 4-4-4-5 4z" fill="#FAF8F3" stroke="#1A1A18" stroke-width="2"/>'
               '<path d="M24 22h16M24 30h16M24 37h9" stroke="#1A1A18" stroke-width="2"/>'
               '<rect x="33" y="36" width="18" height="11" fill="none" stroke="#B83227" stroke-width="2" transform="rotate(-6 42 41)"/>'
               '</svg>')
    write_text(DIST / "assets" / "favicon.svg", favicon)
    write_text(DIST / ".nojekyll", "")


def write_sitemap(page_list):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in page_list:
        loc = abs_url(p["path"])
        path = p["path"]
        if path == "":
            pri = "1.0"
        elif path in ("audit/", "sources/", "brands/"):
            pri = "0.9"
        elif path.startswith("c/"):
            pri = "0.8"
        elif path.startswith("e/"):
            pri = "0.7"
        else:
            pri = "0.6"
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(loc)}</loc>")
        lines.append(f"    <lastmod>{WEEK_START}</lastmod>")
        lines.append("    <changefreq>weekly</changefreq>")
        lines.append(f"    <priority>{pri}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    write_text(DIST / "sitemap.xml", "\n".join(lines) + "\n")
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {abs_url('sitemap.xml')}\n"
    write_text(DIST / "robots.txt", robots)


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    OG_DIR.mkdir(parents=True, exist_ok=True)

    pages = []
    built = []
    for fn, path in ((build_index, ""), (build_audit, "audit/"), (build_sources, "sources/"),
                     (build_brands, "brands/"), (build_compare, "compare/"), (build_quiz, "quiz/"),
                     (build_about, "about/")):
        meta = fn()
        pages.append({"path": path})
        built.append((path, meta))

    print(f"building {len(safe_cats)} category pages + {len(ENTITIES)} entity pages ...", flush=True)
    for i, c in enumerate(safe_cats, start=1):
        meta = build_category(c)
        pages.append({"path": meta["path"]})
        if i % 100 == 0:
            print(f"  categories {i}/{len(safe_cats)}", flush=True)
    for e in ENTITIES.values():
        meta = build_entity(e)
        pages.append({"path": meta["path"]})
    build_404()
    copy_assets()
    write_sitemap(pages)
    print(f"done: {len(pages)} pages in sitemap -> {DIST}")
    print(f"safe categories: {len(safe_cats)}; ranked: {COUNTS['safe_ranked']}; gap ready: {COUNTS['safe_gap_ready']}; entities: {len(ENTITIES)}")
    print(f"excluded categories: {len(excluded_categories)}; excluded leader names: {len(excluded_leaders)}")


if __name__ == "__main__":
    main()
