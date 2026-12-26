#!/usr/bin/env python3
"""Collect a small, cited snapshot of the GenRank.com API v2 Korean index.

The API key is read only from the GENRANK_API_KEY environment variable
(provided by the vault at run time). It is never printed, logged, or written
to any file. Core weekly lists cost 4 calls; entity overviews cost one call
each. Requests are paced at 7 seconds to respect the Sunday 10/minute limit.

Usage:
    python3 scripts/fetch_genrank.py            # fetch anything missing
    python3 scripts/fetch_genrank.py --lists    # refresh the four list files
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://www.genrank.com/api/v2"
UA = "buy-or-skip-receipt/1.0 (+https://github.com/atoz3190-collab/buy-or-skip-receipt)"
SLEEP = 7.0

LISTS = [
    ("/runs?language=ko", "runs.json"),
    ("/categories?language=ko&limit=1000", "categories.json"),
    ("/sources?language=ko", "sources.json"),
    ("/models?language=ko", "models.json"),
]

# Five blind-receipt rounds: everyday buying decisions across food, travel,
# pets and shopping. Candidates are the real top three from /categories.
ROUND_CATEGORIES = [
    ("products-food-coffee", "커피", "아침 한 잔, 어디 커피를 고를까"),
    ("products-food-instant", "라면 및 간편식", "야식 한 그릇, 무엇을 집을까"),
    ("places-accommodations", "호텔 및 숙박", "1박 하기 전, 어디에 묵을까"),
    ("products-pets-dog-food", "강아지 사료 및 간식", "우리 강아지 밥그릇, 무엇으로 채울까"),
    ("software-ecommerce-shopping", "쇼핑 앱 및 오픈마켓", "장바구니 열기 전, 어느 앱을 열까"),
]

# Additional everyday shelves for the two-candidate settlement pages.
DETAIL_CATEGORIES = [
    ("products-food-snacks", "스낵 및 과자"),
    ("products-food-water", "생수"),
    ("products-fashion-shoes", "신발 및 스니커즈"),
    ("products-home-cleaning", "세제 및 청소용품"),
    ("products-health-vitamins", "비타민 및 영양제"),
]

ALL_FEATURED = [k for k, _, _ in ROUND_CATEGORIES] + [k for k, _ in DETAIL_CATEGORIES]


def now_kst() -> str:
    return datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")


def load_raw(name: str):
    p = RAW / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def api_get(path: str, key: str, retries: int = 2):
    """GET one endpoint. Returns (bytes, headers, status). Never echoes key."""
    url = BASE + path
    last_err = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": "Bearer " + key,
                "Accept": "application/json",
                "User-Agent": UA,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=75) as r:
                body = r.read()
                hdr = {
                    k: v
                    for k, v in r.headers.items()
                    if k.lower().startswith("x-") or k.lower() in ("content-type", "date")
                }
                return body, hdr, r.status
        except urllib.error.HTTPError as e:
            retry_after = e.headers.get("Retry-After") if e.headers else None
            last_err = (e.code, e.read()[:300].decode("utf-8", "replace"))
            if e.code in (429, 503) and attempt < retries:
                wait = int(retry_after) + 2 if retry_after and retry_after.isdigit() else 25
                print(f"  HTTP {e.code}; waiting {wait}s before one retry", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"GET {path} failed: HTTP {e.code} {last_err[1]}") from None
        except Exception as e:  # network timeouts etc.
            last_err = str(e)
            if attempt < retries:
                print(f"  network error; waiting 10s before one retry", flush=True)
                time.sleep(10)
                continue
            raise RuntimeError(f"GET {path} failed: {last_err}") from None
    raise RuntimeError(f"GET {path} failed: {last_err}")


def main() -> None:
    refresh_lists = "--lists" in sys.argv
    key = os.environ.get("GENRANK_API_KEY")
    if not key:
        sys.exit("GENRANK_API_KEY is not available in this shell (vault secret).")

    call_log_path = ROOT / "data" / "call_log.json"
    call_log = json.loads(call_log_path.read_text(encoding="utf-8")) if call_log_path.exists() else []

    def record(path: str, status: int, hdr: dict | None, note: str = ""):
        entry = {
            "at": now_kst(),
            "path": path,
            "status": status,
            "note": note,
        }
        if hdr:
            for k in ("X-RateLimit-Remaining", "X-Quota-Remaining", "X-Quota-Month-Remaining"):
                if k in hdr:
                    entry[k] = hdr[k]
        call_log.append(entry)
        call_log_path.write_text(json.dumps(call_log, ensure_ascii=False, indent=1), encoding="utf-8")

    # 1) Four core list calls (skipped when already saved unless --lists).
    for i, (path, name) in enumerate(LISTS):
        if (RAW / name).exists() and not refresh_lists:
            continue
        body, hdr, status = api_get(path, key)
        (RAW / name).write_text(body.decode("utf-8"), encoding="utf-8")
        record(path, status, hdr, "list")
        q = hdr.get("X-Quota-Remaining", "?")
        print(f"{path} -> {status}, {len(body):,} bytes, day quota left: {q}", flush=True)
        if i < len(LISTS) - 1:
            time.sleep(SLEEP)

    cats = load_raw("categories.json")
    if not cats:
        sys.exit("categories.json missing; run without --lists first.")
    by_key = {c["key"]: c for c in cats["categories"]}

    # 2) Entity overviews for every top-three candidate of the featured shelves.
    targets: list[dict] = []
    seen = set()
    for k in ALL_FEATURED:
        c = by_key.get(k)
        if not c:
            raise SystemExit(f"category missing from /categories: {k}")
        for rank, leader in enumerate(c.get("leaders", [])[:3], start=1):
            if leader["id"] not in seen:
                seen.add(leader["id"])
                targets.append(
                    {
                        "id": leader["id"],
                        "slug": leader["slug"],
                        "name": leader["name"],
                        "score": leader["score"],
                        "category": k,
                        "rank": rank,
                    }
                )

    fetched = 0
    for t in targets:
        out = RAW / f"overview_{t['id']}.json"
        if out.exists():
            continue
        if fetched > 0:
            time.sleep(SLEEP)
        path = f"/entities/{urllib.parse.quote(t['id'])}/overview?language=ko"
        body, hdr, status = api_get(path, key)
        data = json.loads(body.decode("utf-8"))
        out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        record(path, status, hdr, f"overview {t['slug']}")
        fetched += 1
        q = hdr.get("X-Quota-Remaining", "?")
        print(f"overview {t['rank']}. {t['name']} ({t['category']}) -> {status}, day quota left: {q}", flush=True)

    # 3) Assemble the snapshot (facts only; no credentials or headers).
    runs = load_raw("runs.json")
    categories = load_raw("categories.json")
    sources = load_raw("sources.json")
    models = load_raw("models.json")
    completed = [r for r in runs["runs"] if r.get("scope") == "national" and r.get("status") == "completed"]
    latest = completed[0]
    week_start = latest["week_start"]
    # GenRank's edition week counts Sundays from the Sunday on/before Jan 1.
    # Verified on the public category page: week_start 2026-12-27 -> 2026-53.
    y, m, d = [int(x) for x in week_start.split("-")]
    jan1 = datetime(y, 1, 1)
    first_sunday = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)
    week_no = (datetime(y, m, d) - first_sunday).days // 7 + 1

    overviews = {}
    for t in targets:
        p = RAW / f"overview_{t['id']}.json"
        if p.exists():
            overviews[t["id"]] = json.loads(p.read_text(encoding="utf-8"))

    rounds = []
    for k, label, prompt in ROUND_CATEGORIES:
        c = by_key[k]
        cands = []
        for rank, leader in enumerate(c["leaders"][:3], start=1):
            cands.append(
                {
                    "rank": rank,
                    "id": leader["id"],
                    "slug": leader["slug"],
                    "name": leader["name"],
                    "score": leader["score"],
                }
            )
        rounds.append({"key": k, "label": label, "prompt": prompt, "candidates": cands})

    snapshot = {
        "meta": {
            "fetched_at": now_kst(),
            "source": "GenRank.com",
            "source_url": "https://www.genrank.com",
            "api_base": BASE,
            "language": "ko",
            "week_start": week_start,
            "week_no": week_no,
            "week_label": f"{y}-{week_no}",
            "edition_date": f"{y}-{m}-{d}",
            "methodology_version": runs["meta"].get("methodology_version"),
            "api_version": runs["meta"].get("api_version"),
            "run": {
                "id": latest["id"],
                "trigger_type": latest["trigger_type"],
                "status": latest["status"],
                "questions_total": latest["questions_total"],
                "questions_completed": latest["questions_completed"],
                "started_at": latest["started_at"],
                "completed_at": latest["completed_at"],
            },
            "recent_runs": [
                {kk: r.get(kk) for kk in ("week_start", "status", "questions_total", "questions_completed")}
                for r in runs["runs"]
            ],
            "category_total": categories.get("total"),
            "round_categories": [k for k, _, _ in ROUND_CATEGORIES],
            "detail_categories": [k for k, _ in DETAIL_CATEGORIES],
            "featured_categories": ALL_FEATURED,
            "entity_ids": [t["id"] for t in targets],
            "attribution": "Source: GenRank.com",
        },
        "runs": runs,
        "categories": categories,
        "sources": sources,
        "models": models,
        "rounds": rounds,
        "overviews": overviews,
    }
    out = ROOT / "data" / "genrank_snapshot.json"
    out.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    print(f"snapshot saved: {out.relative_to(ROOT)} | categories={categories.get('total')} "
          f"| overviews={len(overviews)} | this run fetched {fetched} overviews")


if __name__ == "__main__":
    main()
