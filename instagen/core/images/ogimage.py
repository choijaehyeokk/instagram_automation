"""기사·보도자료 페이지의 대표 이미지(og:image) 가져오기.

- 대한민국 정책브리핑(korea.kr) 등 공공누리 자료: 출처 표기 후 사용 가능 → 기본 사용
- 일반 언론사 기사: 보도사진은 저작권이 언론사에 있으므로 기본 꺼짐 (계정 옵션 press_images)
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

import requests

from instagen.core.images import UA
from instagen.core.models import ImageAsset

_OG = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]*>', re.I)
_CONTENT = re.compile(r'content=["\']([^"\']+)["\']', re.I)

PUBLIC_DOMAINS = {"korea.kr": ("대한민국 정책브리핑", "공공누리")}


def is_public(url: str) -> bool:
    host = urlparse(url).netloc
    return any(host.endswith(d) for d in PUBLIC_DOMAINS)


def fetch(page_url: str, publisher: str = "") -> ImageAsset | None:
    try:
        r = requests.get(page_url, headers={"User-Agent": UA}, timeout=15, allow_redirects=True)
        r.raise_for_status()
    except requests.RequestException:
        return None
    m = _OG.search(r.text[:300000])
    if not m:
        return None
    c = _CONTENT.search(m.group(0))
    if not c:
        return None
    img = urljoin(r.url, c.group(1).strip())
    host = urlparse(r.url).netloc
    if "news.google" in host or img.endswith((".svg", ".gif")):
        return None
    for dom, (name, lic) in PUBLIC_DOMAINS.items():
        if host.endswith(dom):
            return ImageAsset(url=img, page_url=r.url, source="public", license=lic, author=name)
    return ImageAsset(url=img, page_url=r.url, source="press", license="", author=publisher or host)
