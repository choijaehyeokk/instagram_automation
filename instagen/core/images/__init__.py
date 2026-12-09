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


_HOST_BLOCK: dict[str, float] = {}   # 429를 낸 사진 서버 → 다시 시도할 시각
_LAST_HIT: dict[str, float] = {}


class DownloadBlocked(RuntimeError):
    pass


def _wikimedia_thumb(url: str, width: int = 1280) -> str:
    """upload.wikimedia.org 원본 주소 → 썸네일 주소. 원본은 요청 제한(429)이 훨씬 빡빡하고 용량도 크다."""
    import re as _re

    m = _re.match(r"(https://upload\.wikimedia\.org/wikipedia/[^/]+)/([0-9a-f])/([0-9a-f]{2})/([^/?]+)$", url.split("?")[0])
    if not m or url.lower().endswith((".svg", ".tif", ".tiff")):
        return url
    base, a, ab, name = m.groups()
    return f"{base}/thumb/{a}/{ab}/{name}/{width}px-{name}"


def download(asset: ImageAsset, dest_dir: Path, name: str) -> ImageAsset:
    """asset.url을 dest_dir/name.<ext>로 내려받고 path를 채운다.
    - 위키미디어 원본은 썸네일(1280px)로 받는다.
    - 같은 서버에는 0.5초 간격으로만 요청하고, 429(요청 과다)가 나면 한 번 기다렸다 다시 시도.
      그래도 막히면 그 서버는 10분 동안 건너뛴다 (오류를 줄줄이 찍지 않게)."""
    from urllib.parse import urlparse

    dest_dir.mkdir(parents=True, exist_ok=True)
    url = _wikimedia_thumb(asset.url)
    host = urlparse(url).netloc
    if _HOST_BLOCK.get(host, 0) > time.time():
        raise DownloadBlocked(f"{host} 사진 서버가 잠시 막혀 건너뜁니다")
    ext = ".png" if url.lower().split("?")[0].endswith(".png") else ".jpg"
    path = dest_dir / f"{name}{ext}"
    retried_429 = False
    for _ in range(3):
        wait = 0.5 - (time.time() - _LAST_HIT.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _LAST_HIT[host] = time.time()
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        if r.status_code == 429:
            if not retried_429:
                retried_429 = True
                try:
                    delay = min(8.0, float(r.headers.get("Retry-After", 3)))
                except ValueError:
                    delay = 3.0
                time.sleep(delay)
                continue
            _HOST_BLOCK[host] = time.time() + BLOCK_SEC
            raise DownloadBlocked(f"{host} 사진 서버가 요청이 많다고 막았어요 (429). 10분 동안 다른 사진 소스를 씁니다")
        if r.status_code >= 400 and url != asset.url:  # 원본보다 큰 썸네일 요청 등 → 원본 주소로 한 번 더
            url = asset.url
            continue
        r.raise_for_status()
        break
    path.write_bytes(r.content)
    asset.path = str(path)
    return asset


def fingerprint(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:10]


_INTEREST: dict[str, float] = {}


def interest(asset: ImageAsset) -> float:
    """사진이 눈길을 끄는 정도 0~1 (색감·대비·피사체 디테일). 밋밋한 하늘·벽·로고·문서 사진은 낮다.
    내려받지 못하면 0.4 (중립)."""
    key = asset.url
    if key in _INTEREST:
        return _INTEREST[key]
    try:
        from io import BytesIO

        from PIL import Image, ImageFilter, ImageStat

        if asset.path and Path(asset.path).exists():
            img = Image.open(asset.path)
        else:
            r = requests.get(asset.url, headers={"User-Agent": UA}, timeout=8)
            r.raise_for_status()
            img = Image.open(BytesIO(r.content))
        img = img.convert("RGB")
        img.thumbnail((160, 160))
        px = list(img.getdata())
        rg = [abs(r - g) for r, g, b in px]
        yb = [abs((r + g) / 2 - b) for r, g, b in px]
        n = len(px)
        mrg, myb = sum(rg) / n, sum(yb) / n
        srg = (sum((v - mrg) ** 2 for v in rg) / n) ** 0.5
        syb = (sum((v - myb) ** 2 for v in yb) / n) ** 0.5
        colorful = ((srg ** 2 + syb ** 2) ** 0.5 + 0.3 * (mrg ** 2 + myb ** 2) ** 0.5) / 100   # 0~1.x
        g = img.convert("L")
        contrast = ImageStat.Stat(g).stddev[0] / 80
        w, h = g.size
        center = g.crop((w // 5, h // 5, w * 4 // 5, h * 4 // 5)).filter(ImageFilter.FIND_EDGES)
        detail = ImageStat.Stat(center).mean[0] / 40
        white = sum(1 for v in g.getdata() if v > 235) / n   # 흰 배경(로고·문서·도표)
        score = 0.4 * min(colorful, 1) + 0.35 * min(contrast, 1) + 0.25 * min(detail, 1) - 0.6 * max(0.0, white - 0.25)
        val = max(0.0, min(1.0, score))
    except Exception:  # noqa: BLE001
        val = 0.4
    _INTEREST[key] = val
    return val
