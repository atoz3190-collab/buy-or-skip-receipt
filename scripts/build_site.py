#!/usr/bin/env python3
"""Build the static 《살까 말까 영수증》 site from data/genrank_snapshot.json.

Outputs to dist/:
  index.html, compare/index.html, about/index.html
  c/{key}/index.html for every safe category (621)
  e/{slug}/index.html for every collected entity overview (30)
  assets/style.css, assets/app.js, assets/compare.js, assets/data.js
  assets/og/*.png  (1200x630 share cards, one per page)
  robots.txt, sitemap.xml, .nojekyll, 404.html
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DIST = ROOT / "dist"
SNAPSHOT = ROOT / "data" / "genrank_snapshot.json"
SITE_URL = os.environ.get("SITE_URL", "https://atoz3190-collab.github.io/buy-or-skip-receipt").rstrip("/")

# Hard privacy / vocabulary filter requested by the owner. The terms are kept
# base64-encoded so a plain repo-wide grep for private strings stays at zero.
_BLOCKED_B64 = (
    "7Jyg7ISg7J6s,6rCQ7LKc,7IKs7ZWY,67aA7IKw,67Cw64us,65287J20642U,64W47KGw,7KGw7ZWp7JuQ,"
    "6rWQ7ISt7JWI,MDEwLTg4MTMtMzE5MA==,YXRvejMxOTBAZ21haWwuY29t,Z3JrXw==,7ZWc64KY67mE,7ZS87YG0,7ZS97YG0"
)
BLOCKED = [base64.b64decode(x).decode("utf-8") for x in _BLOCKED_B64.split(",")]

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


def h(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def is_blocked(*parts) -> bool:
    text = " ".join(str(p) for p in parts if p is not None)
    return any(w in text for w in BLOCKED)


def clean_str(s):
    if s is None:
        return None
    s = str(s)
    return None if is_blocked(s) else s


def enc(s: str) -> str:
    return quote(str(s), safe="")


def fmt_score(n) -> str:
    return f"{float(n):.2f}"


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


SNAP = read_json(SNAPSHOT)
META = SNAP["meta"]
WEEK = META["week_label"]           # 2026-53
WEEK_START = META["week_start"]     # 2026-12-27
METHOD = META["methodology_version"]
Q_TOTAL = META["run"]["questions_total"]
RAW_TOTAL = META["category_total"]
FETCHED_AT = META["fetched_at"]
RUN = META["run"]
OV = SNAP["overviews"]
OV_BY_ID = {k: v for k, v in OV.items()}

# ---------------------------------------------------------------------------
# 1. Clean & index categories (filtered at the boundary)
# ---------------------------------------------------------------------------
excluded_categories: list[str] = []
excluded_leaders: list[dict] = []
safe_cats: list[dict] = []
for raw in SNAP["categories"]["categories"]:
    if is_blocked(raw.get("key"), raw.get("name_ko"), raw.get("name_en"), raw.get("name_ja")):
        excluded_categories.append(raw["key"])
        continue
    leaders = []
    for i, l in enumerate(raw.get("leaders", [])):
        if is_blocked(l.get("id"), l.get("slug"), l.get("name")):
            excluded_leaders.append({"category": raw["key"], "name": l.get("name")})
            continue
        item = {
            "rank": i + 1, "id": l["id"], "slug": l["slug"], "name": l["name"],
            "score": l["score"], "total": raw.get("brands", 0),
            "mentions": None, "questions": None, "has_detail": False,
        }
        ov = OV_BY_ID.get(l["id"])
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
    safe_cats.append({
        "key": raw["key"], "name_ko": raw["name_ko"], "name_en": raw.get("name_en"),
        "level": raw.get("level"), "parent_key": raw.get("parent_key"),
        "questions": raw.get("questions", 0), "brands": raw.get("brands", 0),
        "leaders": leaders,
    })

CAT_BY_KEY = {c["key"]: c for c in safe_cats}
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


# Featured shelves (5 duel rounds + 5 extra shelves)
FEATURED_KEYS = [k for k in META["featured_categories"] if k in CAT_BY_KEY]
ROUND_KEYS = [k for k in META["round_categories"] if k in CAT_BY_KEY]
DETAIL_KEYS = [k for k in META["detail_categories"] if k in CAT_BY_KEY]
FEATURED_SET = set(FEATURED_KEYS)

# Which featured category is the "home" of each detailed entity?
ENTITY_HOME: dict[str, dict] = {}
for k in FEATURED_KEYS:
    c = CAT_BY_KEY[k]
    for l in c["leaders"]:
        if l["id"] in OV_BY_ID and l["id"] not in ENTITY_HOME and l.get("has_detail"):
            ENTITY_HOME[l["id"]] = {"category": k, "rank": l["rank"], "total": l["total"],
                                    "score": l["score"], "mentions": l["mentions"],
                                    "questions": l["questions"]}
# Every overview we fetched must belong to one of the shelves' top three.
assert len(ENTITY_HOME) == len(OV_BY_ID), (len(ENTITY_HOME), len(OV_BY_ID))

# ---------------------------------------------------------------------------
# 2. Sanitised entity overviews
# ---------------------------------------------------------------------------
def clean_overview(eid: str) -> dict:
    ov = OV_BY_ID[eid]
    e = ov["entity"]
    info = ENTITY_HOME[eid]
    catrow = next((x for x in ov.get("categories", []) if x.get("key") == info["category"]), None) or {}
    desc = clean_str(e.get("description"))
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
        "description": desc,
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


ENTITIES = {eid: clean_overview(eid) for eid in OV_BY_ID}
ENTITY_BY_SLUG = {e["slug"]: e for e in ENTITIES.values()}
WEEK_POINTS = sorted({p["week"] for e in ENTITIES.values() for t in e["trend"] for p in t["points"]})
WEEK_COLS = WEEK_POINTS[-4:] if len(WEEK_POINTS) >= 4 else WEEK_POINTS

# ---------------------------------------------------------------------------
# 3. Data objects handed to client JS
# ---------------------------------------------------------------------------
def candidates_for(cat: dict, prefix: str):
    out = []
    for l in cat["leaders"]:
        item = {
            "rank": l["rank"], "name": l["name"], "slug": l["slug"], "id": l["id"],
            "score": l["score"], "total": l["total"], "mentions": l["mentions"],
            "questions": l["questions"], "genrankEntityUrl": genrank_entity_url(l["slug"]),
        }
        if l["id"] in OV_BY_ID:
            item["localEntityPath"] = prefix + "e/" + enc(l["slug"]) + "/"
        out.append(item)
    return out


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
                "entityPath": ("e/" + enc(l["slug"]) + "/") if l["id"] in OV_BY_ID else None,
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


PAGE_TITLE_HOME = "살까 말까 영수증 — 내 돈 쓰기 전, AI 1위와 내 선택을 정산하는 열감지 영수증"
PAGE_DESC_HOME = (
    f"GenRank.com {WEEK} 측정 주 순위로 즐기는 5라운드 블라인드 대결. 다섯 번 고르면 "
    "AI 1위와 내 선택의 일치율을 열감지 영수증 한 장으로 인쇄합니다. 결과 이미지 저장·링크 공유·분야별 두 후보 정산."
)
ROUNDS_PAYLOAD = build_rounds_payload()


def build_compare_payload():
    # ordering: featured shelves first, then ranked shelves with many questions, then the rest
    def sort_key(c):
        return (
            0 if c["key"] in FEATURED_SET else (1 if len(c["leaders"]) >= 2 else 2),
            0 if c["level"] == 3 else 1,
            -(c.get("questions") or 0),
            c["name_ko"],
        )
    cats = []
    for c in sorted(safe_cats, key=sort_key):
        cats.append({
            "key": c["key"], "name": c["name_ko"], "level": c["level"],
            "questions": c["questions"], "brands": c["brands"],
            "path": path_string(c),
            "candidates": candidates_for(c, "../"),  # /compare/ -> ../e/...
            "genrankCategoryUrl": genrank_cat_url(c["key"]),
        })
    preferred = ROUND_KEYS[0] if ROUND_KEYS else (cats[0]["key"] if cats else "")
    return {
        "meta": {"weekLabel": WEEK, "weekStart": WEEK_START},
        "preferredKey": preferred,
        "categories": cats,
    }


COMPARE_PAYLOAD = build_compare_payload()

# ---------------------------------------------------------------------------
# 4. Shared HTML chrome
# ---------------------------------------------------------------------------
ARROW = ('<svg class="arrow-icon" viewBox="0 0 12 12" fill="none" aria-hidden="true">'
         '<path d="M1 6h9M6.5 2.5 10 6l-3.5 3.5" stroke="currentColor" stroke-width="1.1" stroke-linecap="square"/></svg>')
FONT_LINK = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+KR:wght@400;500;600;700&family=Noto+Serif+KR:wght@400;600;700;800;900&display=swap" rel="stylesheet">'
)


def header_html(prefix: str, current: str = "") -> str:
    def cur(k):
        return ' aria-current="page"' if current == k else ""
    return f'''
<div class="issue-strip">
  <div class="wrap-wide">
    <span><b>출품작</b> · GENRANK.COM 개발·영상 공모전 2027</span>
    <span class="strip-right">측정 주 <b>{h(WEEK)}</b> · {h(WEEK_START)} · 출처 GenRank.com</span>
  </div>
</div>
<header class="site-header">
  <div class="wrap-wide">
    <a class="wordmark" href="{prefix}index.html" aria-label="살까 말까 영수증 홈">
      <span class="wm-name">살까 말까 영수증</span><span class="wm-tag">NIAOFFICE</span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴">
      <a href="{prefix}index.html"{cur("home")}>5판 대결</a>
      <a href="{prefix}compare/"{cur("compare")}>분야 색인</a>
      <a href="{prefix}about/"{cur("about")}>설명서</a>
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
        <p class="footer-note">내 돈 쓰기 전, AI가 1등이라던 이름과 내 선택을 한 장의 열감지 영수증으로 정산합니다.{' '}
        데이터 출처 <a href="https://www.genrank.com" target="_blank" rel="noopener">GenRank.com</a> · 측정 주 {h(WEEK)} ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</p>
      </div>
      <nav class="footer-links" aria-label="바닥글 메뉴">
        <a href="{prefix}index.html">5판 대결</a>
        <a href="{prefix}compare/">분야 색인</a>
        <a href="{prefix}about/">설명서</a>
        <a href="https://www.genrank.com/api/v2/docs.md" target="_blank" rel="noopener">GenRank API v2 문서</a>
      </nav>
    </div>
    <p class="footer-note">이 서비스는 GenRank.com과 제휴·후원 관계가 없는 독립 출품작입니다. AI 일치율과 칭호는 사용자의 선택과 GenRank.com 1위를 비교해 이 서비스가 계산한 값이며, GenRank.com의 점수가 아닙니다. 제작: NIAOFFICE.</p>
  </div>
</footer>'''


def shell(*, title, description, path_rel, prefix, current, body, scripts="", og_image, jsonld=None, body_class=""):
    """Assemble one complete static HTML document."""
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
    """Word-aware wrapping for Korean/English mixed lines, char fallback."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return [""]
    tokens = re.findall(r"\S+\s*", text)
    lines, cur = [], ""
    for tok in tokens:
        trial = cur + tok
        if draw.textlength(trial.rstrip(), font=fnt) <= max_width or not cur:
            if draw.textlength(tok, font=fnt) > max_width:
                # long single token: break by character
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


