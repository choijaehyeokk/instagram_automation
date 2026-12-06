"""한글 폰트 탐색. fonts/ 폴더 → .env 지정 → OS 기본 폰트 순."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from instagen.config import ROOT, settings

_CANDIDATES = {
    "heavy": [
        "fonts/Pretendard-Black.otf", "fonts/Pretendard-ExtraBold.otf", "fonts/BlackHanSans-Regular.ttf",
        "fonts/NanumSquareEB.ttf", "fonts/GmarketSansTTFBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumSquareEB.ttf",
        "/usr/share/fonts/truetype/nanum/NanumSquare_acEB.ttf",
        "C:/Windows/Fonts/malgunbd.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ],
    "bold": [
        "fonts/Pretendard-ExtraBold.otf", "fonts/Pretendard-Bold.otf", "fonts/NanumSquareEB.ttf",
        "fonts/NotoSansKR-Bold.ttf", "fonts/NanumGothicExtraBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumSquareEB.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicExtraBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "C:/Windows/Fonts/malgunbd.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "/Library/Fonts/AppleGothic.ttf",
    ],
    "regular": [
        "fonts/Pretendard-Regular.otf", "fonts/NanumSquareR.ttf", "fonts/NotoSansKR-Regular.ttf",
        "fonts/NanumGothic.ttf",
        "/usr/share/fonts/truetype/nanum/NanumSquareR.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "C:/Windows/Fonts/malgun.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
        "/Library/Fonts/AppleGothic.ttf",
    ],
    "serif": [
        "fonts/NanumMyeongjoExtraBold.ttf", "fonts/NotoSerifKR-Bold.otf",
        "/usr/share/fonts/truetype/nanum/NanumMyeongjoExtraBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf",
        "C:/Windows/Fonts/batang.ttc",
        "/System/Library/Fonts/Supplemental/AppleMyungjo.ttf",
    ],
}


@lru_cache(maxsize=None)
def font_path(kind: str = "bold") -> str:
    override = {"bold": settings.font_bold, "regular": settings.font_regular}.get(kind)
    if override and Path(override).exists():
        return override
    for c in _CANDIDATES.get(kind, []):
        p = Path(c) if Path(c).is_absolute() else ROOT / c
        if p.exists():
            return str(p)
    if kind in ("serif", "heavy"):
        return font_path("bold")
    if kind == "regular":
        return font_path("bold") if _first_existing("bold") else ""
    raise FileNotFoundError(
        "한글 폰트를 찾지 못했습니다. fonts/ 폴더에 Pretendard 또는 나눔스퀘어 폰트를 넣거나 "
        ".env의 FONT_BOLD / FONT_REGULAR에 경로를 지정하세요."
    )


def _first_existing(kind: str) -> bool:
    for c in _CANDIDATES[kind]:
        p = Path(c) if Path(c).is_absolute() else ROOT / c
        if p.exists():
            return True
    return False


@lru_cache(maxsize=None)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path(kind), size)
