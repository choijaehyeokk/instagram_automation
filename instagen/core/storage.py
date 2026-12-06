"""산출물 폴더 규칙: output/<YYYY-MM-DD>/<concept>/"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from instagen.config import settings

KST = timezone(timedelta(hours=9))


def today_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d")


def run_dir(concept: str, date: str | None = None) -> Path:
    d = settings.output_dir / (date or today_kst()) / concept
    d.mkdir(parents=True, exist_ok=True)
    return d
