"""Openverse (워드프레스 재단): CC 라이선스 사진 검색. 키 불필요. 상업적 이용 가능한 것만."""
from __future__ import annotations

import requests

from instagen.core.images import UA, guard
from instagen.core.models import ImageAsset

API = "https://api.openverse.org/v1/images/"


@guard("Openverse")
def search(query: str, limit: int = 6) -> list[ImageAsset]:
    r = requests.get(API, params={"q": query, "license_type": "commercial", "page_size": limit * 2,
                                  "mature": "false", "size": "large"},
                     headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    out = []
    for it in r.json().get("results", []):
        if (it.get("width") or 0) < 800 or it.get("filetype") not in (None, "jpg", "jpeg", "png"):
            continue
        lic = f"CC {it.get('license', '').upper()} {it.get('license_version', '')}".strip()
        if it.get("license") in ("cc0", "pdm"):
            lic = "CC0" if it.get("license") == "cc0" else "Public domain"
        out.append(ImageAsset(url=it["url"], page_url=it.get("foreign_landing_url", ""), source="openverse",
                              license=lic, author=(it.get("creator") or "")[:60], query=query,
                              title=" ".join([it.get("title") or ""] + [x.get("name", "") for x in (it.get("tags") or [])])[:400]))
        if len(out) >= limit:
            break
    return out
