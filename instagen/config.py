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
    # 짧은 문장·퀴즈처럼 깊게 생각할 필요가 적은 작업용 (비용 절약). 뉴스·데이터·두뇌 문제는 claude_effort 사용.
    claude_effort_light: str = os.getenv("CLAUDE_EFFORT_LIGHT") or "medium"
    # 가벼운 작업(자기계발 문장·퀴즈·뉴스 이슈 고르기)용 모델: Opus의 절반 가격. Opus로 되돌리려면 .env에 CLAUDE_MODEL_LIGHT=claude-opus-5-5
    # 뉴스 기사 작성 생각 강도 (high보다 저렴, 품질 차이 작음)
    claude_effort_news: str = os.getenv("CLAUDE_EFFORT_NEWS") or "medium"
    claude_model_light: str = os.getenv("CLAUDE_MODEL_LIGHT") or "claude-sonnet-5-5"
    news_use_web_search: bool = _bool("NEWS_USE_WEB_SEARCH", True)
    pexels_api_key: str = os.getenv("PEXELS_API_KEY", "")
    unsplash_access_key: str = os.getenv("UNSPLASH_ACCESS_KEY", "")
    pixabay_api_key: str = os.getenv("PIXABAY_API_KEY", "")
    brand_news: str = os.getenv("BRAND_NEWS") or "@nowary.news"
    brand_mindset: str = os.getenv("BRAND_MINDSET") or "@becoming.forged"
    output_dir: Path = Path(os.getenv("OUTPUT_DIR") or ROOT / "output")
    font_bold: str = os.getenv("FONT_BOLD", "")
    font_regular: str = os.getenv("FONT_REGULAR", "")


settings = Settings()
