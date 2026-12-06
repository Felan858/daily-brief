"""用 Claude 把几百条原始内容合并成“事件”，写摘要、分类、排重要性。
没有 API key 时退回“原始标题模式”。"""
from __future__ import annotations

import logging
from datetime import datetime

from . import CATEGORIES

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the editor of a private daily news brief. The reader wants to know what happened in the world in the last day across ALL domains: world affairs and politics, technology and AI, business and markets, science and health, the Chinese-speaking world, and culture/entertainment/sports.

You receive raw items (news articles, Reddit/Hacker News posts, trending searches, YouTube videos), each with an id like n12 or v3. Build the brief by calling the publish_brief tool exactly once.

Rules for events:
1. Merge all items about the same story into ONE event, even across sources, platforms and languages. List every related item id in item_ids.
2. Select roughly {max_events} events. Prefer real significance, genuinely new information and breadth of coverage. Skip ads, deals, horoscopes, listicles, trivial celebrity gossip and pure opinion pieces unless they are themselves major news.
3. LANGUAGE: write each event's title and summary in the language of its main sources. English sources → English. Chinese sources → Chinese, in the same script (simplified or traditional) as the source. Never translate.
4. Summary: 2–3 sentences. Concrete facts — who, what, where, key numbers, why it matters. Neutral tone, no hype. Use only information present in the items; never add outside facts.
5. importance: 1–10 for broad significance to a well-informed general reader (10 = historic, 7+ = major headline, 4 = notable, 1–2 = minor).
6. category: one of {categories}. Use "chinese" for events covered mainly by Chinese-language sources; otherwise choose by topic.
7. Previously covered events are listed below. If an item only repeats a previously covered event with no meaningful new development, leave it out. If there IS a real new development, include it with is_update=true, previous_title set to the old title, and a summary that focuses on what is new.

Rules for videos:
- Pick up to {n_videos} of the most worthwhile YouTube videos (v-ids only): substantive, informative, not just a short clip of a story already covered.
- summary: 3–4 sentences on the key takeaways, in the video's own language. Use the transcript when provided; otherwise rely on the title and description and do not invent details.
- why: one short phrase on why it's worth watching, same language as the summary."""


def build_tool() -> dict:
    return {
        "name": "publish_brief",
        "description": "Publish the structured daily brief.",
        "input_schema": {
            "type": "object",
            "properties": {
                "events": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "summary": {"type": "string"},
                            "category": {"type": "string", "enum": list(CATEGORIES)},
                            "importance": {"type": "integer", "minimum": 1, "maximum": 10},
                            "item_ids": {"type": "array", "items": {"type": "string"}},
                            "is_update": {"type": "boolean"},
                            "previous_title": {"type": "string"},
                        },
                        "required": ["title", "summary", "category", "importance", "item_ids", "is_update"],
                    },
                },
                "videos": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "item_id": {"type": "string"},
                            "summary": {"type": "string"},
                            "why": {"type": "string"},
                        },
                        "required": ["item_id", "summary"],
                    },
                },
            },
            "required": ["events", "videos"],
        },
    }


def assign_short_ids(items: list[dict]) -> dict[str, dict]:
    by_id, n, v = {}, 0, 0
    for it in items:
        if it["platform"] == "youtube":
            v += 1
            sid = f"v{v}"
        else:
            n += 1
            sid = f"n{n}"
        it["sid"] = sid
        by_id[sid] = it
    return by_id


def format_items(items: list[dict]) -> str:
    news = [i for i in items if i["platform"] != "youtube"]
    vids = [i for i in items if i["platform"] == "youtube"]
    lines = ["## News, posts and trends"]
    for it in news:
        when = (it.get("published") or "")[:16].replace("T", " ")
        lines.append(f"[{it['sid']}] {it['source']} · {it['platform']} · {it['lang']} · {when}")
        lines.append(f"  {it['title']}")
        if it.get("snippet"):
            lines.append(f"  > {it['snippet'][:300]}")
    lines.append("\n## YouTube videos")
    for it in vids:
        lines.append(f"[{it['sid']}] {it['source']} · views {it.get('views', 0)} · {it['lang']}")
        lines.append(f"  {it['title']}")
        if it.get("snippet"):
            lines.append(f"  Description: {it['snippet'][:400]}")
        if it.get("transcript"):
            lines.append(f"  Transcript excerpt: {it['transcript']}")
    return "\n".join(lines)


def select_items(items: list[dict], max_items: int) -> list[dict]:
    """控制送给 AI 的数量：每个来源均衡取样，越新越优先。"""
    if len(items) <= max_items:
        return items
    by_feed: dict[str, list[dict]] = {}
    for it in sorted(items, key=lambda x: x.get("published") or "", reverse=True):
        by_feed.setdefault(it["feed"], []).append(it)
    picked, i = [], 0
    while len(picked) < max_items:
        added = False
        for lst in by_feed.values():
            if i < len(lst):
                picked.append(lst[i])
                added = True
                if len(picked) >= max_items:
                    break
        if not added:
            break
        i += 1
    return picked


