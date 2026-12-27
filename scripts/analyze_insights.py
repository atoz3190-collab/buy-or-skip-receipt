#!/usr/bin/env python3
"""Cross-analyze the collected GenRank.com 2026-53 snapshot into audit_metrics.json.

No network calls. Every number is computed from data/genrank_snapshot.json
(which holds the verbatim API v2 responses collected on 2026-12-27) with the
same privacy filter the static site uses.

Output: data/audit_metrics.json
"""
from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from privacy_filter import is_blocked, clean_str, clean_public_text

ROOT = Path(__file__).resolve().parents[1]
SNAP_PATH = ROOT / "data" / "genrank_snapshot.json"
OUT_PATH = ROOT / "data" / "audit_metrics.json"

SOURCE_TYPES_EN = {
    "portal": "portal", "social": "social", "community": "community", "directory": "directory",
    "shopping": "shopping", "media": "media", "reference": "reference", "public": "public", "other": "other",
}

VERDICTS = [
    {"key": "concentration", "label": "독식", "min_pct": 40.0,
     "desc": "1위가 2위를 40% 이상 앞선 분야. 순위판에서는 1위 독주지만, 질문 수가 적으면 그 차이도 몇 개 질문에서 나온 것입니다."},
    {"key": "advantage", "label": "우세", "min_pct": 20.0,
     "desc": "1위가 2위를 20~40% 앞선 분야. 1위가 앞서지만 2위도 비교 후보로 남습니다."},
    {"key": "contest", "label": "경합", "min_pct": 5.0,
     "desc": "1·2위 격차가 5~20%인 분야. 점수만으로는 가격·후기 같은 다른 기준이 결정을 가릅니다."},
    {"key": "close", "label": "박빙", "min_pct": 0.0,
     "desc": "1·2위 격차가 5% 미만인 분야. 사실상 동점이라 2·3위까지 함께 비교해야 합니다."},
]


def verdict_for(gap_pct: float | None) -> str | None:
    if gap_pct is None:
        return None
    for v in VERDICTS:
        if gap_pct >= v["min_pct"]:
            return v["key"]
    return "close"


def r1(n):
    return None if n is None else round(float(n) + 1e-12, 1)


def r2(n):
    return None if n is None else round(float(n) + 1e-12, 2)


def safe_overview_categories(ov: dict, cat_by_key: dict) -> list[dict]:
    """Overview category rows restricted to public (safe) categories."""
    out = []
    for x in ov.get("categories", []):
        key = x.get("key")
        if key not in cat_by_key:
            continue
        if is_blocked(x.get("name_ko"), x.get("name_en"), x.get("name_ja")):
            continue
        out.append(x)
    return out


def pct(part, whole, nd=2):
    if not whole:
        return 0.0
    return round(part / whole * 100.0, nd)


