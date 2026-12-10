"""데이터 릴스용 큰 사진: 비교 대상(사람·제품·브랜드·장소)의 실사진.

spec 값 형식:
- "wiki:손흥민"        → 위키백과 문서 대표 사진 (Commons 자유 라이선스 1600px → 없으면 문서 대표 이미지 썸네일)
- "stock:espresso cup" → 무료 사진 검색: Pexels → Unsplash → Openverse → Wikimedia Commons (영어 검색어 권장)
받은 사진과 저작권 정보는 계정 폴더 photo_cache/ 에 남겨서 다음에 다시 받지 않는다. 못 찾으면 None.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from instagen.core.images import download, fingerprint
from instagen.core.models import ImageAsset


def _candidates(kind: str, name: str) -> list[ImageAsset]:
    if kind == "wiki":
        from instagen.core.images import wikimedia

        out = [wikimedia.entity_image(name)]
        if not out[0]:
            out.append(wikimedia.page_thumbnail(name, size=1000))
        return [a for a in out if a]
    from instagen.core.images import openverse, stock, wikimedia

    for fn in (stock.pexels, stock.unsplash, openverse.search, wikimedia.search):
        try:
            got = fn(name)
        except Exception:  # noqa: BLE001  (소스 하나가 막혀도 다음 소스로)
            got = []
        if got:
            return got[:3]
    return []


def fetch(ref: str, cache_dir: Path) -> ImageAsset | None:
    ref = (ref or "").strip()
    if ":" not in ref:
        ref = "stock:" + ref if ref else ""
    if not ref:
        return None
    kind, name = (x.strip() for x in ref.split(":", 1))
    if kind not in ("wiki", "stock") or not name:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = "p" + fingerprint(f"{kind}:{name.lower()}")
    index = cache_dir / "index.json"
    known = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
    if key in known:
        d = known[key]
        if d and Path(d.get("path", "")).exists():
            return ImageAsset(**d)
        if d is None:
            return None   # 예전에 못 찾은 것도 기억 (다시 검색 안 함)
    found, failed = None, False
    try:
        for a in _candidates(kind, name):
            try:
                found = download(a, cache_dir, key)
                break
            except Exception:  # noqa: BLE001
                failed = True
                continue
    except Exception:  # noqa: BLE001
        failed = True
    if found is None and failed:   # 네트워크 문제는 기억하지 않음 → 다음에 다시 시도
        return None
    known[key] = asdict(found) if found else None
    index.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return found
