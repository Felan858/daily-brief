"""抓取 RSS / Atom 来源（新闻、Reddit、Hacker News、Google Trends 等）。"""
from __future__ import annotations

import calendar
import hashlib
import html
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import feedparser
import requests

log = logging.getLogger(__name__)

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0 Safari/537.36 DailyBrief/1.0"
)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[㐀-鿿]")
NORM_RE = re.compile(r"[\W_]+", re.UNICODE)
# Google News 的摘要里是“同一事件的其他媒体报道”列表：<a>标题</a> <font>媒体</font>
GN_RELATED_RE = re.compile(r"<a\b[^>]*>(.*?)</a>.*?<font\b[^>]*>(.*?)</font>", re.S)
HN_POINTS_RE = re.compile(r"Points:\s*(\d+)")


def clean_text(text: str | None, limit: int = 500) -> str:
    if not text:
        return ""
    text = html.unescape(TAG_RE.sub(" ", text))
    text = WS_RE.sub(" ", text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def detect_lang(text: str) -> str:
    if not text:
        return "en"
    cjk = len(CJK_RE.findall(text))
    return "zh" if cjk / max(len(text), 1) > 0.15 else "en"


def entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return None


def http_get(url: str, timeout: int = 20) -> requests.Response:
    resp = requests.get(
        url,
        headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9,zh;q=0.8"},
        cookies={"CONSENT": "YES+cb", "SOCS": "CAI"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp


def make_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def fetch_rss(src: dict, since: datetime) -> list[dict]:
    resp = http_get(src["url"])
    feed = feedparser.parse(resp.content)
    items = []
    for e in feed.entries[: src.get("limit", 25)]:
        title = clean_text(e.get("title"), 300)
        link = e.get("link", "")
        if not title or not link:
            continue
        ts = entry_time(e)
        if ts and ts < since:
            continue
        source = src["name"]
        # Google News 等聚合源会带上原始媒体名
        origin = (e.get("source") or {}).get("title")
        if origin:
            source = origin
            suffix = " - " + origin
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()
        raw = e.get("summary") or e.get("description") or ""
        snippet = clean_text(raw, 400)
        related: list[dict] = []
        points = 0
        if "news.google." in src["url"]:
            # 摘要没有正文，只有相关报道列表 → 记下来，用来判断有多少家媒体在报道
            for t, s in GN_RELATED_RE.findall(raw):
                t, s = clean_text(t, 200), clean_text(s, 60)
                if t and s and s != source:
                    related.append({"title": t, "source": s})
            snippet = ""
        elif src.get("platform") == "hackernews":
            m = HN_POINTS_RE.search(raw)
            points = int(m.group(1)) if m else 0
            snippet = ""
        elif src.get("platform") == "reddit":
            snippet = ""  # Reddit 的摘要只是“submitted by …”
        if snippet.startswith(title):  # 有些源的摘要只是标题重复
            snippet = snippet[len(title):].strip(" -–—")
        items.append(
            {
                "uid": make_id(link, title),
                "title": title,
                "snippet": snippet,
                "link": link,
                "source": source,
                "feed": src["name"],
                "platform": src.get("platform", "news"),
                "category": src.get("category", "world"),
                "published": ts.isoformat() if ts else None,
                "lang": detect_lang(title + " " + snippet),
                "related": related[:6],
                "points": points,
            }
        )
    return items


def fetch_many(sources: list[dict], since: datetime, fn) -> tuple[list[dict], list[dict]]:
    """并发抓取；返回 (items, report)。单个来源失败不影响整体。"""
    items: list[dict] = []
    report: list[dict] = []

    def run(src):
        try:
            return src, fn(src, since), None
        except Exception as exc:  # noqa: BLE001
            return src, [], f"{type(exc).__name__}: {exc}"[:200]

    with ThreadPoolExecutor(max_workers=8) as pool:
        for src, got, err in pool.map(run, sources):
            name = src.get("name") or src.get("handle")
            if err:
                log.warning("✗ %s — %s", name, err)
            else:
                log.info("✓ %s — %d 条", name, len(got))
            report.append({"name": name, "count": len(got), "error": err})
            items.extend(got)
    return items, report


def normalize_title(title: str) -> str:
    return NORM_RE.sub("", title.lower())[:80]


def dedupe(items: list[dict]) -> list[dict]:
    seen_links, seen_titles, out = set(), set(), []
    for it in items:
        key = normalize_title(it["title"])
        if it["link"] in seen_links or (key and key in seen_titles):
            continue
        seen_links.add(it["link"])
        seen_titles.add(key)
        out.append(it)
    return out
