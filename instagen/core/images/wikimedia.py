"""Wikimedia Commons: 자유 라이선스 실사진 (CC0 / Public domain / CC BY / CC BY-SA). 키 불필요."""
from __future__ import annotations

import html
import re

import requests

from instagen.core.images import UA, guard
from instagen.core.models import ImageAsset

API = "https://commons.wikimedia.org/w/api.php"
_OK_LICENSE = re.compile(r"^(cc0|public domain|pd|cc by(-sa)? [0-9.]+|cc by(-sa)?)", re.I)
_TAG = re.compile(r"<[^>]+>")


@guard("Wikimedia")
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
        desc = html.unescape(_TAG.sub(" ", (meta.get("ImageDescription") or {}).get("value", "")))
        out.append(ImageAsset(
            title=f"{page.get('title', '')} {desc}"[:400], url=info.get("thumburl") or info.get("url", ""),
            page_url=info.get("descriptionurl", ""),
            source="wikimedia", license=lic, author=author[:60], query=query,
        ))
        if len(out) >= limit:
            break
    return out


@guard("Wikimedia", empty=lambda: None)
def _commons_file(filename: str, min_width: int = 700, width: int = 1600, allow_svg: bool = False) -> ImageAsset | None:
    """Commons 파일 하나의 자유 라이선스 정보. Commons에 없거나(비자유 로컬 파일) 라이선스가 맞지 않으면 None."""
    r = requests.get(API, params={"action": "query", "format": "json", "titles": f"File:{filename}",
                                  "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width},
                     headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    for page in ((r.json().get("query") or {}).get("pages") or {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        mimes = ("image/jpeg", "image/png") + (("image/svg+xml",) if allow_svg else ())
        if info.get("mime") not in mimes or info.get("width", 0) < min_width:
            return None
        meta = info.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value", "")
        if not _OK_LICENSE.match(lic.strip()):
            return None
        author = html.unescape(_TAG.sub("", (meta.get("Artist") or {}).get("value", ""))).strip()
        return ImageAsset(url=info.get("thumburl") or info.get("url", ""), page_url=info.get("descriptionurl", ""),
                          source="wikimedia", license=lic, author=author[:60], title=page.get("title", ""))
    return None


def entity_image(name: str, langs: tuple[str, ...] = ("ko", "en"), icon: bool = False) -> ImageAsset | None:
    """인물·기관·장소 이름 → 위키백과 문서의 대표 사진 (Commons 자유 라이선스일 때만).
    예: '한국은행' → 한국은행 본관 사진, 정치인 이름 → 공식 활동 사진."""
    for lang in langs:
        try:
            r = requests.get(f"https://{lang}.wikipedia.org/w/api.php", params={
                "action": "query", "format": "json", "titles": name, "redirects": 1,
                "prop": "pageimages", "piprop": "name"}, headers={"User-Agent": UA}, timeout=15)
            r.raise_for_status()
        except requests.RequestException:
            continue
        for page in ((r.json().get("query") or {}).get("pages") or {}).values():
            file = page.get("pageimage")
            if not file:
                continue
            asset = _commons_file(file, min_width=80, width=400, allow_svg=True) if icon else _commons_file(file)
            if asset:
                asset.query = name
                asset.title = f"{name} {asset.title}"
                return asset
    return None


def page_thumbnail(name: str, langs: tuple[str, ...] = ("ko", "en"), size: int = 400) -> ImageAsset | None:
    """위키백과 문서 대표 이미지의 썸네일 (라이선스 무관: 로고·인물 사진 등). 아이콘용."""
    for lang in langs:
        try:
            r = requests.get(f"https://{lang}.wikipedia.org/w/api.php", params={
                "action": "query", "format": "json", "titles": name, "redirects": 1,
                "prop": "pageimages", "piprop": "thumbnail", "pithumbsize": size}, headers={"User-Agent": UA}, timeout=15)
            r.raise_for_status()
        except requests.RequestException:
            continue
        for page in ((r.json().get("query") or {}).get("pages") or {}).values():
            th = (page.get("thumbnail") or {}).get("source")
            if th:
                return ImageAsset(url=th, page_url=f"https://{lang}.wikipedia.org/wiki/{name}", source="wikipedia",
                                  title=name, query=name)
    return None
