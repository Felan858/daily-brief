"""免费模式（不用 AI）：把不同媒体讲同一件事的报道归到一起，
按“有几家媒体在报道”排出今日最重要，摘要用原文导语。"""
from __future__ import annotations

import re
from collections import Counter

from . import CATEGORIES

STOPWORDS = set("""
a an the and or but nor of to in on for with at by from as is are was were be been being has have had do does did
it its this that these those there here after before over under into about against amid among during says said say
will would could can may might should new news live update updates how why what who whom when where which while vs
than then more most less up out off not no yes his her their they them he she we you our your just also only
first last one two three year years day days week today yesterday report reports according amp
""".split())
WORD_RE = re.compile(r"[a-z0-9]+(?:['’][a-z]+)?")
CJK_RE = re.compile(r"[㐀-鿿]+")


def title_tokens(title: str) -> frozenset[str]:
    toks = set()
    for w in WORD_RE.findall(title.lower()):
        w = re.sub(r"['’]s$", "", w)
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        if len(w) >= 3 and w not in STOPWORDS:
            toks.add(w)
    for run in CJK_RE.findall(title):
        toks.update(run[i:i + 2] for i in range(len(run) - 1))
    return frozenset(toks)


def similar(a: frozenset, b: frozenset, cjk: bool) -> bool:
    if not a or not b:
        return False
    shared = len(a & b)
    overlap = shared / min(len(a), len(b))
    if cjk:
        return shared >= 5 and overlap >= 0.35
    if min(len(a), len(b)) == 2:
        return shared == 2
    return shared >= 3 and overlap >= 0.5


def cluster_items(items: list[dict]) -> list[list[dict]]:
    """贪心聚类：每条只和每个簇的“种子标题”比较，避免 A≈B≈C 串成一团。"""
    clusters: list[dict] = []
    for it in items:
        toks = title_tokens(it["title"])
        cjk = bool(CJK_RE.search(it["title"]))
        best, best_shared = None, 0
        for c in clusters:
            if similar(toks, c["seed"], cjk or c["cjk"]):
                shared = len(toks & c["seed"])
                if shared > best_shared:
                    best, best_shared = c, shared
        if best is None:
            clusters.append({"seed": toks, "cjk": cjk, "members": [it]})
        else:
            best["members"].append(it)
    return [c["members"] for c in clusters]


def video_entry(it: dict, summary: str, why: str = "") -> dict:
    return {
        "title": it["title"],
        "channel": it["source"],
        "link": it["link"],
        "thumbnail": f"https://i.ytimg.com/vi/{it.get('video_id', '')}/hqdefault.jpg",
        "summary": summary,
        "why": why,
        "views": it.get("views", 0),
    }


def _make_event(members: list[dict]) -> dict:
    outlets = set()
    for m in members:
        outlets.add(m["source"])
        outlets.update(r["source"] for r in m.get("related", []))
    toks = {id(m): title_tokens(m["title"]) for m in members}
    news = [m for m in members if m["platform"] == "news"] or [m for m in members if m["platform"] != "trends"] or members

    def rep_key(m):
        overlap = sum(len(toks[id(m)] & toks[id(o)]) for o in members if o is not m)
        return (overlap, len(m.get("snippet", "")) > 40, len(m["title"]))

    rep = max(news, key=rep_key)
    summary = rep.get("snippet", "")
    if len(summary) < 40:
        summary = next((m["snippet"] for m in news if len(m.get("snippet", "")) >= 40), summary)
    related, seen_titles = [], {m["title"] for m in members}
    for m in members:
        for r in m.get("related", []):
            if r["title"] not in seen_titles and len(related) < 3:
                seen_titles.add(r["title"])
                related.append(r)
    sources, links = [], set()
    for m in sorted(members, key=lambda m: m is not rep):
        if m["link"] not in links:
            links.add(m["link"])
            sources.append({"name": m["source"], "link": m["link"], "platform": m["platform"]})
    cats = Counter(m["category"] for m in news)
    platforms = {m["platform"] for m in members} - {"news"}
    hot = any(m.get("points", 0) >= 300 for m in members)
    return {
        "title": rep["title"],
        "summary": summary[:300],
        "related": related,
        "category": cats.most_common(1)[0][0] if cats else "world",
        "importance": 0,
        "is_update": False,
        "sources": sources,
        "source_count": len(outlets),
        "_score": len(outlets) + 0.5 * len(platforms) + (1 if hot else 0),
        "_latest": max((m.get("published") or "") for m in members),
        "_trends_only": all(m["platform"] == "trends" for m in members),
    }


def build_free_brief(items: list[dict], cfg: dict) -> dict:
    b = cfg["brief"]
    news = sorted((i for i in items if i["platform"] != "youtube"), key=lambda x: x.get("published") or "", reverse=True)
    events = [_make_event(c) for c in cluster_items(news)]
    events = [e for e in events if not e["_trends_only"]]  # 只有热搜词、没有报道的不展示
    events.sort(key=lambda e: (e["_score"], e["_latest"]), reverse=True)
    top = [e for e in events if e["source_count"] >= 2][: b["top_n"]]
    picked = {id(e) for e in top}
    categories = {
        c: [e for e in events if id(e) not in picked and e["category"] == c][: b["per_category"]]
        for c in CATEGORIES
    }
    for e in events:
        for k in ("_score", "_latest", "_trends_only"):
            e.pop(k, None)

    videos, channels = [], set()
    for v in sorted((i for i in items if i["platform"] == "youtube"), key=lambda x: x.get("views", 0), reverse=True):
        if v["source"] in channels:
            continue
        channels.add(v["source"])
        videos.append(video_entry(v, v.get("snippet", "")[:300]))
        if len(videos) >= b["videos"]:
            break
    return {"mode": "free", "engine": "免费模式（不用 AI）", "top": top, "updates": [],
            "categories": categories, "videos": videos}