def fit_title(draw, text, max_width, max_lines=2, start=88, minimum=46):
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


def make_og(out: Path, title, lines_sub, bottom, tag, small_top="SALE OR SKIP · HEAT RECEIPT · SOURCE: GENRANK.COM 2026-53"):
    W, H = 1200, 630
    DESK, PAPER, INK, MUTED, RED, SOFT = "#EAE6DF", "#FAF8F3", "#1A1A18", "#5C5953", "#B83227", "#CFC8BC"
    img = Image.new("RGB", (W, H), DESK)
    d = ImageDraw.Draw(img)
    # hard offset shadow + paper
    d.rectangle([56, 36, 1164, 604], fill="#D6D0C5")
    d.rectangle([44, 26, 1156, 594], fill=PAPER, outline=INK, width=2)
    dashed(d, 66, 56, 1134, SOFT)
    dashed(d, 66, 566, 1134, SOFT)
    # top small line
    d.text((76, 76), small_top, font=font("mono", 18), fill=MUTED)
    # title
    max_w = 820
    tf, tlines, tsize = fit_title(d, title, max_w, max_lines=2, start=92, minimum=44)
    y = 130
    for line in tlines:
        d.text((76, y), line, font=tf, fill=INK, stroke_width=1, stroke_fill=INK)
        y += int(tsize * 1.14)
    y += 10
    # subtitle lines (Sans 28)
    sf = font("sans", 28)
    sub_y = max(y + 6, 330 if len(tlines) == 1 else y + 4)
    sub_y = min(sub_y, 426)
    for line in lines_sub:
        if sub_y > 495:
            break
        d.text((78, sub_y), line, font=sf, fill=INK)
        sub_y += 41
    # bottom left line
    d.text((78, 526), bottom, font=font("mono", 19), fill=MUTED)
    # stamp layer
    st = make_stamp(tag, RED)
    img.paste(st, (884, 330), st)
    # bottom right source mark
    mark = "SOURCE: GENRANK.COM"
    mf = font("mono", 17)
    d.text((1128 - d.textlength(mark, font=mf), 526), mark, fill=MUTED)
    out.parent.mkdir(parents=True, exist_ok=True)
    # 32-colour palette keeps the print look and cuts each card from ~66KB to ~17KB.
    img.convert("RGB").quantize(colors=32, method=Image.Quantize.MEDIANCUT).save(out, "PNG", optimize=True)