def call_claude(items: list[dict], history_titles: list[str], cfg: dict) -> dict:
    import anthropic

    b = cfg["brief"]
    max_events = b["top_n"] + b["per_category"] * len(CATEGORIES)
    system = SYSTEM_PROMPT.format(
        max_events=max_events,
        categories=", ".join(CATEGORIES),
        n_videos=b["videos"],
    )
    prev = "\n".join(f"- {t}" for t in history_titles) or "(none)"
    user = (
        f"Previously covered events (last few days):\n{prev}\n\n"
        f"Today's raw items:\n\n{format_items(items)}"
    )
    client = anthropic.Anthropic(max_retries=3, timeout=600)
    resp = client.messages.create(
        model=cfg["llm"]["model"],
        max_tokens=12000,
        system=system,
        tools=[build_tool()],
        tool_choice={"type": "tool", "name": "publish_brief"},
        messages=[{"role": "user", "content": user}],
    )
    for block in resp.content:
        if block.type == "tool_use":
            usage = getattr(resp, "usage", None)
            if usage:
                log.info("Claude 用量：输入 %s tokens，输出 %s tokens", usage.input_tokens, usage.output_tokens)
            return block.input
    raise RuntimeError("Claude 没有返回结构化结果")


def _sources_for(ids: list[str], by_id: dict[str, dict]) -> list[dict]:
    out, seen = [], set()
    for sid in ids:
        it = by_id.get(sid)
        if not it or it["link"] in seen:
            continue
        seen.add(it["link"])
        out.append({"name": it["source"], "link": it["link"], "platform": it["platform"]})
    return out


def assemble_ai(result: dict, by_id: dict[str, dict], cfg: dict) -> dict:
    b = cfg["brief"]
    events = []
    for ev in result.get("events", []):
        sources = _sources_for(ev.get("item_ids", []), by_id)
        if not sources:
            continue
        events.append(
            {
                "title": ev["title"].strip(),
                "summary": ev["summary"].strip(),
                "category": ev.get("category") if ev.get("category") in CATEGORIES else "world",
                "importance": int(ev.get("importance", 3)),
                "is_update": bool(ev.get("is_update")),
                "previous_title": ev.get("previous_title", ""),
                "sources": sources,
                "source_count": len({s["name"] for s in sources}),
            }
        )
    rank = lambda e: (e["importance"], e["source_count"])  # noqa: E731
    updates = sorted([e for e in events if e["is_update"]], key=rank, reverse=True)
    fresh = sorted([e for e in events if not e["is_update"]], key=rank, reverse=True)
    top, rest = fresh[: b["top_n"]], fresh[b["top_n"]:]
    categories = {c: [e for e in rest if e["category"] == c][: b["per_category"]] for c in CATEGORIES}

    videos = []
    for v in result.get("videos", [])[: b["videos"]]:
        it = by_id.get(v.get("item_id", ""))
        if not it or it["platform"] != "youtube":
            continue
        videos.append(_video_entry(it, v.get("summary", ""), v.get("why", "")))
    return {"mode": "ai", "top": top, "updates": updates, "categories": categories, "videos": videos}


def _video_entry(it: dict, summary: str, why: str = "") -> dict:
    return {
        "title": it["title"],
        "channel": it["source"],
        "link": it["link"],
        "thumbnail": f"https://i.ytimg.com/vi/{it.get('video_id', '')}/hqdefault.jpg",
        "summary": summary,
        "why": why,
        "views": it.get("views", 0),
    }


def assemble_raw(items: list[dict], cfg: dict) -> dict:
    """无 AI 模式：按分类列出最新标题，原文语言照搬。"""
    b = cfg["brief"]
    news = sorted([i for i in items if i["platform"] != "youtube"], key=lambda x: x.get("published") or "", reverse=True)
    categories = {}
    for c in CATEGORIES:
        picked = [i for i in news if i["category"] == c][: b["per_category"] * 2]
        categories[c] = [
            {
                "title": i["title"],
                "summary": i.get("snippet", "")[:220],
                "category": c,
                "importance": 0,
                "is_update": False,
                "sources": [{"name": i["source"], "link": i["link"], "platform": i["platform"]}],
                "source_count": 1,
            }
            for i in picked
        ]
    vids = sorted([i for i in items if i["platform"] == "youtube"], key=lambda x: x.get("views", 0), reverse=True)
    videos = [_video_entry(v, v.get("snippet", "")[:300]) for v in vids[: b["videos"]]]
    return {"mode": "raw", "top": [], "updates": [], "categories": categories, "videos": videos}


def build_brief(items: list[dict], history_titles: list[str], cfg: dict, use_ai: bool) -> dict:
    if use_ai:
        selected = select_items(items, cfg["llm"]["max_items"])
        by_id = assign_short_ids(selected)
        try:
            result = call_claude(selected, history_titles, cfg)
            return assemble_ai(result, by_id, cfg)
        except Exception as exc:  # noqa: BLE001
            log.error("AI 归纳失败，改用原始标题模式：%s", exc)
    return assemble_raw(items, cfg)


def all_events(brief: dict) -> list[dict]:
    evs = list(brief.get("top", [])) + list(brief.get("updates", []))
    for lst in brief.get("categories", {}).values():
        evs.extend(lst)
    return evs


def stamp(brief: dict, date: str, now: datetime, report: list[dict], n_items: int) -> dict:
    brief["date"] = date
    brief["generated_at"] = now.isoformat()
    brief["stats"] = {
        "items": n_items,
        "sources_ok": sum(1 for r in report if not r["error"]),
        "sources_total": len(report),
        "failed": [r["name"] for r in report if r["error"]],
    }
    return brief
