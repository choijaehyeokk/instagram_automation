"""사용자가 직접 넣은 사진 사용.

- 뉴스: output/<날짜>/news/photos/01.jpg 처럼 번호로 넣으면 자동 수집 사진 대신 사용
- 자기계발: assets/mindset/<아무 이름>.jpg 를 넣어두면 후보 이미지 풀로 사용
"""
from __future__ import annotations

import random
from pathlib import Path

from instagen.core.models import ImageAsset

EXTS = (".jpg", ".jpeg", ".png", ".webp")


def find_numbered(folder: Path, number: str) -> ImageAsset | None:
    for ext in EXTS:
        p = folder / f"{number}{ext}"
        if p.exists():
            credit = folder / f"{number}.txt"
            text = credit.read_text(encoding="utf-8").strip() if credit.exists() else ""
            return ImageAsset(path=str(p), source="local", license="", author=text)
    return None


def pick_from_pool(folder: Path, seed: str) -> ImageAsset | None:
    if not folder.exists():
        return None
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in EXTS)
    if not files:
        return None
    p = random.Random(seed).choice(files)
    return ImageAsset(path=str(p), source="local", query=p.stem)