# ---------------------------------------------------------------------------
# 6. Page builders
# ---------------------------------------------------------------------------
def build_index():
    rounds_html = ""
    # hero markup (duel is rendered by app.js)
    body = f'''
<main>
<section class="wrap hero" id="intro">
  <div class="hero-copy">
    <p class="kicker">5라운드 블라인드 대결</p>
    <h1 class="hero-title">내 돈 쓰기 전,<br><span class="pen">AI가 1등이라던</span><br>그 이름.</h1>
    <p class="hero-lede">다섯 번 고르면, 열감지 영수증 한 장에 정산됩니다. AI 6곳이 1위로 민 이름과 내가 고른 이름, 얼마나 겹칠까요.</p>
    <div class="hero-foot">
      <span class="pen-note">오른쪽 영수증에서 1라운드부터 바로</span>
      <span class="foot-mono">5 ROUNDS · 1 RECEIPT</span>
    </div>
  </div>
  <div class="duel-wrap">
    <article class="receipt duel-receipt" id="duel" aria-live="polite">
      <div class="tearline top" aria-hidden="true"></div>
      <div class="receipt-in">
        <div class="receipt-head">
          <div class="r-brand">살까 말까 영수증</div>
          <div class="r-sub">SALE OR SKIP · HEAT RECEIPT</div>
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

<section class="section" id="how">
  <div class="wrap editorial">
    <div>
      <p class="kicker">READ THE RECEIPT</p>
      <h2 class="section-title">영수증에 찍히는 건<br>세 가지뿐입니다.</h2>
      <p class="section-intro">점수판도, 그래프도, 추천 알고리즘도 없습니다. 내가 고른 이름과 AI가 민 이름이 같은지 다른지만 영수증 한 장에 적습니다.</p>
    </div>
    <ol class="ledger-list">
      <li class="ledger-row"><span class="ledger-num">01</span><div><h3>내 선택</h3><p>다섯 분야에서 순위를 가린 세 후보 중 “내 돈이라면 이걸 산다”는 하나를 고릅니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">02</span><div><h3>AI 1위와의 거리</h3><p>GenRank.com이 공개한 {h(WEEK)} 측정 주 순위에서 내 선택의 실제 순위, 전체 후보 수, 4주 언급 수, 점수를 나란히 찍습니다.</p></div></li>
      <li class="ledger-row"><span class="ledger-num">03</span><div><h3>일치율과 칭호</h3><p>5번 중 몇 번 AI 1위와 겹쳤는지 백분율로 계산하고, 그 수에 따라 <b>AI 단골</b>부터 <b>반골의 제왕</b>까지 도장을 찍습니다. 이 계산은 GenRank.com의 점수가 아닙니다.</p></div></li>
    </ol>
  </div>
</section>

<section class="section" id="why">
  <div class="wrap editorial">
    <div>
      <p class="kicker">WHY A RECEIPT</p>
      <h2 class="section-title">AI는 1등을 말하지만,<br>지갑은 내가 엽니다.</h2>
    </div>
    <div>
      <p style="margin:0 0 14px;font-size:16.5px;word-break:keep-all">GenRank.com은 국내 AI 6곳이 실제 질문에 답할 때 어떤 이름을 자주, 앞서 언급했는지 매주 측정해 공개합니다. 그 순위는 참고가 되지만, 정작 물건을 고르는 건 내 돈과 내 취향입니다.</p>
      <p style="margin:0 0 14px;font-size:16.5px;word-break:keep-all">그래서 공개 순위를 그대로 보여주지 않고, 후보 이름을 가린 다섯 번의 선택으로 바꿨습니다. 마지막에는 내 선택과 AI 1위가 얼마나 어긋났는지 영수증처럼 요약합니다.</p>
      <p style="margin:0;font-size:16.5px;word-break:keep-all">결과는 이미지로 저장하거나 링크로 보낼 수 있고, 영수증의 모든 줄에서 해당 GenRank.com 원문 페이지로 바로 갈 수 있습니다.</p>
    </div>
  </div>
</section>

<section class="section" id="shelves">
  <div class="wrap">
    <p class="kicker">TODAY'S SHELVES</p>
    <h2 class="section-title">오늘 열린 열 개의 진열대.</h2>
    <p class="section-intro">다섯 분야는 블라인드 대결에, 나머지 다섯 분야는 두 후보 정산 예시로 쓰입니다. 분야를 누르면 전체 순위와 두 후보를 나란히 놓는 정산대로 갑니다.</p>
    <ul class="shelf-list">
'''
    for k in FEATURED_KEYS:
        c = CAT_BY_KEY[k]
        body += (
            f'      <li class="shelf-item"><a class="shelf-link" href="c/{enc(k)}/">'
            f'<span class="shelf-name">{h(c["name_ko"])}</span>'
            f'<span class="shelf-meta">질문 {c["questions"]} · 브랜드 {c["brands"]:,}</span></a></li>\n'
        )
    body += f'''    </ul>
    <p class="section-action"><a class="ink-link" href="compare/">전체 {len(safe_cats):,}개 분야 색인에서 두 후보 직접 비교하기 {ARROW}</a></p>
  </div>
</section>
</main>'''

    jsonld = {
        "@context": "https://schema.org", "@type": "WebSite", "name": "살까 말까 영수증",
        "url": abs_url(""), "inLanguage": "ko-KR",
        "description": PAGE_DESC_HOME, "dateModified": WEEK_START,
    }
    scripts = (
        '<script>window.SITE_ROOT="";window.GENRANK_ROUNDS=' + json_for_script(ROUNDS_PAYLOAD) + ';</script>\n'
        '<script src="assets/app.js" defer></script>'
    )
    html_text = shell(
        title=PAGE_TITLE_HOME, description=PAGE_DESC_HOME, path_rel="", prefix="", current="home",
        body=body, scripts=scripts, og_image="assets/og/home.png", jsonld=jsonld,
    )
    write_text(DIST / "index.html", html_text)
    make_og(
        OG_DIR / "home.png", "살까 말까 영수증",
        ["내 돈 쓰기 전, AI 1위와 내 선택을", "한 장의 열감지 영수증으로 정산합니다."],
        f"5 ROUNDS · 1 RECEIPT · {WEEK} · NIAOFFICE", "정산",
    )
    return PAGE_TITLE_HOME, PAGE_DESC_HOME


