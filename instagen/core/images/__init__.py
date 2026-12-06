"""이미지 소스. 모든 소스는 search(query) -> list[ImageAsset] (아직 다운로드 전) 를 구현한다."""
from __future__ import annotations

import hashlib
from pathlib import Path

import requests

from instagen.core.models import ImageAsset

UA = "instagen/0.1 (instagram post generator; contact via repository)"


def download(asset: ImageAsset, dest_dir: Path, name: str) -> ImageAsset:
    """asset.url을 dest_dir/name.<ext>로 내려받고 path를 채운다."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = ".png" if asset.url.lower().split("?")[0].endswith(".png") else ".jpg"
    path = dest_dir / f"{name}{ext}"
    r = requests.get(asset.url, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    path.write_bytes(r.content)
    asset.path = str(path)
    return asset


def fingerprint(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:10]