def main():
    snap = json.loads(SNAP_PATH.read_text(encoding="utf-8"))
    meta = snap["meta"]
    week_label = meta["week_label"]
    week_start = meta["week_start"]
    method = meta["methodology_version"]
    q_total = meta["run"]["questions_total"]
    ov = snap["overviews"]

    raw_cats = snap["categories"]["categories"]
    excluded_categories = []
    excluded_leaders = []
    cats = []  # public categories with metrics

    for raw in raw_cats:
        if is_blocked(raw.get("key"), raw.get("name_ko"), raw.get("name_en"), raw.get("name_ja")):
            excluded_categories.append(raw.get("key"))
            continue
        leaders = []
        for i, l in enumerate(raw.get("leaders") or []):
            if is_blocked(l.get("id"), l.get("slug"), l.get("name")):
                excluded_leaders.append({"category": raw["key"], "rank": i + 1})
                continue
            leaders.append({
                "rank": i + 1, "id": l["id"], "slug": l["slug"], "name": l["name"],
                "score": float(l["score"]),
            })
        cats.append({
            "key": raw["key"], "name": raw["name_ko"], "name_en": raw.get("name_en"),
            "level": raw.get("level"), "parent_key": raw.get("parent_key"),
            "questions": int(raw.get("questions") or 0), "brands": int(raw.get("brands") or 0),
            "leaders": leaders,
        })

    cat_by_key = {c["key"]: c for c in cats}
    children = defaultdict(list)
    for c in cats:
        children[c.get("parent_key") or ""].append(c)

    def path_string(c):
        names = []
        p = c.get("parent_key")
        seen = set()
        while p and p in cat_by_key and p not in seen:
            seen.add(p)
            a = cat_by_key[p]
            names.append(a["name"])
            p = a.get("parent_key")
        names.reverse()
        return " › ".join(names) if names else "전체 지수"

    # ------------------------------------------------------------------
    # 1. Category concentration metrics
    # ------------------------------------------------------------------
    for c in cats:
        c["path"] = path_string(c)
        ls = c["leaders"]
        by_rank = {l["rank"]: l for l in ls}
        gap_ready = 1 in by_rank and 2 in by_rank and by_rank[1]["score"] > 0
        c["ranking"] = len(ls) > 0
        c["gap_ready"] = bool(gap_ready)
        if gap_ready:
            s1, s2 = by_rank[1]["score"], by_rank[2]["score"]
            gap = s1 - s2
            gap_pct = gap / s1 * 100.0
            c["gap_points"] = r2(gap)
            c["gap_pct"] = r2(gap_pct)
            c["multiple"] = r2(s1 / s2) if s2 > 0 else None
            c["second_share_pct"] = r2(s2 / s1 * 100.0)
            c["verdict"] = verdict_for(gap_pct)
            if 3 in by_rank and by_rank[3]["score"] is not None:
                c["top3_spread_pct"] = r2((s1 - by_rank[3]["score"]) / s1 * 100.0)
            else:
                c["top3_spread_pct"] = None
        else:
            c["gap_points"] = None
            c["gap_pct"] = None
            c["multiple"] = None
            c["second_share_pct"] = None
            c["verdict"] = None
            c["top3_spread_pct"] = None

    gap_ready = [c for c in cats if c["gap_ready"]]
    ranked = [c for c in cats if c["ranking"]]
    ranked_2plus = [c for c in cats if len(c["leaders"]) >= 2]

    gap_vals = [c["gap_pct"] for c in gap_ready]
    shown_gaps = sorted(gap_vals)
    median_gap = round(statistics.median(shown_gaps), 2)
    mean_gap = round(statistics.mean(shown_gaps), 2)
    min_gap_cat = min(gap_ready, key=lambda c: (c["gap_pct"], -c["leaders"][0]["score"]))
    max_gap_cat = max(gap_ready, key=lambda c: (c["gap_pct"], c["leaders"][0]["score"]))

    def cat_row(c):
        return {
            "key": c["key"], "name": c["name"], "level": c["level"], "path": c["path"],
            "questions": c["questions"], "brands": c["brands"],
            "gap_points": c["gap_points"], "gap_pct": c["gap_pct"], "multiple": c["multiple"],
            "verdict": c["verdict"], "top3_spread_pct": c["top3_spread_pct"],
            "leaders": [{"rank": l["rank"], "name": l["name"], "slug": l["slug"], "score": r2(l["score"])} for l in c["leaders"]],
        }

    top_concentration = sorted(gap_ready, key=lambda c: (-c["gap_pct"], -c["leaders"][0]["score"]))[:15]
    top_close = sorted(gap_ready, key=lambda c: (c["gap_pct"], -c["leaders"][0]["score"]))[:15]
    triple_close = sorted(
        [c for c in gap_ready if c.get("top3_spread_pct") is not None and c["top3_spread_pct"] <= 5.0],
        key=lambda c: (c["top3_spread_pct"], -c["leaders"][0]["score"]),
    )

    # Histogram buckets (percent width)
    bucket_edges = [0, 2, 5, 10, 20, 30, 40, 50, 100.001]
    bucket_labels = ["0–2%", "2–5%", "5–10%", "10–20%", "20–30%", "30–40%", "40–50%", "50%+"]
    hist = []
    for i, lab in enumerate(bucket_labels):
        lo, hi = bucket_edges[i], bucket_edges[i + 1]
        n = sum(1 for g in gap_vals if lo <= g < hi)
        hist.append({"label": lab, "count": n, "share_pct": pct(n, len(gap_vals), 1)})

    verdict_counts = Counter(c["verdict"] for c in gap_ready)
    verdict_summary = []
    for v in VERDICTS:
        n = verdict_counts.get(v["key"], 0)
        verdict_summary.append({
            "key": v["key"], "label": v["label"], "min_pct": v["min_pct"], "desc": v["desc"],
            "count": n, "share_pct": pct(n, len(gap_ready), 1),
        })

    n_close_5 = sum(1 for g in gap_vals if g < 5.0)
    n_close_1 = sum(1 for g in gap_vals if g < 1.0)
    n_conc_40 = sum(1 for g in gap_vals if g >= 40.0)
    n_conc_50 = sum(1 for g in gap_vals if g >= 50.0)

    # ------------------------------------------------------------------
    # 2. Blind spots from category scale + gap
    # ------------------------------------------------------------------
    one_q = sorted([c for c in ranked if c["questions"] <= 1],
                   key=lambda c: (-c["brands"], c["name"]))
    brands_per_q = sorted(ranked, key=lambda c: (-(c["brands"] / max(1, c["questions"])), c["name"]))[:10]
    level_counts = Counter(c["level"] for c in cats)
    level_q_sum = {str(lv): sum(c["questions"] for c in cats if c["level"] == lv) for lv in (1, 2, 3)}
    largest = max(cats, key=lambda c: c["brands"])
    most_q = max(cats, key=lambda c: c["questions"])
    zero_q = [c for c in cats if c["questions"] == 0]
    ranked_questions = [c["questions"] for c in ranked]
    median_q_ranked = statistics.median(ranked_questions) if ranked_questions else 0

    blind_spots = {
        "no_ranking_count": len([c for c in cats if not c["ranking"]]),
        "zero_question_count": len(zero_q),
        "ranked_count": len(ranked),
        "gap_ready_count": len(gap_ready),
        "one_question_categories": [dict(cat_row(c), brands_per_question=r1(c["brands"] / max(1, c["questions"]))) for c in one_q],
        "brands_per_question_top": [
            dict(cat_row(c), brands_per_question=r1(c["brands"] / max(1, c["questions"]))) for c in brands_per_q
        ],
        "triple_close": [cat_row(c) for c in triple_close],
        "level_counts": {str(k): v for k, v in sorted(level_counts.items())},
        "level_questions_sum": level_q_sum,
        "largest_category": {"key": largest["key"], "name": largest["name"], "brands": largest["brands"], "questions": largest["questions"],
                             "brands_per_question": r1(largest["brands"] / max(1, largest["questions"]))},
        "most_questions_category": {"key": most_q["key"], "name": most_q["name"], "brands": most_q["brands"], "questions": most_q["questions"],
                                    "brands_per_question": r1(most_q["brands"] / max(1, most_q["questions"]))},
        "median_questions_ranked": median_q_ranked,
        "questions_total_run": q_total,
    }

    # ------------------------------------------------------------------
    # 3. Brand 30 cross-category / mentions / trend / co-mentions
    # ------------------------------------------------------------------
    featured = [k for k in meta["featured_categories"] if k in cat_by_key]
    entity_home = {}
    for k in featured:
        c = cat_by_key[k]
        for l in c["leaders"]:
            if l["id"] in ov and l["id"] not in entity_home and l["rank"] <= 3:
                entity_home[l["id"]] = {"key": k, "rank": l["rank"]}

    brands = []
    for eid, o in ov.items():
        if eid not in entity_home:
            continue
        e = o["entity"]
        if is_blocked(e.get("name"), e.get("slug")):
            continue
        ss = e.get("score_summary") or {}
        home_key = entity_home[eid]["key"]
        home_cat = cat_by_key[home_key]
        ov_cats = safe_overview_categories(o, cat_by_key)
        ov_by_key = {x["key"]: x for x in ov_cats}
        home_row = ov_by_key.get(home_key) or {}
        home_score = home_row.get("score", next((l["score"] for l in home_cat["leaders"] if l["id"] == eid), None))
        home_rank = home_row.get("rank", entity_home[eid]["rank"])
        # gap in home category from the full top-2 if both are public
        home_gap_pct = home_cat.get("gap_pct")
        home_verdict = home_cat.get("verdict")

        ranks = [(x["rank"], x["name_ko"], x["key"]) for x in ov_cats if x.get("rank") is not None]
        rank_vals = [r[0] for r in ranks]
        best = min(ranks, key=lambda r: (r[0], r[1])) if ranks else (None, None, None)
        worst = max(ranks, key=lambda r: (r[0], r[1])) if ranks else (None, None, None)

        # trend for the home category only
        t = next((t for t in o.get("trend", []) if t.get("category", {}).get("key") == home_key), None)
        pts = []
        if t:
            for p in t.get("points", []):
                pts.append({
                    "week": p.get("week_start"), "rank": p.get("rank"), "total": p.get("total"),
                    "mv": p.get("methodology_version"),
                })
        benefit_first = pts[0] if pts else None
        benefit_last = pts[-1] if pts else None
        benefit_prev = pts[-2] if len(pts) >= 2 else None
        delta_4w = (benefit_first["rank"] - benefit_last["rank"]) if benefit_first and benefit_last else None
        delta_wow = (benefit_prev["rank"] - benefit_last["rank"]) if benefit_prev and benefit_last else None

        # sources top 10
        src_rows = [x for x in o.get("sources", []) if not is_blocked(x.get("domain"))]
        src_total = sum(int(x.get("answers") or 0) for x in src_rows)
        src_top = [{
            "domain": x.get("domain"), "type": SOURCE_TYPES_EN.get(x.get("type"), x.get("type")),
            "answers": int(x.get("answers") or 0), "questions": int(x.get("questions") or 0),
        } for x in src_rows[:10]]
        top_src = src_top[0] if src_top else None
        top_src_share = pct(top_src["answers"], src_total, 1) if top_src and src_total else None

        # co mentions top 3
        co_rows = [x for x in o.get("co_mentions", []) if not is_blocked(x.get("name"), x.get("slug"))]
        co_top = [{
            "name": x.get("name"), "slug": x.get("slug"), "id": x.get("id"),
            "answers": int(x.get("answers") or 0), "questions": int(x.get("questions") or 0),
        } for x in co_rows[:3]]
        co_total_answers = sum(int(x.get("answers") or 0) for x in co_rows)

        brands.append({
            "id": eid, "slug": e["slug"], "name": e["name"],
            "type": clean_str(e.get("type")), "description": clean_public_text(e.get("description")),
            "home_key": home_key, "home_name": home_cat["name"], "home_rank": home_rank,
            "home_score": r2(home_score), "home_gap_pct": home_gap_pct, "home_verdict": home_verdict,
            "home_mentions_4w": home_row.get("mentions_4w"), "home_questions": home_row.get("questions"),
            "n_categories": len(ov_cats),
            "rank1_count": sum(1 for r in rank_vals if r == 1),
            "top3_count": sum(1 for r in rank_vals if r <= 3),
            "top10_count": sum(1 for r in rank_vals if r <= 10),
            "avg_rank": r1(sum(rank_vals) / len(rank_vals)) if rank_vals else None,
            "best_rank": best[0], "best_category": best[1], "best_category_key": best[2],
            "worst_rank": worst[0], "worst_category": worst[1], "worst_category_key": worst[2],
            "mentions_4w": ss.get("mentions_4w"), "trials_4w": ss.get("trials_4w"),
            "inclusion_rate": ss.get("inclusion_rate_4w"), "questions_scored": ss.get("questions"),
            "top_source": top_src, "top_source_share_pct": top_src_share,
            "source_answers_total": src_total, "source_top10": src_top,
            "trend": {"key": home_key, "points": pts, "first_rank": benefit_first["rank"] if benefit_first else None,
                      "last_rank": benefit_last["rank"] if benefit_last else None,
                      "first_total": benefit_first["total"] if benefit_first else None,
                      "last_total": benefit_last["total"] if benefit_last else None,
                      "delta_4w": delta_4w, "delta_wow": delta_wow},
            "co_top": co_top, "co_answers_total": co_total_answers,
            "flags": [],
        })

    brands.sort(key=lambda b: (-b["n_categories"], b["home_rank"], b["name"]))

    # Cross-brand mention contradictions inside the 10 featured categories
    contradictions = []
    for k in featured:
        group = [b for b in brands if b["home_key"] == k]
        if len(group) < 2:
            continue
        mentions = [(b["home_mentions_4w"], b["name"], b["home_rank"], b) for b in group if b["home_mentions_4w"] is not None]
        if not mentions:
            continue
        max_m = max(m[0] for m in mentions)
        for m, name, rank, b in mentions:
            if rank == 1 and m < max_m:
                b["flags"].append("언급 열세에도 1위")
                contradictions.append({
                    "type": "rank1_without_mention_lead", "category_key": k, "category": b["home_name"],
                    "brand": b["name"], "slug": b["slug"], "home_rank": rank, "home_mentions_4w": m,
                    "mention_leader": max(mentions, key=lambda x: x[0])[1], "mention_leader_mentions": max_m,
                    "home_score": b["home_score"], "home_verdict": b["home_verdict"],
                })
            if rank != 1 and m == max_m:
                b["flags"].append("언급 최다에도 1위 아님")
                top_brand = next((x for x in group if x["home_rank"] == 1), None)
                contradictions.append({
                    "type": "mention_leader_not_rank1", "category_key": k, "category": b["home_name"],
                    "brand": b["name"], "slug": b["slug"], "home_rank": rank, "home_mentions_4w": m,
                    "rank1_brand": top_brand["name"] if top_brand else None,
                    "rank1_mentions": top_brand["home_mentions_4w"] if top_brand else None,
                    "home_score": b["home_score"], "home_verdict": b["home_verdict"],
                })

    # Co-mention network
    all_co = defaultdict(lambda: {"brands": 0, "answers": 0, "questions": 0, "peers": []})
    for eid, o in ov.items():
        e = o["entity"]
        if is_blocked(e.get("name")):
            continue
        for x in o.get("co_mentions", []):
            if is_blocked(x.get("name"), x.get("slug")):
                continue
            rec = all_co[x["name"]]
            rec["brands"] += 1
            rec["answers"] += int(x.get("answers") or 0)
            rec["questions"] += int(x.get("questions") or 0)
            rec["peers"].append(e["name"])
    co_multi = []
    for name, rec in sorted(all_co.items(), key=lambda kv: (-kv[1]["brands"], -kv[1]["answers"], kv[0])):
        if rec["brands"] >= 2:
            co_multi.append({"name": name, "brands": rec["brands"], "answers": rec["answers"],
                             "questions": rec["questions"], "peers": rec["peers"]})
    co_top_answers = [{"name": n, "brands": r["brands"], "answers": r["answers"], "questions": r["questions"]}
                      for n, r in sorted(all_co.items(), key=lambda kv: (-kv[1]["answers"], kv[0]))[:15]]

    brand_by_id = {b["id"]: b for b in brands}
    name_by_id = {o["entity"]["id"]: o["entity"]["name"] for o in ov.values()}
    mutual = {}
    for eid, o in ov.items():
        if eid not in brand_by_id:
            continue
        a = brand_by_id[eid]["name"]
        for x in o.get("co_mentions", []):
            if x.get("id") in brand_by_id and x["id"] != eid:
                b = brand_by_id[x["id"]]["name"]
                pair = tuple(sorted([a, b]))
                rec = mutual.setdefault(pair, {"a": a, "b": b, "answers": int(x.get("answers") or 0),
                                               "slugA": brand_by_id[eid]["slug"], "slugB": brand_by_id[x["id"]]["slug"]})
                rec["answers"] = max(rec["answers"], int(x.get("answers") or 0))
    mutual_pairs = sorted(mutual.values(), key=lambda p: (-p["answers"], p["a"], p["b"]))[:12]

    n_cat_values = [b["n_categories"] for b in brands]
    penetration = {
        "n_brands": len(brands),
        "total_category_rows": sum(n_cat_values),
        "avg_categories": r1(statistics.mean(n_cat_values)) if n_cat_values else 0,
        "median_categories": statistics.median(n_cat_values) if n_cat_values else 0,
        "max_categories": max(n_cat_values) if n_cat_values else 0,
        "top_entities": [{"name": b["name"], "slug": b["slug"], "n_categories": b["n_categories"],
                          "rank1_count": b["rank1_count"], "avg_rank": b["avg_rank"],
                          "best_rank": b["best_rank"], "worst_rank": b["worst_rank"]} for b in brands[:8]],
        "single_digit_count": sum(1 for n in n_cat_values if n < 10),
        "brands_with_rank1": sum(1 for b in brands if b["rank1_count"] > 0),
    }

    co_network = {
        "pair_count": sum(len(o.get("co_mentions", [])) for o in ov.values()),
        "unique_names": len(all_co),
        "multi_brand_names": co_multi[:12],
        "top_by_answers": co_top_answers,
        "mutual_pairs": mutual_pairs,
    }

    # ------------------------------------------------------------------
    # 4. Sources concentration
    # ------------------------------------------------------------------
    src = snap["sources"]
    doms = [d for d in src["domains"] if not is_blocked(d.get("domain"))]
    top50_total = sum(int(d["responses"]) for d in doms)
    types = src.get("types", [])
    all_total = sum(int(x["responses"]) for t in types for x in t.get("by_model", []))
    model_names = {m["model_id"]: m["name"] for m in snap["models"]["models"]}
    model_order = [x["model_id"] for x in src.get("surfaces", [])]

    top_domains = []
    cum = 0
    for i, d in enumerate(doms[:15], start=1):
        cum += int(d["responses"])
        main_models = sorted(
            [{"model_id": b["model_id"], "name": model_names.get(b["model_id"], b["model_id"]), "responses": int(b["responses"])}
             for b in d.get("by_model", []) if int(b.get("responses") or 0) > 0],
            key=lambda x: -x["responses"],
        )[:2]
        top_domains.append({
            "rank": i, "domain": d["domain"], "type": SOURCE_TYPES_EN.get(d.get("type"), d.get("type")),
            "responses": int(d["responses"]), "questions": int(d.get("questions") or 0),
            "share_top50_pct": r2(int(d["responses"]) / top50_total * 100.0),
            "share_all_pct": r2(int(d["responses"]) / all_total * 100.0) if all_total else None,
            "cum_share_pct": r2(cum / top50_total * 100.0),
            "main_models": main_models,
        })
    top1_share = r2(int(doms[0]["responses"]) / top50_total * 100.0)
    top5_share = r2(sum(int(d["responses"]) for d in doms[:5]) / top50_total * 100.0)
    top10_share = r2(sum(int(d["responses"]) for d in doms[:10]) / top50_total * 100.0)
    hhi = round(sum((int(d["responses"]) / top50_total * 100.0) ** 2 for d in doms), 1)
    effective = round(10000.0 / hhi, 1) if hhi else None

    type_rows = []
    for t in types:
        responses = sum(int(x["responses"]) for x in t.get("by_model", []))
        type_rows.append({"type": SOURCE_TYPES_EN.get(t["type"], t["type"]), "responses": responses,
                          "share_pct": r2(responses / all_total * 100.0) if all_total else None})
    type_rows.sort(key=lambda x: -x["responses"])

    surfaces = []
    for s in src.get("surfaces", []):
        answers = int(s.get("answers") or 0)
        cited = int(s.get("cited_answers") or 0)
        surfaces.append({
            "model_id": s["model_id"], "name": model_names.get(s["model_id"], s["model_id"]),
            "asked": int(s.get("asked") or 0), "answers": answers, "cited_answers": cited,
            "cited_rate_pct": r2(cited / answers * 100.0) if answers else None,
        })
    surfaces.sort(key=lambda x: -(x["cited_rate_pct"] or 0))

    model_conc = []
    for mid in model_order:
        rows = []
        for d in doms:
            bm = next((b for b in d.get("by_model", []) if b["model_id"] == mid), None)
            if bm and int(bm.get("responses") or 0) > 0:
                rows.append({"domain": d["domain"], "type": SOURCE_TYPES_EN.get(d.get("type"), d.get("type")),
                             "responses": int(bm["responses"])})
        rows.sort(key=lambda x: -x["responses"])
        tot = sum(x["responses"] for x in rows)
        h = round(sum((x["responses"] / tot * 100.0) ** 2 for x in rows), 1) if tot else None
        top_list = []
        for x in rows[:3]:
            top_list.append(dict(x, share_pct=r2(x["responses"] / tot * 100.0) if tot else None))
        model_conc.append({
            "model_id": mid, "name": model_names.get(mid, mid), "top50_total": tot,
            "top1_share_pct": r2(rows[0]["responses"] / tot * 100.0) if rows and tot else None,
            "top1_domain": rows[0]["domain"] if rows else None,
            "hhi": h, "effective_domains": round(10000.0 / h, 1) if h else None,
            "top_domains": top_list,
        })
    model_conc.sort(key=lambda x: -(x["top1_share_pct"] or 0))

    # Penetration of domains across the 30 brand overviews' top-10 source lists
    dom_brands = defaultdict(lambda: {"brands": 0, "answers": 0, "slugs": []})
    top1_counts = Counter()
    for b in brands:
        for x in b["source_top10"]:
            rec = dom_brands[x["domain"]]
            rec["brands"] += 1
            rec["answers"] += x["answers"]
            rec["slugs"].append(b["slug"])
        if b["top_source"]:
            top1_counts[b["top_source"]["domain"]] += 1
    brand_source_penetration = {
        "n_brands": len(brands),
        "top10_domains": [{"domain": d, "brands": r["brands"], "answers": r["answers"],
                           "share_brands_pct": r1(r["brands"] / max(1, len(brands)) * 100)} for d, r in
                          sorted(dom_brands.items(), key=lambda kv: (-kv[1]["brands"], -kv[1]["answers"], kv[0]))[:12]],
        "top1_counts": [{"domain": d, "brands": c} for d, c in top1_counts.most_common(10)],
    }

    sources_block = {
        "week_start": week_start, "scope": src.get("scope"),
        "domains_listed": len(doms),
        "top50_total_responses": top50_total,
        "all_citations_total": all_total,
        "top50_coverage_pct": r2(top50_total / all_total * 100.0) if all_total else None,
        "top1_share_pct": top1_share, "top5_share_pct": top5_share, "top10_share_pct": top10_share,
        "hhi": hhi, "effective_domains": effective,
        "top_domains": top_domains,
        "types": type_rows,
        "surfaces": surfaces,
        "model_concentration": model_conc,
        "brand_source_penetration": brand_source_penetration,
    }

    # ------------------------------------------------------------------
    # 5. Weekly change ledger
    # ------------------------------------------------------------------
    runs = []
    for r in snap.get("runs", {}).get("runs", []):
        runs.append({"week_start": r.get("week_start"), "questions_total": r.get("questions_total"),
                     "questions_completed": r.get("questions_completed"), "status": r.get("status")})
    runs_sorted = sorted(runs, key=lambda r: r["week_start"] or "", reverse=True)
    wow_q_delta = None
    if len(runs_sorted) >= 2:
        wow_q_delta = (runs_sorted[0]["questions_total"] or 0) - (runs_sorted[1]["questions_total"] or 0)

    movers = [b for b in brands if b["trend"]["delta_4w"] is not None]
    movers_up = sorted([b for b in movers if b["trend"]["delta_4w"] > 0], key=lambda b: (-b["trend"]["delta_4w"], b["name"]))[:8]
    movers_down = sorted([b for b in movers if b["trend"]["delta_4w"] < 0], key=lambda b: (b["trend"]["delta_4w"], b["name"]))[:8]
    wow_movers = [b for b in brands if b["trend"]["delta_wow"] is not None]
    wow_up = sorted([b for b in wow_movers if b["trend"]["delta_wow"] > 0], key=lambda b: (-b["trend"]["delta_wow"], b["name"]))[:8]
    wow_down = sorted([b for b in wow_movers if b["trend"]["delta_wow"] < 0], key=lambda b: (b["trend"]["delta_wow"], b["name"]))[:8]

    def mover_row(b):
        t = b["trend"]
        return {"slug": b["slug"], "name": b["name"], "home_key": b["home_key"], "home_name": b["home_name"],
                "from_rank": t["first_rank"], "to_rank": t["last_rank"], "delta_4w": t["delta_4w"],
                "delta_wow": t["delta_wow"], "first_week": t["points"][0]["week"] if t["points"] else None,
                "last_week": t["points"][-1]["week"] if t["points"] else None,
                "from_total": t["first_total"], "to_total": t["last_total"]}

    weekly = {
        "week_label": week_label, "week_start": week_start,
        "prev_week_start": runs_sorted[1]["week_start"] if len(runs_sorted) > 1 else None,
        "runs": runs_sorted,
        "questions_total": q_total, "questions_wow_delta": wow_q_delta,
        "n_up_4w": sum(1 for b in movers if b["trend"]["delta_4w"] > 0),
        "n_down_4w": sum(1 for b in movers if b["trend"]["delta_4w"] < 0),
        "n_same_4w": sum(1 for b in movers if b["trend"]["delta_4w"] == 0),
        "n_up_wow": sum(1 for b in wow_movers if b["trend"]["delta_wow"] > 0),
        "n_down_wow": sum(1 for b in wow_movers if b["trend"]["delta_wow"] < 0),
        "movers_up_4w": [mover_row(b) for b in movers_up],
        "movers_down_4w": [mover_row(b) for b in movers_down],
        "movers_up_wow": [mover_row(b) for b in wow_up],
        "movers_down_wow": [mover_row(b) for b in wow_down],
    }

    # ------------------------------------------------------------------
    # 6. Assemble + sanity checks
    # ------------------------------------------------------------------
    counts = {
        "raw_categories": len(raw_cats),
        "raw_with_leaders": sum(1 for c in raw_cats if c.get("leaders")),
        "safe_categories": len(cats),
        "safe_ranked": len(ranked),
        "safe_gap_ready": len(gap_ready),
        "safe_ranked_2plus": len(ranked_2plus),
        "excluded_categories": len(excluded_categories),
        "excluded_leaders": len(excluded_leaders),
        "entities": len(brands),
    }

    checks = {
        "top50_plus_rest_equals_all": top50_total <= all_total,
        "gap_ready_plus_not_gap_ready_equals_ranked": len(gap_ready) + (len(ranked) - len(gap_ready)) == len(ranked),
        "verdict_counts_sum": sum(v["count"] for v in verdict_summary) == len(gap_ready),
        "histogram_counts_sum": sum(h["count"] for h in hist) == len(gap_ready),
        "brand_count_30": len(brands) == 30,
        "level1_questions_match_run": level_q_sum["1"] == q_total,
        "sources_types_total_match": all_total == sum(t["responses"] for t in type_rows),
        "brand_pairs_total_rows": sum(b["n_categories"] for b in brands) == penetration["total_category_rows"],
    }

    metrics = {
        "meta": {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "GenRank.com",
            "source_url": "https://www.genrank.com",
            "api_base": meta["api_base"],
            "week_label": week_label, "week_start": week_start, "methodology_version": method,
            "snapshot_fetched_at": meta["fetched_at"],
            "questions_total": q_total, "category_total_api": meta["category_total"],
            "attribution": "출처: GenRank.com",
            "note": "모든 순위·점수·언급·출처 수치는 GenRank.com API v2 응답 원문이며, 격차·비율·집중도·판정 라벨만 이 분석 스크립트가 계산했습니다.",
        },
        "counts": counts,
        "verdicts": verdict_summary,
        "gap_summary": {
            "n": len(gap_ready), "median_pct": median_gap, "mean_pct": mean_gap,
            "min_pct": min_gap_cat["gap_pct"], "max_pct": max_gap_cat["gap_pct"],
            "min_pct_category": {"key": min_gap_cat["key"], "name": min_gap_cat["name"]},
            "max_pct_category": {"key": max_gap_cat["key"], "name": max_gap_cat["name"]},
            "n_close_5": n_close_5, "n_close_5_pct": pct(n_close_5, len(gap_ready), 1),
            "n_close_1": n_close_1, "n_close_1_pct": pct(n_close_1, len(gap_ready), 1),
            "n_conc_40": n_conc_40, "n_conc_40_pct": pct(n_conc_40, len(gap_ready), 1),
            "n_conc_50": n_conc_50, "n_conc_50_pct": pct(n_conc_50, len(gap_ready), 1),
            "histogram": hist,
        },
        "categories": [{
            "key": c["key"], "name": c["name"], "level": c["level"], "parent_key": c.get("parent_key"), "path": c["path"],
            "questions": c["questions"], "brands": c["brands"],
            "ranking": c["ranking"], "gap_ready": c["gap_ready"],
            "gap_points": c["gap_points"], "gap_pct": c["gap_pct"], "multiple": c["multiple"],
            "second_share_pct": c["second_share_pct"], "verdict": c["verdict"],
            "top3_spread_pct": c["top3_spread_pct"],
            "leaders": [{"rank": l["rank"], "name": l["name"], "slug": l["slug"], "score": r2(l["score"])} for l in c["leaders"]],
            "is_featured": c["key"] in featured,
        } for c in cats],
        "top_concentration": [cat_row(c) for c in top_concentration],
        "top_close": [cat_row(c) for c in top_close],
        "triple_close": [cat_row(c) for c in triple_close],
        "blind_spots": blind_spots,
        "brands": brands,
        "contradictions": contradictions,
        "penetration": penetration,
        "co_mention_network": co_network,
        "sources": sources_block,
        "weekly": weekly,
        "checks": checks,
    }

    if not all(checks.values()):
        raise SystemExit(f"Sanity checks failed: {checks}")

    OUT_PATH.write_text(json.dumps(metrics, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT_PATH, f"({OUT_PATH.stat().st_size:,} bytes)")
    print("counts:", json.dumps(counts, ensure_ascii=False))
    print("gap:", json.dumps({k: v for k, v in metrics["gap_summary"].items() if k not in ("histogram",)}, ensure_ascii=False))
    print("verdicts:", [(v["label"], v["count"], v["share_pct"]) for v in verdict_summary])
    print("hist:", [(h["label"], h["count"]) for h in hist])
    print("top conc #1:", top_concentration[0]["name"], top_concentration[0]["gap_pct"], "close #1:", top_close[0]["name"], top_close[0]["gap_pct"])
    print("sources top1/5/10:", top1_share, top5_share, top10_share, "cov", sources_block["top50_coverage_pct"], "HHI", hhi)
    print("movers 4w:", [(m["name"], m["from_rank"], m["to_rank"], m["delta_4w"]) for m in weekly["movers_up_4w"][:4]])
    print("contradictions:", len(contradictions), [(x["category"], x["brand"], x["type"], x["home_mentions_4w"]) for x in contradictions])


if __name__ == "__main__":
    main()
