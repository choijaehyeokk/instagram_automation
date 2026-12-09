"""데이터 릴스용 작은 원형 아이콘: 인물 얼굴·기업 로고·국기·지역 사진.

spec 항목의 "icon" 값:
- "flag:kr"      → 국기 (프로그램에 들어 있는 국기 278개 → 없으면 flagcdn.com)
- "wiki:삼성전자"  → 위키백과 문서 대표 이미지 (자유 라이선스 사진 우선 → 없으면 문서 대표 이미지 그대로: 로고·인물 사진 등)
받은 아이콘은 계정 폴더 icon_cache/ 에 남겨서 다음에 다시 받지 않는다. 못 찾으면 None → 이니셜 원으로 그린다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from instagen.core.images import download, fingerprint

FLAGS = Path(__file__).resolve().parents[2] / "assets_flags"
from instagen.core.models import ImageAsset


def fetch(icon: str, cache_dir: Path) -> str | None:
    icon = (icon or "").strip()
    if ":" not in icon:
        return None
    kind, name = (x.strip() for x in icon.split(":", 1))
    if not name:
        return None
    if kind == "flag":
        local = FLAGS / f"{name.lower()}.png"
        if local.exists():
            return str(local)
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = fingerprint(f"{kind}:{name.lower()}")
    index = cache_dir / "index.json"
    known = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
    if key in known:
        p = known[key]
        return p if p and Path(p).exists() else None   # 예전에 못 찾은 것도 기억 (다시 검색 안 함)
    path = None
    failed = False
    try:
        if kind == "flag" and re.fullmatch(r"[a-zA-Z]{2}(-[a-zA-Z]{2,3})?", name):
            got = download(ImageAsset(url=f"https://flagcdn.com/w320/{name.lower()}.png", source="flag"), cache_dir, key)
            path = got.path
        elif kind == "wiki":
            from instagen.core.images import wikimedia

            asset = wikimedia.entity_image(name, icon=True) or wikimedia.page_thumbnail(name)
            if asset:
                path = download(asset, cache_dir, key).path
    except Exception:  # noqa: BLE001
        path, failed = None, True
    if failed:  # 네트워크 문제는 기억하지 않음 → 다음에 다시 시도
        return None
    known[key] = path
    index.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return path
