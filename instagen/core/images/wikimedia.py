"""Wikimedia Commons: 자유 라이선스 실사진 (CC0 / Public domain / CC BY / CC BY-SA). 키 불필요."""
from __future__ import annotations

import html
import re

import requests

from instagen.core.images import UA
from instagen.core.models import ImageAsset

API = "https://commons.wikimedia.org/w/api.php"
_OK_LICENSE = re.compile(r"^(cc0|public domain|pd|cc by(-sa)? [0-9.]+|cc by(-sa)?)", re.I)
_TAG = re.compile(r"<[^>]+>")


def search(query: str, limit: int = 8, min_width: int = 900) -> list[ImageAsset]:
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": limit * 2,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600,
    }
    r = requests.get(API, params=params, headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    out: list[ImageAsset] = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") not in ("image/jpeg", "image/png") or info.get("width", 0) < min_width:
            continue
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not _OK_LICENSE.match(lic.strip()):
            continue
        author = html.unescape(_TAG.sub("", (meta.get("Artist") or {}).get("value", ""))).strip()
        out.append(ImageAsset(
            url=info.get("thumburl") or info.get("url", ""),
            page_url=info.get("descriptionurl", ""),
            source="wikimedia", license=lic, author=author[:60], query=query,
        ))
        if len(out) >= limit:
            break
    return out
