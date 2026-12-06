"""每日简报：抓取 → 归纳 → 生成静态网页。"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DOCS_DIR = ROOT / "docs"

CATEGORIES = {
    "world": "🌍 国际 / 时政",
    "tech": "💻 科技 / AI",
    "business": "💰 财经 / 市场",
    "science": "🔬 科学 / 健康",
    "chinese": "🇨🇳 中文圈",
    "culture": "🎬 文化 / 娱乐 / 体育",
}


def load_config(path: Path | None = None) -> dict:
    with open(path or ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)