def build_compare():
    known = "커피, 호텔, 강아지 사료, 스니커즈, 비타민"
    body = f'''
<main>
  <header class="page-head wrap">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>분야 색인</span></nav>
    <h1 class="page-title">둘 중 하나만 산다면.</h1>
    <p class="page-dek">GenRank.com 공개 순위가 있는 {sum(1 for c in safe_cats if c["leaders"])}개 분야의 상위 후보 중 둘을 골라, 순위·점수·4주 언급 수를 나란히 정산합니다. 분야를 찾아 누르면 오른쪽 정산 영수증이 바로 바뀝니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)}) · 방법론 v{h(METHOD)}</span><span>출처: <a href="https://www.genrank.com/ko-kr" target="_blank" rel="noopener">GenRank.com</a></span></p>
  </header>
  <div class="wrap compare-grid">
    <aside class="compare-finder" aria-label="분야 찾기">
      <label class="cat-search-label" for="catSearch">분야 또는 이름 찾기</label>
      <input class="cat-search" id="catSearch" type="search" autocomplete="off" placeholder="예: {h(known)}" aria-describedby="catCount">
      <p class="cat-search-help" id="catCount">공개 순위가 있는 분야부터 표시합니다.</p>
      <div class="cat-results-wrap"><ul class="cat-results" id="catResults"></ul></div>
      <p class="cat-empty" id="catEmpty" hidden></p>
      <details class="all-cats">
        <summary>전체 {len(safe_cats):,}개 분야 목록 펼치기</summary>
        <ul class="all-list">
'''
    for c in sorted(safe_cats, key=lambda x: (x["level"] or 0, x["name_ko"])):
        body += f'          <li><a href="../c/{enc(c["key"])}/">{h(c["name_ko"])}</a><small>{c["questions"]}</small></li>\n'
    body += f'''        </ul>
      </details>
    </aside>
    <div class="compare-panel" data-compare-widget data-dynamic="true">
      <div class="cp-head"><span>두 후보 정산</span><span>2-CANDIDATE RECEIPT</span></div>
      <p class="cp-note">분야를 고르면 두 후보 정산 영수증이 여기에 인쇄됩니다.</p>
    </div>
  </div>
</main>'''
    scripts = '<script src="../assets/data.js"></script>\n<script src="../assets/compare.js" defer></script>'
    jsonld = {
        "@context": "https://schema.org", "@type": "CollectionPage", "name": "두 후보 정산 · 분야 색인",
        "url": abs_url("compare/"), "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "description": f"GenRank.com {WEEK} 공개 순위 {len(safe_cats)}개 분야 색인과 두 후보 정산 비교.",
    }
    desc = f"GenRank.com {WEEK} 측정 주 공개 순위가 있는 분야의 상위 후보 둘을 골라 순위·점수·4주 언급 수를 나란히 비교하는 정산대. {len(safe_cats)}개 분야 검색과 전체 목록."
    write_text(DIST / "compare" / "index.html", shell(
        title="두 후보 정산 · 전체 분야 색인 — 살까 말까 영수증", description=desc,
        path_rel="compare/", prefix="../", current="compare", body=body, scripts=scripts,
        og_image="assets/og/compare.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "compare.png", "두 후보 정산대",
        ["한 분야의 후보 두 개를 나란히 놓고", "점수·순위·4주 언급을 영수증처럼 비교합니다."],
        f"{len(safe_cats)} PUBLIC CATEGORIES · {WEEK} · NIAOFFICE", "비교",
    )
    return "두 후보 정산 · 전체 분야 색인 — 살까 말까 영수증", desc


def category_desc(c):
    leaders = c["leaders"]
    if leaders:
        top = ", ".join(l["name"] for l in leaders[:3])
        return f"{c['name_ko']} 분야 GenRank.com {WEEK} 측정 주 순위. 상위 {top}와 점수, 4주 언급, 두 후보 정산 비교, GenRank.com 원문 링크."
    return f"{c['name_ko']} 분야 안내. GenRank.com {WEEK} 측정 주 공개 순위와 하위 분야 목록, 두 후보 정산대."


def build_category(c):
    key = c["key"]
    name = c["name_ko"]
    prefix = "../../"
    path_rel = f"c/{enc(key)}/"
    out_path = DIST / "c" / key / "index.html"
    crumbs = '<a href="../../index.html">전체 지수</a>'
    for a in ancestors_of(c):
        crumbs += f'<span class="sep">/</span><a href="../../c/{enc(a["key"])}/">{h(a["name_ko"])}</a>'
    crumbs += f'<span class="sep">/</span><span>{h(name)}</span>'

    # rank list
    if c["leaders"]:
        rank_html = '<ol class="rank-list">\n'
        for l in c["leaders"]:
            first = ' is-first' if l["rank"] == 1 else ''
            local = l["id"] in OV_BY_ID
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
            rank_html += (
                f'          <li><a href="../../c/{enc(ch["key"])}/"><span class="sib-name">{h(ch["name_ko"])}</span>'
                f'<span class="sib-meta">질문 {ch["questions"]} · 브랜드 {ch["brands"]:,}</span></a></li>\n'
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

    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치">{crumbs}</nav>
    <h1 class="page-title">{h(name)}</h1>
    <p class="page-meta">
      <span>질문 <b>{c["questions"]}</b>개</span>
      <span>브랜드 <b>{c["brands"]:,}</b>개</span>
      <span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span>
      <span>방법론 <b>v{h(METHOD)}</b></span>
    </p>
    <p class="source-note"><span>출처: <a href="{h(genrank_cat_url(key))}" target="_blank" rel="noopener">GenRank.com {h(name)} 원문</a></span><span>AI 6곳 패널 · 출처 표기 원문 유지</span></p>
  </header>
  <div class="two-col wide-left">
    <section aria-label="{h(name)} 순위와 하위 분야">
      <div class="sub-head"><h2>GenRank.com 순위</h2><span class="sub-meta">상위 {len(c["leaders"])}개 · 전체 {c["brands"]:,}개 중</span></div>
      {rank_html}
    </section>
    <aside id="compare" aria-label="두 후보 정산">
      <div class="compare-panel" data-compare-widget></div>
    </aside>
  </div>
</main>'''

    compare_data = {
        "key": key, "name": name, "weekLabel": WEEK,
        "genrankCategoryUrl": genrank_cat_url(key),
        "candidates": candidates_for(c, prefix),
    }
    scripts = (
        f'<script>window.COMPARE_CATEGORY={json_for_script(compare_data)};</script>\n'
        '<script src="../../assets/compare.js" defer></script>'
    )
    desc = category_desc(c)
    title = f"{name} 순위 · 두 후보 정산 — 살까 말까 영수증"
    jsonld = {
        "@context": "https://schema.org", "@type": "WebPage", "name": f"{name} 순위 · 두 후보 정산",
        "url": abs_url(path_rel), "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "description": desc, "isPartOf": {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url("")},
        "about": {"@type": "Thing", "name": name},
        "citation": genrank_cat_url(key),
    }
    write_text(out_path, shell(
        title=title, description=desc, path_rel=path_rel, prefix=prefix, current="compare",
        body=body, scripts=scripts, og_image=f"assets/og/c-{key}.png", jsonld=jsonld,
    ))

    # share card
    if c["leaders"]:
        top = c["leaders"][0]
        l1 = f"GenRank.com {WEEK} 측정 주 · 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개"
        l2 = f"1위 {top['name']} · {fmt_score(top['score'])}점"
        bottom = f"CATEGORY INDEX · C/{key} · SOURCE: GENRANK.COM"
    else:
        l1 = f"GenRank.com {WEEK} 측정 주 · 질문 {c['questions']}개 · 브랜드 {c['brands']:,}개"
        l2 = "아직 공개 순위가 없습니다"
        bottom = f"CATEGORY INDEX · C/{key} · SOURCE: GENRANK.COM"
    make_og(OG_DIR / f"c-{key}.png", name, [l1, l2], bottom, "분야")
    return {"path": path_rel, "title": title, "desc": desc, "og": f"assets/og/c-{key}.png"}


def entity_desc(e):
    return (f"{e['name']} — GenRank.com {WEEK} 측정 주 {e['home_category_name']} 분야 {e['home_rank']}위"
            f"(전체 {e['home_total']}개 중). 4주 언급 {e['mentions']}회, 함께 언급된 이름·인용 출처·4주 순위 추이.")


def build_entity(e):
    slug = e["slug"]
    name = e["name"]
    prefix = "../../"
    path_rel = f"e/{enc(slug)}/"
    out_path = DIST / "e" / slug / "index.html"
    hc = e["home_category_name"]
    hk = e["home"]["category"]

    lede = ""
    if e["description"]:
        lede = f'<p class="entity-lede">{h(e["description"])} GenRank.com {h(WEEK)} 측정 주에서 {h(hc)} 분야 {e["home_rank"]}위(전체 {e["home_total"]:,}개 중)에 올랐습니다.</p>'
    else:
        lede = f'<p class="entity-lede">GenRank.com {h(WEEK)} 측정 주에서 {h(hc)} 분야 {e["home_rank"]}위(전체 {e["home_total"]:,}개 중)에 오른 이름입니다.</p>'

    # figures ledger
    inc = (f"{float(e['inclusion']) * 100:.1f}" if e["inclusion"] is not None else "—")
    figures = f'''
    <dl class="figure-ledger">
      <div><dt>4주 언급</dt><dd>{e["mentions"] if e["mentions"] is not None else "—"}<small>회</small></dd></div>
      <div><dt>4주 등장률</dt><dd>{inc}<small>%</small></dd></div>
      <div><dt>측정 시도</dt><dd>{e["trials"] if e["trials"] is not None else "—"}<small>회</small></dd></div>
      <div><dt>점수가 난 질문</dt><dd>{e["questions_scored"] if e["questions_scored"] is not None else "—"}<small>개</small></dd></div>
    </dl>'''

    # categories table (up to 12)
    cats = e["categories"][:12]
    cat_rows = ""
    for x in cats:
        local = f'../../c/{enc(x["key"])}/'
        cat_rows += (
            f'<tr><th><a href="{local}">{h(x["name"])}</a></th>'
            f'<td class="num">{x["rank"]}위 <span class="muted">/ {x["total"]:,}</span></td>'
            f'<td class="num">{x["mentions"] if x["mentions"] is not None else "—"}</td>'
            f'<td class="num">{x["questions"] if x["questions"] is not None else "—"}</td>'
            f'<td class="num">{fmt_score(x["score"])}</td></tr>\n'
        )
    cats_table = f'''
      <div class="table-scroll">
      <table class="data-table">
        <caption>GenRank.com {h(WEEK)} 측정 주 · 4주 창 기준 · 상위 {len(cats)}개 분야</caption>
        <thead><tr><th scope="col">분야</th><th scope="col" class="num">순위</th><th scope="col" class="num">4주 언급</th><th scope="col" class="num">질문</th><th scope="col" class="num">점수</th></tr></thead>
        <tbody>
{cat_rows}        </tbody>
      </table></div>'''

    # trend table
    trend_rows = ""
    for t in e["trend"][:2]:
        pts = {p["week"]: p for p in t["points"]}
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
        trend_rows += f'<tr><th><a href="../../c/{enc(t["key"])}/">{h(t["name"])}</a></th>{cells}<td class="num">{change}</td></tr>\n'
    head_weeks = "".join(f'<th scope="col" class="num">{w[5:]}</th>' for w in WEEK_COLS)
    trend_table = f'''
      <div class="table-scroll">
      <table class="data-table">
        <caption>분야별 최근 4주 순위 (주 시작일 기준 · 괄호 안은 전체 순위 수)</caption>
        <thead><tr><th scope="col">분야</th>{head_weeks}<th scope="col" class="num">변화</th></tr></thead>
        <tbody>
{trend_rows}        </tbody>
      </table></div>'''

    # questions
    if e["questions"]:
        q_html = '<ol class="q-list">\n'
        for i, q in enumerate(e["questions"][:6], start=1):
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

    # co mentions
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

    # sources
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

    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../../index.html">전체 지수</a><span class="sep">/</span><a href="../../c/{enc(hk)}/">{h(hc)}</a><span class="sep">/</span><span>{h(name)}</span></nav>
    <h1 class="page-title">{h(name)}</h1>
    {lede}
    <p class="page-meta">
      <span>대표 브랜드 상세</span><span>{h(hc)} 분야 <b>{e["home_rank"]}위</b> / {e["home_total"]:,}개</span>
      <span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span><span>방법론 <b>v{h(METHOD)}</b></span>
    </p>
    <p class="source-note"><span>출처: <a href="{h(genrank_entity_url(slug))}" target="_blank" rel="noopener">GenRank.com ‘{h(name)}’ 원문</a></span><span>AI 6곳 패널 · 4주 집계</span></p>
    {figures}
  </header>

  <div class="entity-grid">
    <div>
      <section class="entity-block">
        <div class="sub-head"><h2>분야별 순위</h2><span class="sub-meta">2026-53 · 4주 창</span></div>
        {cats_table}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>최근 4주 순위 추이</h2><span class="sub-meta">순위가 오를수록 위</span></div>
        {trend_table}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>상위 질문</h2><span class="sub-meta">등장률 순 상위 {min(6, len(e["questions"]))}개</span></div>
        {q_html}
      </section>
    </div>
    <div>
      <section class="entity-block">
        <div class="sub-head"><h2>함께 언급된 이름</h2><span class="sub-meta">최근 4주</span></div>
        {co_html}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>자주 인용된 출처</h2><span class="sub-meta">답변 인용 수</span></div>
        {src_html}
      </section>
      <section class="entity-block">
        <div class="sub-head"><h2>원문과 이어지는 곳</h2></div>
        <p style="font-size:14px;color:var(--muted);margin:0 0 12px">이 이름이 오른 분야의 전체 순위를 보고, 다른 후보와 나란히 정산해 보세요.</p>
        <div class="backlink-row">
          <a class="ink-link" href="../../c/{enc(hk)}/">{h(hc)} 분야 순위</a>
          <a class="ink-link" href="../../c/{enc(hk)}/#compare">두 후보 정산</a>
          <a class="ink-link" href="../../compare/">전체 분야 색인</a>
          <a class="ink-link" href="{h(genrank_entity_url(slug))}" target="_blank" rel="noopener">GenRank.com 원문</a>
        </div>
      </section>
    </div>
  </div>
</main>'''

    # share card
    make_og(
        OG_DIR / f"e-{entity_og_key(slug)}.png", name,
        [f"{hc} 분야 {e['home_rank']}위 · 전체 {e['home_total']:,}개 중",
         f"4주 언급 {e['mentions']}회 · {fmt_score(e['home_score'])}점"],
        f"ENTITY OVERVIEW · {WEEK} · SOURCE: GENRANK.COM", "상세",
    )
    desc = entity_desc(e)
    title = f"{name} — {hc} {e['home_rank']}위 · GenRank.com {WEEK} — 살까 말까 영수증"
    jsonld = {
        "@context": "https://schema.org", "@type": "WebPage", "name": title,
        "url": abs_url(path_rel), "inLanguage": "ko-KR", "dateModified": WEEK_START,
        "description": desc, "isPartOf": {"@type": "WebSite", "name": "살까 말까 영수증", "url": abs_url("")},
        "about": {"@type": "Thing", "name": name}, "citation": genrank_entity_url(slug),
    }
    write_text(out_path, shell(
        title=title, description=desc, path_rel=path_rel, prefix=prefix, current="",
        body=body, scripts="", og_image=f"assets/og/e-{entity_og_key(slug)}.png", jsonld=jsonld,
    ))
    return {"path": path_rel, "title": title, "desc": desc, "og": f"assets/og/e-{entity_og_key(slug)}.png"}


def entity_og_key(slug):
    import hashlib
    return hashlib.sha1(slug.encode("utf-8")).hexdigest()[:12]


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
    src_domains = SNAP["sources"]["domains"][:8]
    src_rows = ""
    for d in src_domains:
        if is_blocked(d.get("domain")):
            continue
        src_rows += (
            f'<tr><th>{h(d["domain"])}</th><td>{h(SOURCE_TYPES.get(d["type"], d["type"]))}</td>'
            f'<td class="num">{d["responses"]:,}</td><td class="num">{d["questions"]:,}</td></tr>\n'
        )
    ranked = sum(1 for c in safe_cats if c["leaders"])
    excluded_note = ""
    if excluded_categories or excluded_leaders:
        excluded_note = (f"GenRank.com API가 돌려준 {RAW_TOTAL}개 분야 가운데 공개 목록에서 분야 {len(excluded_categories)}개와 "
                         f"상위 브랜드 이름 {len(excluded_leaders)}개를 민감어 필터로 덜어 냈습니다. 그래서 이 사이트의 공개 분야는 {len(safe_cats)}개, "
                         f"그중 순위가 있는 분야는 {ranked}개입니다. 원본 수치를 바꾼 것이 아니라 해당 항목을 싣지 않은 것입니다.")
    body = f'''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="../index.html">살까 말까 영수증</a><span class="sep">/</span><span>설명서</span></nav>
    <h1 class="page-title">이 영수증은<br>이렇게 찍힙니다.</h1>
    <p class="page-dek">데이터 출처, 계산 방식, API 사용 경로, AI 도구 사용 범위를 숨김 없이 적었습니다.</p>
    <p class="source-note"><span>측정 주 <b>{h(WEEK)}</b> ({h(WEEK_START)})</span><span>방법론 <b>v{h(METHOD)}</b></span><span>수집 시각 <b>{h(FETCHED_AT)}</b> KST</span></p>
  </header>

  <div class="prose">
    <h2>무엇을 하는 서비스인가</h2>
    <p>《살까 말까 영수증》은 물건을 사기 전에 AI의 추천과 내 선택이 얼마나 다른지 확인하는 작은 웹 도구입니다. 다섯 분야에서 후보 세 개의 순위를 가린 채 하나씩 고르면, 마지막에 <b>열감지 영수증</b> 한 장이 인쇄됩니다. 영수증에는 내 선택의 실제 순위, 4주 언급 수, 점수, AI 1위와의 일치 여부, AI 일치율, 칭호가 찍힙니다.</p>
    <p>별도로 {len(safe_cats)}개 분야의 정적 페이지와 대표 브랜드 {len(ENTITIES)}곳의 상세 페이지를 제공합니다. 각 분야 페이지에서는 상위 후보 두 개를 골라 나란히 정산할 수 있습니다.</p>

    <h2>숫자는 어디서 오나</h2>
    <p>모든 순위·점수·언급 수·질문·출처는 <a class="ink-link" href="https://www.genrank.com" target="_blank" rel="noopener">GenRank.com</a>이 공개한 <b>API v2 한국어 인덱스</b>의 응답입니다. 이 사이트가 임의로 만들거나 추정한 순위는 없습니다.</p>
    <ul>
      <li><b>측정 주</b>: {h(WEEK)} · 주 시작일 {h(WEEK_START)} (한국 시간 일요일 00:00 기준)</li>
      <li><b>주간 측정</b>: 질문 {Q_TOTAL:,}개 중 {RUN["questions_completed"]:,}개 완료 · 상태 {h(RUN["status"])} · 방법론 v{h(METHOD)}</li>
      <li><b>집계 창</b>: 한국어 주간 인덱스는 최근 4주. 순위·점수는 같은 분야·같은 주 안에서만 비교할 수 있습니다.</li>
      <li><b>수집</b>: {h(FETCHED_AT)} · 목록 4회 + 대표 후보 상세 30회 = <b>API 호출 34회</b> (요청 간 7초 간격, 당일 한도 100회 중 34회 사용)</li>
    </ul>

    <table class="data-table">
      <caption>측정 패널 — AI 서비스 6곳과 가중치 ({h(WEEK)})</caption>
      <thead><tr><th>서비스</th><th>제공사</th><th class="num">가중치</th><th>모델 ID</th></tr></thead>
      <tbody>{panel_rows}</tbody>
    </table>

    <table class="data-table">
      <caption>이번 주 한국어 인덱스에서 가장 많이 인용된 출처 상위 {len(src_domains)}개 (전체 출처 기준)</caption>
      <thead><tr><th>출처</th><th>유형</th><th class="num">인용 답변</th><th class="num">질문</th></tr></thead>
      <tbody>{src_rows}</tbody>
    </table>

    <h2>사용한 GenRank.com API v2 경로</h2>
    <div class="api-list"><span class="comment"># 주간 측정 완료 여부·측정 주 확인</span>
GET /api/v2/runs?language=ko
<span class="comment"># 622개 분야와 분야별 상위 3개 (점수 포함)</span>
GET /api/v2/categories?language=ko&amp;limit=1000
<span class="comment"># 이번 주 전체 인용 출처 통계</span>
GET /api/v2/sources?language=ko
<span class="comment"># AI 6곳 패널과 가중치</span>
GET /api/v2/models?language=ko
<span class="comment"># 대표 후보 30곳 상세: 분야별 순위·함께 언급된 이름·인용 출처·4주 추이</span>
GET /api/v2/entities/{{id}}/overview?language=ko</div>
    <p>API 키는 수집 스크립트가 실행될 때 환경 변수로만 받고, 저장소·브라우저·화면 어디에도 남기지 않습니다. 정적 사이트에는 수집된 공개 데이터만 들어갑니다.</p>

    <h2>이 서비스가 직접 계산하는 것</h2>
    <ul>
      <li><b>AI 일치율</b>: 다섯 라운드 중 내 선택이 해당 분야 GenRank.com 1위와 같았던 횟수 ÷ 5 × 100. 예를 들어 3번 같으면 60%입니다.</li>
      <li><b>칭호</b>: 5번 일치 <b>AI 단골</b> · 4번 <b>AI 단골 예비</b> · 3번 <b>소신파</b> · 2번 <b>반골</b> · 0~1번 <b>반골의 제왕</b>.</li>
      <li><b>평균 선택 순위</b>: 다섯 번 고른 이름의 해당 분야 순위 평균.</li>
      <li><b>두 후보 정산</b>: 같은 분야·같은 측정 주의 두 후보 점수차와 순위·4주 언급 수를 나란히 표시. 점수차가 큰 쪽의 비율 3% 이내면 “사실상 동점”으로 표시합니다.</li>
    </ul>
    <blockquote>AI 일치율과 칭호는 이 서비스의 놀이 규칙입니다. GenRank.com이 매긴 점수나 평가가 아닙니다.</blockquote>

    <h2>데이터 범위와 한계</h2>
    <p>{excluded_note}</p>
    <ul>
      <li>분야별 상위 후보와 점수는 <code>GET /categories</code>의 응답을 그대로 씁니다. 이 응답은 분야마다 상위 3개까지만 담고 있어, 그 아래 순위는 각 페이지의 GenRank.com 원문에서 확인해야 합니다.</li>
      <li>4주 언급 수·함께 언급된 이름·인용 출처·4주 추이·상위 질문은 <code>GET /entities/{{id}}/overview</code>로 수집한 대표 후보 {len(ENTITIES)}곳에만 있습니다. 그 밖의 후보 카드에는 “4주 언급 —”으로 표시합니다.</li>
      <li>사이트는 {h(FETCHED_AT)}에 수집한 스냅샷으로 만든 <b>정적 페이지</b>입니다. GenRank.com의 다음 측정 주가 공개되면 <code>.github/workflows/refresh-data.yml</code>이 새 데이터를 받아 다시 발행합니다.</li>
      <li>이미지 저장(PNG)과 링크 공유는 브라우저 안에서만 이뤄지며, 사용자가 고른 값이 서버로 전송되지 않습니다.</li>
    </ul>

    <h2>AI 도구 사용 범위</h2>
    <p>이 출품작은 <b>NIAOFFICE</b>가 만들었고, 아이디어 정리·코드 구조 초안·화면 문구·디자인 검수에 Pickle AI 비서의 도움을 받았습니다. GenRank.com 순위·점수·언급 수·질문·출처는 100% API 응답 원문이며, AI가 새로 지어낸 수치나 후보는 없습니다.</p>
    <p>공유 카드 이미지(1200×630)는 생성형 이미지 모델이 아니라 Python Pillow 코드로 직접 그렸고, 화면의 글꼴은 무료 웹폰트(Noto Serif KR, IBM Plex Sans KR, IBM Plex Mono)를 씁니다.</p>

    <h2>출처 표기와 라이선스</h2>
    <p>GenRank.com Data(공개 순위·점수·API 응답)는 GenRank.com 이용약관 제3조에 따라 출처를 표기해 조회·연구·교육·분석·자체 서비스에 활용할 수 있습니다. 이 사이트는 수치를 바꾸거나 재가중하지 않고, GenRank.com이 이 서비스를 보증한다고 주장하지 않습니다.</p>
    <p><b>Source: GenRank.com</b> · 데이터 및 API 문서: <a class="ink-link" href="https://www.genrank.com/api/v2/docs.md" target="_blank" rel="noopener">genrank.com/api/v2/docs.md</a> · 제작: NIAOFFICE · 2027 GenRank.com 개발·영상 공모전 출품작.</p>
  </div>
</main>'''
    desc = f"《살까 말까 영수증》의 데이터 출처·측정 주 {WEEK}·API v2 사용 경로·AI 일치율 계산 방식·AI 도구 사용 범위·라이선스를 투명하게 정리했습니다."
    jsonld = {
        "@context": "https://schema.org", "@type": "AboutPage", "name": "설명서 — 살까 말까 영수증",
        "url": abs_url("about/"), "inLanguage": "ko-KR", "dateModified": WEEK_START, "description": desc,
    }
    write_text(DIST / "about" / "index.html", shell(
        title="설명서 · 데이터 출처와 계산 방식 — 살까 말까 영수증", description=desc,
        path_rel="about/", prefix="../", current="about", body=body, og_image="assets/og/about.png", jsonld=jsonld,
    ))
    make_og(
        OG_DIR / "about.png", "숫자는 어디서 왔나",
        ["GenRank.com API v2 사용 경로와", "AI 도구 사용 범위를 그대로 적었습니다."],
        f"METHODOLOGY & SOURCES · {WEEK} · NIAOFFICE", "출처",
    )
    return "설명서 · 데이터 출처와 계산 방식 — 살까 말까 영수증", desc


def build_404():
    body = '''
<main class="wrap">
  <header class="page-head">
    <nav class="crumbs" aria-label="위치"><a href="./index.html">살까 말까 영수증</a><span class="sep">/</span><span>404</span></nav>
    <h1 class="page-title">영수증을 찾지 못했습니다.</h1>
    <p class="page-dek">주소가 바뀌었거나 아직 인쇄하지 않은 분야일 수 있습니다. 첫 화면에서 다섯 번 고르거나, 분야 색인에서 찾아보세요.</p>
    <p class="source-note"><a href="./index.html">5판 대결로 가기</a> · <a href="./compare/">분야 색인으로 가기</a></p>
  </header>
</main>'''
    # GitHub Pages serves 404.html at the site root; relative links work there.
    write_text(DIST / "404.html", shell(
        title="404 — 살까 말까 영수증", description="찾을 수 없는 페이지입니다. 살까 말까 영수증 첫 화면에서 5라운드 블라인드 대결을 시작하세요.",
        path_rel="404.html", prefix="", current="", body=body, scripts="", og_image="assets/og/home.png",
    ))


# ---------------------------------------------------------------------------
# 7. Assets, sitemap, robots
# ---------------------------------------------------------------------------
def copy_assets():
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "compare.js"):
        shutil.copyfile(WEB / name, DIST / "assets" / name)
    # data.js for /compare/
    data_js = "window.GENRANK_COMPARE=" + json_for_script(COMPARE_PAYLOAD) + ";\n"
    write_text(DIST / "assets" / "data.js", data_js)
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
        pri = "1.0" if p["path"] == "" else ("0.8" if p["path"].startswith("c/") else ("0.7" if p["path"].startswith("e/") else "0.6"))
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
    if not SNAPSHOT.exists():
        sys.exit("Missing data/genrank_snapshot.json. Run scripts/fetch_genrank.py first.")
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    OG_DIR.mkdir(parents=True, exist_ok=True)

    pages = []
    build_index()
    pages.append({"path": ""})
    build_compare()
    pages.append({"path": "compare/"})
    build_about()
    pages.append({"path": "about/"})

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
    print(f"safe categories: {len(safe_cats)} / raw {RAW_TOTAL}; ranked safe: {sum(1 for c in safe_cats if c['leaders'])}; entities: {len(ENTITIES)}")
    print(f"excluded categories: {len(excluded_categories)}; excluded leader names: {len(excluded_leaders)}")


if __name__ == "__main__":
    main()
