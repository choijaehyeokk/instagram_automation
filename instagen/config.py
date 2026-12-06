"""환경 변수(.env) 기반 설정."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv 없이도 동작
    pass

ROOT = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class Settings:
    claude_model: str = os.getenv("CLAUDE_MODEL") or "claude-opus-5-5"
    claude_effort: str = os.getenv("CLAUDE_EFFORT") or "high"
    news_use_web_search: bool = _bool("NEWS_USE_WEB_SEARCH", True)
    pexels_api_key: str = os.getenv("PEXELS_API_KEY", "")
    unsplash_access_key: str = os.getenv("UNSPLASH_ACCESS_KEY", "")
    brand_news: str = os.getenv("BRAND_NEWS") or "@today_korea_10"
    brand_mindset: str = os.getenv("BRAND_MINDSET") or "@mindset_daily"
    output_dir: Path = Path(os.getenv("OUTPUT_DIR") or ROOT / "output")
    font_bold: str = os.getenv("FONT_BOLD", "")
    font_regular: str = os.getenv("FONT_REGULAR", "")


settings = Settings()
