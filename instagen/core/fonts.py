"""한글 폰트.

- 계정 스타일의 font_title / font_body(카탈로그 키)로 제목·본문 폰트를 고른다 (core/font_catalog.py)
- 고른 폰트가 fonts/ 에 없으면: fonts/ 의 다른 폰트 → .env 지정 → OS 기본 한글 폰트 순으로 대체
- 템플릿 코드는 font(kind, size)만 부른다. kind: heavy(제목 가장 굵게) / bold / regular / serif
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import requests
from PIL import ImageFont

from instagen.config import ROOT, settings
from instagen.core.font_catalog import CATALOG

FONT_DIR = ROOT / "fonts"

_SYSTEM = {
    "heavy": [
        "/usr/share/fonts/truetype/nanum/NanumSquareEB.ttf", "C:/Windows/Fonts/malgunbd.ttf",
        "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ],
    "bold": [
        "/usr/share/fonts/truetype/nanum/NanumSquareEB.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "C:/Windows/Fonts/malgunbd.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ],
    "regular": [
        "/usr/share/fonts/truetype/nanum/NanumSquareR.ttf", "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "C:/Windows/Fonts/malgun.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    ],
    "serif": [
        "/usr/share/fonts/truetype/nanum/NanumMyeongjoExtraBold.ttf", "C:/Windows/Fonts/batang.ttc",
        "/System/Library/Fonts/Supplemental/AppleMyungjo.ttf",
    ],
}

_local = threading.local()


@contextmanager
def using(title: str = "", body: str = ""):
    """이 블록 안에서 그리는 글자는 지정한 제목/본문 폰트를 쓴다."""
    prev = getattr(_local, "fam", None)
    _local.fam = (title or "", body or "")
    try:
        yield
    finally:
        _local.fam = prev


def installed(key: str) -> bool:
    fam = CATALOG.get(key)
    return bool(fam) and any((FONT_DIR / f).exists() for f, _, _ in fam["weights"].values())


def installed_keys() -> list[str]:
    return [k for k in CATALOG if installed(k)]


def _catalog_file(key: str, weight: str) -> tuple[str, int | None] | None:
    fam = CATALOG.get(key)
    if not fam:
        return None
    order = {"black": ["black", "bold", "regular"], "bold": ["bold", "black", "regular"],
             "regular": ["regular", "bold", "black"]}[weight]
    for w in order:
        if w in fam["weights"]:
            file, _, wght = fam["weights"][w]
            if (FONT_DIR / file).exists():
                return str(FONT_DIR / file), wght
    return None


def _system(kind: str) -> str:
    override = {"bold": settings.font_bold, "heavy": settings.font_bold, "regular": settings.font_regular}.get(kind)
    if override and Path(override).exists():
        return override
    for c in _SYSTEM.get("serif" if kind.startswith("serif") else kind, []) + _SYSTEM["bold"]:
        if Path(c).exists():
            return c
    raise FileNotFoundError(
        "한글 폰트를 찾지 못했습니다. `python -m instagen fonts` 로 무료 폰트를 받거나 "
        ".env의 FONT_BOLD / FONT_REGULAR에 경로를 지정하세요."
    )


def resolve(kind: str) -> tuple[str, int | None]:
    title, body = getattr(_local, "fam", None) or ("", "")
    if kind == "serif_title":  # 시네마 레이아웃: 제목 폰트를 굵게 하지 않고 bold 굵기로
        keys, weight = [title, "nanummyeongjo", "pretendard"], "bold"
    elif kind == "serif_body":
        keys, weight = [body, title, "nanummyeongjo", "pretendard"], "regular"
    elif kind in ("heavy", "serif"):
        keys, weight = [title, "pretendard"], "black"
    elif kind == "bold":
        keys, weight = [body if title in ("", body) else title, title, "pretendard"], "bold"
    else:
        keys, weight = [body, "pretendard"], "regular"
    if kind == "bold" and title and CATALOG.get(title, {}).get("category") in ("제목용", "손글씨", "붓글씨"):
        keys = [body, "pretendard"]  # 제목 전용 폰트로 긴 본문을 쓰지 않게
    for k in keys:
        if k:
            hit = _catalog_file(k, weight)
            if hit:
                return hit
    for k in installed_keys():
        hit = _catalog_file(k, weight)
        if hit:
            return hit
    return _system(kind), None


@lru_cache(maxsize=None)
def _load(path: str, size: int, wght: int | None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(path, size)
    if wght:
        try:
            f.set_variation_by_axes([wght])
        except Exception:  # noqa: BLE001
            pass
    return f


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    path, wght = resolve(kind)
    return _load(path, size, wght)


def font_path(kind: str = "bold") -> str:
    return resolve(kind)[0]


def download(keys: list[str] | None = None, log=print) -> list[str]:
    """카탈로그 폰트를 fonts/ 에 내려받는다. 이미 있으면 건너뜀."""
    FONT_DIR.mkdir(exist_ok=True)
    done = []
    for key in keys or list(CATALOG):
        fam = CATALOG[key]
        for file, url, _ in {v[0]: v for v in fam["weights"].values()}.values():
            dest = FONT_DIR / file
            if dest.exists():
                continue
            try:
                r = requests.get(url, timeout=120)
                r.raise_for_status()
                dest.write_bytes(r.content)
                log(f"✓ {fam['label']} · {file}")
            except requests.RequestException as e:
                log(f"✗ {fam['label']} · {file}: {e}")
        if installed(key):
            done.append(key)
    _load.cache_clear()
    return done
