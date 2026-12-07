"""이미지 소스. 모든 소스는 search(query) -> list[ImageAsset] (아직 다운로드 전) 를 구현한다."""
from __future__ import annotations

import hashlib
from pathlib import Path

import requests

from instagen.core.models import ImageAsset

UA = "instagen/0.1 (instagram post generator; contact via repository)"


import functools
import time

_BLOCKED: dict[str, float] = {}   # 소스 이름 → 다시 시도할 시각
BLOCK_SEC = 600


def guard(name: str, empty=None):
    """검색 소스가 429(요청 과다)·403·연결 오류를 내면 10분 동안 그 소스를 건너뛴다.

    처음 한 번만 오류를 알리고, 이후 호출은 바로 빈 결과를 돌려줘서 실행이 늘어지지 않게 한다.
    """
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **k):
            if _BLOCKED.get(name, 0) > time.time():
                return [] if empty is None else empty()
            try:
                return fn(*a, **k)
            except requests.HTTPError as e:
                code = e.response.status_code if e.response is not None else 0
                if code in (403, 429) or code >= 500:
                    _BLOCKED[name] = time.time() + BLOCK_SEC
                    raise RuntimeError(f"{name} 사진 검색이 잠시 막혔습니다 ({code}). 이번 실행에서는 건너뜁니다.") from None
                raise
            except (requests.ConnectionError, requests.Timeout):
                _BLOCKED[name] = time.time() + BLOCK_SEC
                raise RuntimeError(f"{name}에 연결할 수 없어 이번 실행에서는 건너뜁니다.") from None
        return wrapper
    return deco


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
