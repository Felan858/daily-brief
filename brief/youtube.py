"""YouTube：用频道 RSS 抓最新视频（免费、无需 API key），并尽量读取字幕。"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime

import feedparser

from . import DATA_DIR
from .fetch import clean_text, detect_lang, entry_time, http_get, make_id

log = logging.getLogger(__name__)

CACHE_FILE = DATA_DIR / "youtube_ids.json"
CANONICAL_RE = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"')
ID_RE = re.compile(r'"(?:externalId|channelId)":"(UC[\w-]{22})"')
TRANSCRIPT_LANGS = ["en", "en-US", "en-GB", "zh-Hans", "zh-CN", "zh", "zh-Hant", "zh-TW", "zh-HK"]


def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_cache(cache: dict) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")


def resolve_channel_id(src: dict, cache: dict) -> str:
    if src.get("channel_id"):
        return src["channel_id"]
    handle = src["handle"] if src["handle"].startswith("@") else "@" + src["handle"]
    if handle in cache:
        return cache[handle]
    page = http_get(f"https://www.youtube.com/{handle}").text
    m = CANONICAL_RE.search(page) or ID_RE.search(page)
    if not m:
        raise ValueError(f"找不到频道 ID：{handle}")
    cache[handle] = m.group(1)
    return cache[handle]


def make_fetcher(cache: dict):
    def fetch_channel(src: dict, since: datetime) -> list[dict]:
        channel_id = resolve_channel_id(src, cache)
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
        feed = feedparser.parse(http_get(url).content)
        channel = clean_text(feed.feed.get("title"), 100) or src.get("handle", "")
        items = []
        for e in feed.entries[:15]:
            link = e.get("link", "")
            if "/shorts/" in link:
                continue
            ts = entry_time(e)
            if ts and ts < since:
                continue
            video_id = e.get("yt_videoid", "")
            title = clean_text(e.get("title"), 200)
            desc = clean_text(e.get("media_description") or e.get("summary"), 600)
            views = 0
            try:
                views = int((e.get("media_statistics") or {}).get("views", 0))
            except (TypeError, ValueError):
                pass
            items.append(
                {
                    "uid": make_id(link, title),
                    "title": title,
                    "snippet": desc,
                    "link": link,
                    "source": channel,
                    "feed": src.get("handle", channel),
                    "platform": "youtube",
                    "category": src.get("category", "world"),
                    "published": ts.isoformat() if ts else None,
                    "lang": detect_lang(title + " " + desc),
                    "video_id": video_id,
                    "views": views,
                }
            )
        return items

    return fetch_channel


def get_transcript(video_id: str, limit: int = 6000) -> str:
    """读取字幕。云服务器 IP 有时会被 YouTube 拦截，失败就返回空字符串。"""
    if not video_id:
        return ""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):
            parts = [getattr(s, "text", "") for s in api.fetch(video_id, languages=TRANSCRIPT_LANGS)]
        else:  # 旧版本接口
            parts = [s["text"] for s in YouTubeTranscriptApi.get_transcript(video_id, languages=TRANSCRIPT_LANGS)]
    except Exception as exc:  # noqa: BLE001
        log.info("字幕不可用 %s：%s", video_id, type(exc).__name__)
        return ""
    text = clean_text(" ".join(parts), limit)
    return text


def attach_transcripts(videos: list[dict], count: int) -> None:
    for v in sorted(videos, key=lambda x: x.get("views", 0), reverse=True)[:count]:
        v["transcript"] = get_transcript(v.get("video_id", ""))
