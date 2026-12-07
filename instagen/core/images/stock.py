"""무료 스톡 사진: Pexels / Unsplash (API 키 필요). 자기계발 계정용."""
from __future__ import annotations

import requests

from instagen.config import settings
from instagen.core.images import UA, guard
from instagen.core.models import ImageAsset


@guard("Pexels")
def pexels(query: str, limit: int = 8) -> list[ImageAsset]:
    if not settings.pexels_api_key:
        return []
    r = requests.get(
        "https://api.pexels.com/v1/search",
        params={"query": query, "per_page": limit, "orientation": "portrait"},
        headers={"Authorization": settings.pexels_api_key, "User-Agent": UA}, timeout=20,
    )
    r.raise_for_status()
    return [
        ImageAsset(url=p["src"].get("large2x") or p["src"]["original"], page_url=p.get("url", ""),
                   source="pexels", license="Pexels License", author=p.get("photographer", ""), query=query,
                   title=p.get("alt") or "")
        for p in r.json().get("photos", [])
    ]


@guard("Unsplash")
def unsplash(query: str, limit: int = 8) -> list[ImageAsset]:
    if not settings.unsplash_access_key:
        return []
    r = requests.get(
        "https://api.unsplash.com/search/photos",
        params={"query": query, "per_page": limit, "orientation": "portrait"},
        headers={"Authorization": f"Client-ID {settings.unsplash_access_key}", "User-Agent": UA}, timeout=20,
    )
    r.raise_for_status()
    out = []
    for p in r.json().get("results", []):
        out.append(ImageAsset(url=p["urls"]["regular"], page_url=p["links"]["html"], source="unsplash",
                              license="Unsplash License", author=p["user"]["name"], query=query,
                              title=" ".join(x for x in (p.get("alt_description"), p.get("description")) if x)))
        # Unsplash API 가이드라인: 다운로드 시 download_location 호출
        try:
            requests.get(p["links"]["download_location"],
                         headers={"Authorization": f"Client-ID {settings.unsplash_access_key}"}, timeout=10)
        except requests.RequestException:
            pass
    return out
