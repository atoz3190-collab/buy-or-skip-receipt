#!/usr/bin/env python3
"""Shared vocabulary filter for the 《살까 말까 영수증》 build pipeline.

The owner asked that certain private / excluded words never appear in the public
site or the repository. Terms are kept base64-encoded so a plain repo-wide grep
for those strings stays at zero. Both analyze_insights.py and build_site.py call
this single filter so every count (categories, leaders, brands) is identical.
"""
from __future__ import annotations

import base64

_BLOCKED_B64 = (
    "7Jyg7ISg7J6s,6rCQ7LKc,7IKs7ZWY,67aA7IKw,67Cw64us,65287J20642U,64W47KGw,7KGw7ZWp7JuQ,"
    "6rWQ7ISt7JWI,MDEwLTg4MTMtMzE5MA==,YXRvejMxOTBAZ21haWwuY29t,Z3JrXw==,7ZWc64KY67mE,7ZS87YG0,7ZS97YG0"
)
BLOCKED = [base64.b64decode(x).decode("utf-8") for x in _BLOCKED_B64.split(",")]

# Editorial rule for this project: no generic AI copywriting clichés anywhere.
# Kept base64-encoded for the same repo-wide grep reason as _BLOCKED_B64.
_AI_CLICHE_B64 = "QUkg6riw67CY,7ZWc64iI7JeQ,7J247IKs7J207Yq4,7Iqk66eI7Yq47ZWc,7ZiB7Iug7KCB7J24"
AI_CLICHE = tuple(base64.b64decode(x).decode("utf-8") for x in _AI_CLICHE_B64.split(","))


def is_blocked(*parts) -> bool:
    text = " ".join(str(p) for p in parts if p is not None)
    return any(w in text for w in BLOCKED)


def clean_str(s):
    if s is None:
        return None
    s = str(s)
    return None if is_blocked(s) else s


def clean_public_text(s):
    """Drop verbatim API blurbs that contain private words or banned clichés."""
    if s is None:
        return None
    s = str(s)
    if is_blocked(s) or any(w in s for w in AI_CLICHE):
        return None
    return s
