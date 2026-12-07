"""把简报数据生成静态网页：docs/index.html（今天）+ docs/archive/（往期）。"""
from __future__ import annotations

import json
from datetime import datetime
from html import escape
from pathlib import Path

from . import CATEGORIES, DATA_DIR, DOCS_DIR

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

CSS = """
:root{--bg:#f7f6f3;--card:#fff;--text:#1d1d1f;--muted:#6e6e73;--line:#e6e4df;--accent:#c2410c;--chip:#f1efe9}
@media (prefers-color-scheme:dark){:root{--bg:#141414;--card:#1e1e1e;--text:#ececec;--muted:#9a9a9a;--line:#2c2c2c;--accent:#fb923c;--chip:#2a2a2a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:760px;margin:0 auto;padding:28px 18px 60px}
header{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;border-bottom:2px solid var(--text);padding-bottom:14px;margin-bottom:8px}
header h1{margin:0;font-size:30px;letter-spacing:.02em}
header .date{color:var(--muted);font-size:15px;margin-top:2px}
header nav a{color:var(--muted);text-decoration:none;font-size:14px;border:1px solid var(--line);padding:5px 12px;border-radius:999px;white-space:nowrap}
header nav a:hover{color:var(--text)}
.toc{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 6px}
.toc a{font-size:13px;color:var(--muted);text-decoration:none;background:var(--chip);padding:3px 10px;border-radius:999px}
.toc a:hover{color:var(--text)}
section{margin-top:34px}
section>h2{font-size:19px;margin:0 0 12px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.event{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:12px}
.event h3{margin:0 0 6px;font-size:17px;line-height:1.45}
.event h3 .n{color:var(--accent);margin-right:6px}
.event p{margin:0 0 10px}
.event .prev{font-size:13px;color:var(--muted);margin:-2px 0 6px}
.event .rel{margin:0 0 10px;padding-left:18px;font-size:14px;color:var(--muted)}
.event .rel li{margin:2px 0}
.meta{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;font-size:13px;color:var(--muted)}
.meta .badge{background:var(--chip);padding:1px 8px;border-radius:999px;color:var(--text)}
.meta a{color:var(--muted);text-decoration:none;border-bottom:1px dotted var(--muted)}
.meta a:hover{color:var(--accent);border-color:var(--accent)}
.top .event{border-left:4px solid var(--accent)}
.video{display:grid;grid-template-columns:200px 1fr;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;margin-bottom:12px}
.video img{width:100%;border-radius:8px;aspect-ratio:16/9;object-fit:cover;background:var(--chip)}
.video h3{margin:0 0 4px;font-size:16px;line-height:1.4}
.video h3 a{color:inherit;text-decoration:none}
.video .why{color:var(--accent);font-size:13px;margin:0 0 4px}
.video p{margin:0 0 6px;font-size:15px}
@media (max-width:560px){.video{grid-template-columns:1fr}header h1{font-size:25px}}
.notice{background:var(--chip);border-radius:10px;padding:10px 14px;font-size:14px;color:var(--muted);margin-top:16px}
footer{margin-top:44px;padding-top:14px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
.archive a{display:block;padding:10px 0;border-bottom:1px solid var(--line);color:var(--text);text-decoration:none}
.archive a:hover{color:var(--accent)}
"""

PLATFORM_LABEL = {"youtube": "YouTube", "reddit": "Reddit", "hackernews": "HN", "trends": "Trends"}


