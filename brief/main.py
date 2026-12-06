"""入口：python -m brief.main [--no-ai]"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import DATA_DIR, load_config
from .fetch import dedupe, fetch_many, fetch_rss
from .render import save_brief_json, write_site
from .summarize import all_events, build_brief, stamp
from .youtube import attach_transcripts, load_cache, make_fetcher, save_cache

log = logging.getLogger("brief")
HISTORY_FILE = DATA_DIR / "history.json"


def load_history() -> list[dict]:
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(history: list[dict], date: str, titles: list[str]) -> None:
    history = [h for h in history if h["date"] != date]
    history.append({"date": date, "titles": titles})
    history = sorted(history, key=lambda h: h["date"])[-7:]
    HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="生成每日简报")
    parser.add_argument("--no-ai", action="store_true", help="不调用 Claude，只列原始标题")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    cfg = load_config()
    now = datetime.now(timezone.utc)
    date = now.astimezone(ZoneInfo(cfg["site"]["timezone"])).date().isoformat()
    since = now - timedelta(hours=cfg.get("lookback_hours", 26))
    log.info("== 生成 %s 的简报 ==", date)

    rss_items, rss_report = fetch_many(cfg["sources"].get("rss", []), since, fetch_rss)
    cache = load_cache()
    yt_items, yt_report = fetch_many(cfg["sources"].get("youtube", []), since, make_fetcher(cache))
    save_cache(cache)
    attach_transcripts(yt_items, cfg["brief"].get("transcripts", 8))

    items = dedupe(rss_items + yt_items)
    report = rss_report + yt_report
    log.info("共 %d 条（去重后）", len(items))
    if not items:
        log.error("所有来源都没抓到内容，停止。")
        return 1

    history = load_history()
    recent = [t for h in history if h["date"] != date for t in h["titles"]][-120:]
    use_ai = bool(os.environ.get("ANTHROPIC_API_KEY")) and not args.no_ai
    if not use_ai:
        log.info("未使用 AI（没有 ANTHROPIC_API_KEY 或指定了 --no-ai）")

    brief = stamp(build_brief(items, recent, cfg, use_ai), date, now, report, len(items))
    save_brief_json(brief)
    if brief["mode"] == "ai":
        save_history(history, date, [e["title"] for e in all_events(brief)])
    out = write_site(brief)
    log.info("✓ 已生成 %s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