def page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{escape(title)}</title>
<style>{CSS}</style>
</head>
<body><div class="wrap">
{body}
</div></body>
</html>
"""


def nice_date(date: str) -> str:
    d = datetime.strptime(date, "%Y-%m-%d")
    return f"{d.year} 年 {d.month} 月 {d.day} 日 · {WEEKDAYS[d.weekday()]}"


def lang_attr(text: str) -> str:
    return "zh" if any("㐀" <= ch <= "鿿" for ch in text) else "en"


def render_event(ev: dict, number: int | None = None) -> str:
    lang = lang_attr(ev["title"])
    n = f'<span class="n">{number}</span>' if number else ""
    links = []
    for s in ev["sources"][:6]:
        label = escape(s["name"])
        plat = PLATFORM_LABEL.get(s.get("platform", ""))
        if plat and plat.lower() not in s["name"].lower():
            label += f" <small>({plat})</small>"
        links.append(f'<a href="{escape(s["link"])}" target="_blank" rel="noopener">{label}</a>')
    more = len(ev["sources"]) - 6
    if more > 0:
        links.append(f"+{more}")
    badge = f'<span class="badge">📊 {ev["source_count"]} 个来源</span>' if ev.get("source_count", 1) > 1 else ""
    prev = ""
    if ev.get("is_update") and ev.get("previous_title"):
        prev = f'<div class="prev">↪ 之前：{escape(ev["previous_title"])}</div>'
    summary = f"<p>{escape(ev['summary'])}</p>" if ev.get("summary") else ""
    rel = ""
    if ev.get("related"):
        lis = "".join(f'<li>{escape(r["title"])} — {escape(r["source"])}</li>' for r in ev["related"][:3])
        rel = f'<ul class="rel">{lis}</ul>'
    return (
        f'<article class="event" lang="{lang}"><h3>{n}{escape(ev["title"])}</h3>{prev}{summary}{rel}'
        f'<div class="meta">{badge}{" · ".join(links)}</div></article>'
    )


def render_video(v: dict) -> str:
    lang = lang_attr(v["title"])
    why = f'<div class="why">{escape(v["why"])}</div>' if v.get("why") else ""
    views = f" · {v['views']:,} 次观看" if v.get("views") else ""
    return (
        f'<div class="video" lang="{lang}">'
        f'<a href="{escape(v["link"])}" target="_blank" rel="noopener"><img src="{escape(v["thumbnail"])}" alt="" loading="lazy"></a>'
        f'<div><h3><a href="{escape(v["link"])}" target="_blank" rel="noopener">{escape(v["title"])}</a></h3>{why}'
        f'<p>{escape(v.get("summary", ""))}</p>'
        f'<div class="meta">{escape(v["channel"])}{views}</div></div></div>'
    )


def render_brief(brief: dict, prefix: str = "") -> str:
    parts, toc = [], []

    if brief.get("top"):
        toc.append(('top', "🔥 今日最重要"))
        cards = "".join(render_event(e, i + 1) for i, e in enumerate(brief["top"]))
        parts.append(f'<section id="top" class="top"><h2>🔥 今日最重要</h2>{cards}</section>')

    for cat, label in CATEGORIES.items():
        evs = brief.get("categories", {}).get(cat) or []
        if evs:
            toc.append((cat, label))
            parts.append(f'<section id="{cat}"><h2>{label}</h2>{"".join(render_event(e) for e in evs)}</section>')

    if brief.get("videos"):
        toc.append(("videos", "📺 YouTube 精选"))
        parts.append(f'<section id="videos"><h2>📺 YouTube 精选</h2>{"".join(render_video(v) for v in brief["videos"])}</section>')

    if brief.get("updates"):
        toc.append(("updates", "🔁 进展追踪"))
        parts.append(f'<section id="updates"><h2>🔁 进展追踪</h2>{"".join(render_event(e) for e in brief["updates"])}</section>')

    notice = ""
    if brief.get("mode") in ("free", "raw"):
        notice = ('<div class="notice">🆓 免费模式：没有使用 AI。同一件事的不同报道已归在一起，'
                  '“今日最重要”按报道的媒体数量排序，摘要是原文导语。</div>')

    st = brief.get("stats", {})
    failed = st.get("failed") or []
    failed_txt = f"；未成功：{escape('、'.join(failed))}" if failed else ""
    footer = (
        f"<footer>共抓取 {st.get('items', 0)} 条内容，来源 {st.get('sources_ok', 0)}/{st.get('sources_total', 0)} 个可用{failed_txt}。"
        f"<br>整理方式：{escape(brief.get('engine') or ('AI' if brief.get('mode') == 'ai' else '免费模式'))} · "
        f"生成时间 {escape(brief.get('generated_at', '')[:16].replace('T', ' '))} UTC</footer>"
    )
    toc_html = '<div class="toc">' + "".join(f'<a href="#{a}">{escape(t)}</a>' for a, t in toc) + "</div>"
    header = (
        f'<header><div><h1>每日简报</h1><div class="date">{nice_date(brief["date"])}</div></div>'
        f'<nav><a href="{prefix}archive/">往期 →</a></nav></header>'
    )
    return page(f"每日简报 · {brief['date']}", header + notice + toc_html + "".join(parts) + footer)


def render_archive(dates: list[str]) -> str:
    links = "".join(f'<a href="{d}.html">{nice_date(d)}</a>' for d in dates)
    header = '<header><div><h1>往期简报</h1></div><nav><a href="../">← 今天</a></nav></header>'
    return page("往期简报", header + f'<div class="archive">{links}</div>')


def write_site(brief: dict) -> Path:
    archive = DOCS_DIR / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    (DOCS_DIR / ".nojekyll").touch()
    (DOCS_DIR / "index.html").write_text(render_brief(brief, prefix=""), encoding="utf-8")
    (archive / f"{brief['date']}.html").write_text(render_brief(brief, prefix="../"), encoding="utf-8")
    dates = sorted((p.stem for p in (DATA_DIR / "briefs").glob("*.json")), reverse=True)
    (archive / "index.html").write_text(render_archive(dates), encoding="utf-8")
    return DOCS_DIR / "index.html"


def save_brief_json(brief: dict) -> None:
    out = DATA_DIR / "briefs"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{brief['date']}.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
