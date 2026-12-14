"""factual. — 한국·세계 데이터 릴스. 훅 헤드라인 → 순위·티어·막대가 하나씩 공개 → 전체 보드 유지.

레퍼런스: 크고 굵은 도발형 헤드라인(포인트 단어는 빨강), 빽빽한 순위표·티어표, 큰 숫자, 하단 출처.
게시물 1개 = 릴스 1편 (+ 마지막 화면 PNG 1장).
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from instagen.concepts.factual import prompts
from instagen.concepts.spec_base import SpecConcept
from instagen.core import draw as D
from instagen.core.models import Post

INK = "#0D1B2E"
SUB = "#5A6270"
RED = "#1677FF"     # 강조색 (프로필 파랑). 이름은 예전 호환용
SKY = "#38BDF8"
MINT = "#2DD4BF"
SOFT = "#E8F4FF"
NAVY = "#0D2B55"
LINE = "#E6E9EF"
BAR = "#CFE3F7"
PAPER = "#F6F7F9"
FONT = "pretendard"
TYPES = {"table": "순위표 TOP N", "tier": "티어표 S~E", "bars": "가로 막대", "column": "세로 막대",
         "line": "꺾은선 추이", "donut": "도넛 비중", "versus": "VS 대결", "picto": "100명 중 N명", "map": "시도 지도", "tree": "구조도",
         "matchup": "1:1 스탯 대결", "reveal": "정체 공개 (차트 없이)"}
SCOPES = {"mix": "섞기 (넓게·좁게 번갈아)", "wide": "넓게 (나라·전국 통계)", "narrow": "좁게 (1:1·작은 범위)"}
SCOPE_RULE = {
    "wide": "이번에는 모두 넓은 범위(scope wide): 나라·전국·세계 단위 통계, 순위·추이·지도.",
    "narrow": "이번에는 모두 좁은 범위(scope narrow): 사람 vs 사람, 팀·브랜드·제품·도시 1:1 대결이나 특정 집단(20대만, 특정 직업만) 같은 작은 범위. matchup·versus 형식을 우선.",
}
STORIES = {"myth": "상식 깨기", "countdown": "순위 카운트다운", "timeline": "변화 타임라인", "map": "지도",
           "scale": "체감 환산", "versus": "대결", "classic": "기본", "mystery": "정체 맞히기"}
ANGLES = {"oing": "오잉?", "mystery": "이건 뭘까?", "flip": "반전", "self": "자기 진단", "real": "숨은 진짜 숫자", "rank": "순위 맞히기",
          "versus": "아는 이름 대결", "scale": "환산"}
CLICK_MIN = 7   # 클릭 점수(10점 만점) 기준: 내 얘기·의외성·궁금증 갭·아는 이름·공유욕 각 0~2


def click_score(d: dict) -> float:
    """LLM이 매긴 클릭 점수. 없으면(예전 데이터) 기준 점수로 본다."""
    spec = d.get("spec") or (d.get("extra") or {}).get("spec") or {}
    try:
        return float((spec.get("click") or {}).get("score", CLICK_MIN))
    except (TypeError, ValueError):
        return float(CLICK_MIN)


TIER_COLORS = {"S": "#1677FF", "A": "#1FA2F5", "B": "#22C3E6", "C": "#2DD4BF", "D": "#7DD3C8", "E": "#A9B8CC"}
MEDAL = {1: "#1677FF", 2: "#38BDF8", 3: "#2DD4BF"}
M = 60
HOOK_SEC, STEP_SEC, LINE_STEP_SEC, HOLD_SEC = 1.8, 0.5, 0.8, 5.0


# ---------- 글자: *강조* 는 빨강 ----------
def _segments(line: str) -> list[tuple[str, bool]]:
    parts = re.split(r"(\*[^*]+\*)", line)
    return [(p[1:-1], True) if p.startswith("*") and p.endswith("*") else (p, False) for p in parts if p]


def _rich_width(line: str, f) -> float:
    return sum(f.getlength(t) for t, _ in _segments(line))


def mask_words(spec: dict) -> set[str]:
    """궁금증 설정: 표지 헤드라인에서 네모로 가릴 강조어.

    spec["hook_mask"]에 단어가 있으면 그대로 쓰고, 없으면 숫자가 든 *강조* 중 마지막 것(결과 숫자) 하나.
    헤드라인이 이미 질문(?로 끝남)이면 가릴 게 없다 → 빈 집합.
    """
    if spec.get("hook_mask"):
        return {str(x) for x in spec["hook_mask"]}
    hook = str(spec.get("hook") or "").strip()
    if hook.endswith("?"):
        return set()
    hits = [t for ln in hook.split("\n") for t, hl in _segments(ln) if hl and re.search(r"\d", t)]
    return {hits[-1]} if hits else set()


def _rich(d, cx: float, y: float, line: str, f, color=INK, accent=RED, mask: set[str] | None = None, img=None) -> None:
    x = cx - _rich_width(line, f) / 2
    for t, hl in _segments(line):
        if hl and mask and t in mask and img is not None:
            # 결과 숫자 자리를 같은 폭의 네모로 가린다 (안에 ?)
            w = f.getlength(t)
            top, bot = y + f.size * 0.12, y + f.size * 1.18
            D.paste_gradient_rounded(img, (x + 4, top, x + w - 4, bot), RED, MINT, int(f.size * 0.18))
            qf = D.font(FONT, "black", int(f.size * 0.7))
            d.text((x + w / 2 - qf.getlength("?") / 2, (top + bot) / 2 - qf.size * 0.62), "?", font=qf, fill="white")
            x += w
            continue
        d.text((x, y), t, font=f, fill=accent if hl else color)
        x += f.getlength(t)


def _headline_font(lines: list[str], max_size: int, width: int, min_size: int = 56):
    size = max_size
    while size > min_size and max(_rich_width(ln, D.font(FONT, "black", size)) for ln in lines) > width:
        size -= 4
    return D.font(FONT, "black", size)


def _count(v: float, p: float) -> float:
    return v * (1 - (1 - min(1.0, p)) ** 3)


_DEC = [None]   # spec["decimals"] (예: 0.80처럼 끝자리 0을 살릴 때)


def _fmt(v, unit: str = "", like=None) -> str:
    ref = like if like is not None else v
    dec = _DEC[0] if _DEC[0] is not None else (len(str(ref).split(".")[1]) if "." in str(ref) else 0)
    txt = f"{float(v):,.{dec}f}" if isinstance(v, (int, float)) or str(v).replace(".", "", 1).isdigit() else str(v)
    return txt + (unit or "")


# ---------- 아이콘 (얼굴·로고·국기·지역) ----------
def _has_icons(items) -> bool:
    return any(isinstance(it, dict) and (it.get("icon") or it.get("icon_path") or it.get("photo_path")) for it in items or [])


# ---------- 큰 사진 (비교 대상 실사진) ----------
def _ok(path) -> bool:
    return bool(path) and Path(str(path)).exists()


@lru_cache(maxsize=64)
def _photo_fit(path: str, w: int, h: int) -> Image.Image | None:
    from PIL import ImageOps

    try:
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    except Exception:  # noqa: BLE001
        return None
    return ImageOps.fit(im, (w, h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.28))


def _fade_mask(w: int, h: int, fade: float = 0.38, side: str = "") -> Image.Image:
    """아래쪽(fade 비율만큼)이 투명해지는 마스크. side='l'/'r'이면 가운데 쪽 가장자리도 살짝 흐리게."""
    m = Image.new("L", (w, h), 255)
    dm = ImageDraw.Draw(m)
    start = int(h * (1 - fade))
    for y in range(start, h):
        a = int(255 * (1 - ((y - start) / max(1, h - start)) ** 1.6))
        dm.line((0, y, w, y), fill=a)
    return m


def photo_pair(spec: dict) -> list[dict] | None:
    """표지에 좌우로 나눠 넣을 두 주인공 (matchup의 sides, versus의 items) — 둘 다 사진이 있을 때만."""
    kind = spec.get("type")
    two = (spec.get("sides") if kind == "matchup" else spec.get("items") if kind == "versus" else None) or []
    two = [x for x in two[:2] if isinstance(x, dict)]
    return two if len(two) == 2 and all(_ok(x.get("photo_path")) for x in two) else None


def _photo_cover(img, d, spec: dict, y0: int, y1: int) -> bool:
    """표지 위쪽에 실사진: 두 주인공이면 좌우 분할 + 가운데 VS, 하나면 꽉 찬 사진. 아래로 갈수록 배경에 스며든다."""
    pair = photo_pair(spec)
    h = y1 - y0
    if pair:
        gap = 10
        w = (D.W - gap) // 2
        for i, it in enumerate(pair):
            ph = _photo_fit(str(it["photo_path"]), w, h)
            if ph is None:
                return False
            x = 0 if i == 0 else w + gap
            img.paste(ph, (x, y0), _fade_mask(w, h))
            # 이름표
            nf = D.font(FONT, "black", 50)
            lab = str(it.get("label", ""))
            while nf.getlength(lab) > w - 80 and nf.size > 26:
                nf = D.font(FONT, "black", nf.size - 2)
            tw = nf.getlength(lab) + 44
            cx = x + w / 2
            col = RED if i == 0 else "#0F9F8F"
            d.rounded_rectangle((cx - tw / 2, y1 - 150, cx + tw / 2, y1 - 150 + nf.size + 30), radius=24, fill=col)
            D.center_text(d, cx, y1 - 150 + 12, lab, nf, "white")
        vs = D.font(FONT, "black", 60)
        my = y0 + h * 0.48
        d.ellipse((D.W / 2 - 70, my - 70, D.W / 2 + 70, my + 70), fill="white")
        d.ellipse((D.W / 2 - 62, my - 62, D.W / 2 + 62, my + 62), fill=NAVY)
        D.center_text(d, D.W / 2, my - vs.size * 0.66, "VS", vs, "white")
        return True
    cp = spec.get("cover_photo_path")
    if _ok(cp):
        ph = _photo_fit(str(cp), D.W, h)
        if ph is None:
            return False
        img.paste(ph, (0, y0), _fade_mask(D.W, h, fade=0.45))
        return True
    return False


def has_cover_photo(spec: dict) -> bool:
    return bool(photo_pair(spec) or _ok(spec.get("cover_photo_path")))


@lru_cache(maxsize=256)
def _icon_img(path: str, size: int) -> Image.Image | None:
    from PIL import ImageOps

    try:
        im = Image.open(path)
        im = ImageOps.exif_transpose(im).convert("RGBA")
    except Exception:  # noqa: BLE001
        return None
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))   # 투명 로고는 흰 바탕
    bg.alpha_composite(im)
    im = bg.convert("RGB")
    w, h = im.size
    logo_like = "assets_flags" not in path and im.getpixel((0, 0)) == (255, 255, 255) and im.getpixel((w - 1, h - 1)) == (255, 255, 255)
    if logo_like:   # 로고: 잘리지 않게 여백을 두고 가운데
        side = int(max(w, h) * 1.25)
        canvas = Image.new("RGB", (side, side), "white")
        canvas.paste(im, ((side - w) // 2, (side - h) // 2))
        im = canvas
    im = ImageOps.fit(im, (size, size), method=Image.Resampling.LANCZOS, centering=(0.5, 0.3))
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def _icon(img, d, it: dict, cx: float, cy: float, r: float, ring: str = "white", idx: int = 0) -> bool:
    """항목 아이콘을 원으로. 받은 이미지가 없으면 첫 글자 원. 아이콘 정보가 없으면 아무것도 안 그림."""
    if not isinstance(it, dict) or not (it.get("icon") or it.get("icon_path") or it.get("photo_path")):
        return False
    r = int(r)
    d.ellipse((cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4), fill=ring)
    src = next((str(it[k]) for k in ("photo_path", "icon_path") if it.get(k) and Path(str(it[k])).exists()), "")
    pic = _icon_img(src, 2 * r) if src else None
    if pic:
        img.paste(pic, (int(cx - r), int(cy - r)), pic)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=LINE, width=2)
    else:
        col = PALETTE[idx % len(PALETTE)]
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        ch = str(it.get("label", "?")).strip()[:1] or "?"
        f = D.font(FONT, "black", int(r * 1.0))
        D.center_text(d, cx, cy - f.size * 0.64, ch, f, "white")
    return True


# ---------- 보드 ----------
def _table(img, d, spec, box, shown: int, p: float) -> None:
    items = list(spec.get("items") or [])[:20]
    n = len(items)
    cols = 2 if n > 10 else 1
    per = math.ceil(n / cols)
    x0, y0, x1, y1 = box
    colw = (x1 - x0 - (30 if cols == 2 else 0)) / cols
    head_h = 64
    rh = min(118, (y1 - y0 - head_h) / per)
    heads = spec.get("columns") or ["순위", "항목", "값", ""]
    hf = D.font(FONT, "bold", 26)
    big = cols == 1
    lf = D.font(FONT, "black", int(min(44 if big else 34, rh * 0.38)))
    vf = D.font(FONT, "black", int(min(46 if big else 34, rh * 0.4)))
    sf = D.font(FONT, "bold", int(min(30 if big else 24, rh * 0.26)))
    rf = D.font(FONT, "black", int(min(32 if big else 26, rh * 0.3)))
    unit = spec.get("unit", "")
    icons = _has_icons(items)
    for c in range(cols):
        cx0 = x0 + c * (colw + 30)
        cx1 = cx0 + colw
        rank_w = 96 if big else 78
        sub_w = (170 if big else 120) if any(it.get("sub") for it in items) else 0
        val_r = cx1 - sub_w - 14
        d.rounded_rectangle((cx0, y0, cx1, y0 + head_h - 10), radius=14, fill=NAVY)
        for txt, xc in ((heads[0], cx0 + rank_w / 2), (heads[1], cx0 + rank_w + 20), (heads[2], val_r), (heads[3] if len(heads) > 3 else "", cx1 - sub_w / 2)):
            if not txt:
                continue
            tx = xc - hf.getlength(txt) / 2 if xc in (cx0 + rank_w / 2, cx1 - sub_w / 2) else (xc - hf.getlength(txt) if xc == val_r else xc)
            d.text((tx, y0 + 14), txt, font=hf, fill="white")
        for k in range(per):
            i = c * per + k
            if i >= n:
                break
            it = items[i]
            y = y0 + head_h + k * rh
            rank = i + 1
            visible = rank > n - shown
            cur = rank == n - shown + 1
            hl = rank == 1 or i == int(spec.get("highlight", 0) or 0)
            if hl and visible:
                d.rounded_rectangle((cx0, y + 4, cx1, y + rh - 4), radius=16, fill=SOFT)
            d.line((cx0 + 8, y + rh, cx1 - 8, y + rh), fill=LINE, width=2)
            bw = rank_w - 28
            bx, by = cx0 + 14, y + (rh - bw * 0.62) / 2
            d.rounded_rectangle((bx, by, bx + bw, by + bw * 0.62), radius=12, fill=MEDAL.get(rank, "#EEF1F5"))
            rt = f"{rank}위"
            d.text((bx + bw / 2 - rf.getlength(rt) / 2, by + bw * 0.31 - rf.size * 0.62), rt, font=rf,
                   fill="white" if rank in MEDAL else NAVY)
            if not visible:
                d.text((cx0 + rank_w + 20, y + rh / 2 - lf.size * 0.62), "?", font=lf, fill="#C3C9D3")
                continue
            q = p if cur else 1.0
            label = str(it.get("label", ""))
            lx = cx0 + rank_w + 20
            if icons:
                ir = min(34, rh * 0.32)
                _icon(img, d, it, lx + ir, y + rh / 2, ir, idx=i)
                lx += 2 * ir + 16
            lab_w = val_r - lx - vf.getlength(_fmt(it.get("value", ""), unit)) - 20
            ff = lf
            while ff.getlength(label) > lab_w and ff.size > 20:
                ff = D.font(FONT, "black", ff.size - 2)
            d.text((lx, y + rh / 2 - ff.size * 0.62), label, font=ff, fill=INK)
            v = it.get("value", "")
            vt = _fmt(_count(float(v), q), unit, like=v) if isinstance(v, (int, float)) else str(v)
            d.text((val_r - vf.getlength(vt), y + rh / 2 - vf.size * 0.62), vt, font=vf, fill=RED if hl else NAVY)
            if sub_w and it.get("sub"):
                st = str(it["sub"])
                d.text((cx1 - sub_w / 2 - sf.getlength(st) / 2, y + rh / 2 - sf.size * 0.62), st, font=sf, fill=RED if hl else SUB)


def _tier(img, d, spec, box, shown: int, p: float) -> None:
    tiers = [t for t in (spec.get("tiers") or []) if t.get("items")]
    x0, y0, x1, y1 = box
    n = len(tiers)
    gap = 14
    rh = (y1 - y0 - gap * (n - 1)) / max(1, n)
    for i, t in enumerate(tiers):
        y = y0 + i * (rh + gap)
        name = str(t.get("name", "S"))
        col = TIER_COLORS.get(name[:1], "#94A3B8")
        visible = i >= n - shown
        d.rounded_rectangle((x0, y, x1, y + rh), radius=18, fill="white", outline=LINE, width=2)
        d.rounded_rectangle((x0, y, x0 + 150, y + rh), radius=18, fill=col)
        d.rectangle((x0 + 130, y, x0 + 150, y + rh), fill=col)
        nf = D.font(FONT, "black", int(min(96, rh * 0.62)))
        d.text((x0 + 75 - nf.getlength(name) / 2, y + rh / 2 - nf.size * 0.68), name, font=nf, fill="white")
        if t.get("range"):
            rf = D.font(FONT, "bold", int(min(24, rh * 0.18)))
            d.text((x0 + 75 - rf.getlength(t["range"]) / 2, y + rh - rf.size - 10), str(t["range"]), font=rf, fill="white")
        items = t.get("items") or []
        cw = (x1 - x0 - 170) / max(1, min(4, len(items)) if len(items) <= 4 else 4)
        if not visible:
            qf = D.font(FONT, "black", int(rh * 0.4))
            d.text((x0 + 190, y + rh / 2 - qf.size * 0.62), "? ? ?", font=qf, fill="#D3D8E0")
            continue
        rows = math.ceil(len(items) / 4)
        for k, it in enumerate(items[:8]):
            r, c = divmod(k, 4)
            cx = x0 + 160 + cw * c + cw / 2
            sub_h = rh / rows
            cy = y + sub_h * r + sub_h / 2
            lf = D.font(FONT, "black", int(min(44, sub_h * 0.34)))
            vf = D.font(FONT, "black", int(min(38, sub_h * 0.3)))
            lab, val = str(it.get("label", "")), it.get("value", "")
            while lf.getlength(lab) > cw - 16 and lf.size > 18:
                lf = D.font(FONT, "black", lf.size - 2)
            D.center_text(d, cx, cy - lf.size * 0.95, lab, lf, INK)
            q = p if i == n - shown else 1.0
            vt = _fmt(_count(float(val), q), spec.get("unit", ""), like=val) if isinstance(val, (int, float)) else str(val)
            D.center_text(d, cx, cy + 6, vt, vf, RED if name.startswith("S") else SUB)
            if c and r == 0 or c:
                d.line((x0 + 160 + cw * c, y + 16, x0 + 160 + cw * c, y + rh - 16), fill=LINE, width=2)


def _bars(img, d, spec, box, shown: int, p: float) -> None:
    items = list(spec.get("items") or [])[:12]
    n = len(items)
    x0, y0, x1, y1 = box
    vals = [float(it.get("value", 0) or 0) for it in items]
    vmax = max(vals) or 1
    rh = min(150, (y1 - y0) / max(1, n))
    top = y0 + ((y1 - y0) - rh * n) / 2
    lf = D.font(FONT, "black", int(min(44, rh * 0.36)))
    vf = D.font(FONT, "black", int(min(54, rh * 0.42)))
    lab_w = max(lf.getlength(str(it.get("label", ""))) for it in items) + 26 if items else 200
    lab_w = min(lab_w, 330)
    icons = _has_icons(items)
    ir = min(32, rh * 0.3)
    if icons:
        lab_w += 2 * ir + 14
    unit = spec.get("unit", "")
    hl = int(spec.get("highlight", 0) or 0)
    val_w = max(vf.getlength(_fmt(v, unit, like=v)) for v in vals) + 24 if vals else 160
    bar_x0, bar_x1 = x0 + lab_w, x1 - val_w
    d.line((bar_x0, top - 10, bar_x0, top + rh * n + 4), fill="#9AA3B0", width=3)
    for i, it in enumerate(items):
        y = top + i * rh
        lab = str(it.get("label", ""))
        ff = lf
        room = lab_w - 26 - (2 * ir + 14 if icons else 0)
        while ff.getlength(lab) > room and ff.size > 20:
            ff = D.font(FONT, "black", ff.size - 2)
        d.text((bar_x0 - 22 - ff.getlength(lab), y + rh / 2 - ff.size * 0.62), lab, font=ff, fill=INK)
        if icons:
            _icon(img, d, it, bar_x0 - 22 - ff.getlength(lab) - 12 - ir, y + rh / 2, ir, idx=i)
        bh = rh * 0.5
        by = y + (rh - bh) / 2
        d.rounded_rectangle((bar_x0, by, bar_x1, by + bh), radius=bh / 2, fill="#EEF1F5")
        if i >= shown:
            continue
        q = p if i == shown - 1 else 1.0
        w = max(bh, (bar_x1 - bar_x0) * vals[i] / vmax * (1 - (1 - q) ** 3))
        if i == hl:
            D.paste_gradient_rounded(img, (bar_x0, by, bar_x0 + w, by + bh), SKY, MINT, int(bh / 2))
        else:
            d.rounded_rectangle((bar_x0, by, bar_x0 + w, by + bh), radius=bh / 2, fill=BAR)
        vt = _fmt(_count(vals[i], q), unit, like=it.get("value"))
        d.text((bar_x0 + w + 18, y + rh / 2 - vf.size * 0.62), vt, font=vf, fill=RED if i == hl else NAVY)


PALETTE = [RED, SKY, MINT, "#7DD3C8", "#93A8F4", "#C7D2E0"]


def _ease(p: float) -> float:
    return 1 - (1 - max(0.0, min(1.0, p))) ** 3


def _vgrad_rounded(img, box, top, bottom, radius: int) -> None:
    x0, y0, x1, y1 = [int(v) for v in box]
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    g = D.vgradient((x1 - x0, y1 - y0), top, bottom)
    m = Image.new("L", g.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, g.size[0] - 1, g.size[1] - 1), radius=min(radius, (x1 - x0) // 2), fill=255)
    img.paste(g, (x0, y0), m)


def _num(it) -> float:
    try:
        return float(it.get("value", 0) or 0)
    except (TypeError, ValueError):
        return 0.0


def _hl(spec, n: int, default: int = 0) -> int:
    h = spec.get("highlight")
    return int(h) if isinstance(h, (int, float)) and 0 <= int(h) < n else default


def _column(img, d, spec, box, shown: int, p: float) -> None:
    """세로 막대: 왼쪽부터 하나씩 솟아오른다."""
    items = list(spec.get("items") or [])[:10]
    n = len(items)
    if not n:
        return
    x0, y0, x1, y1 = box
    vals = [_num(it) for it in items]
    vmax = max(vals) or 1
    unit = spec.get("unit", "")
    hl = _hl(spec, n)
    lab_h = 110
    base = y1 - lab_h
    top = y0 + 90
    slot = (x1 - x0) / n
    bw = min(150, slot * 0.62)
    vf = D.font(FONT, "black", int(min(52, slot * 0.3)))
    lf = D.font(FONT, "black", int(min(38, slot * 0.24)))
    d.line((x0, base, x1, base), fill="#9AA3B0", width=3)
    for i, it in enumerate(items):
        cx = x0 + slot * i + slot / 2
        lab = str(it.get("label", ""))
        ff = lf
        while ff.getlength(lab) > slot - 8 and ff.size > 18:
            ff = D.font(FONT, "black", ff.size - 2)
        D.center_text(d, cx, base + 24, lab, ff, INK if i < shown else "#B8C0CC")
        if it.get("sub"):
            sf = D.font(FONT, "bold", 24)
            D.center_text(d, cx, base + 30 + ff.size, str(it["sub"]), sf, SUB)
        d.rounded_rectangle((cx - bw / 2, top, cx + bw / 2, base - 2), radius=int(bw / 2.6), fill="#EEF1F5")
        if i >= shown:
            continue
        q = p if i == shown - 1 else 1.0
        h = max(bw * 0.5, (base - top) * vals[i] / vmax * _ease(q))
        if i == hl:
            _vgrad_rounded(img, (cx - bw / 2, base - h, cx + bw / 2, base - 2), SKY, MINT, int(bw / 2.6))
        else:
            d.rounded_rectangle((cx - bw / 2, base - h, cx + bw / 2, base - 2), radius=int(bw / 2.6), fill=BAR)
        vt = _fmt(_count(vals[i], q), unit, like=it.get("value"))
        ff = vf
        while ff.getlength(vt) > slot - 6 and ff.size > 20:
            ff = D.font(FONT, "black", ff.size - 2)
        D.center_text(d, cx, base - h - ff.size - 18, vt, ff, RED if i == hl else NAVY)


def _line(img, d, spec, box, shown: int, p: float) -> None:
    """꺾은선: 점을 따라 선이 그려지고, 맨 앞 점이 빛난다."""
    items = list(spec.get("items") or [])[:12]
    n = len(items)
    if n < 2:
        return _column(img, d, spec, box, shown, p)
    x0, y0, x1, y1 = box
    vals = [_num(it) for it in items]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or abs(hi) or 1
    lo, hi = lo - span * 0.45, hi + span * 0.35
    unit = spec.get("unit", "")
    hl = _hl(spec, n, n - 1)
    px0, px1, py0, py1 = x0 + 50, x1 - 50, y0 + 110, y1 - 100
    for k in range(4):
        gy = py0 + (py1 - py0) * k / 3
        d.line((x0, gy, x1, gy), fill=LINE, width=2)
    pts = [(px0 + (px1 - px0) * i / (n - 1), py1 - (py1 - py0) * (vals[i] - lo) / (hi - lo)) for i in range(n)]
    lf = D.font(FONT, "black", int(min(34, (px1 - px0) / n * 0.32)))
    for i, it in enumerate(items):
        D.center_text(d, pts[i][0], py1 + 40, str(it.get("label", "")), lf, INK if i < shown else "#B8C0CC")
    if shown <= 0:
        return
    # 타임라인: 지금 그려지는 시점을 배경에 크게
    if spec.get("story") == "timeline" and not (shown == n and p >= 0.999):
        yf = D.font(FONT, "black", 150)
        yt = str(items[shown - 1].get("label", ""))
        d.text((x1 - 20 - yf.getlength(yt), py1 - yf.size * 1.25), yt, font=yf, fill=D.mix("#FFFFFF", SKY, 0.3))
    # 지금까지 그려진 경로 (마지막 구간은 p만큼)
    path = pts[:shown]
    if shown >= 2:
        a, b = pts[shown - 2], pts[shown - 1]
        e = _ease(p)
        path = pts[:shown - 1] + [(a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e)]
    # 선 아래 옅은 면
    area = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ad = ImageDraw.Draw(area)
    if len(path) >= 2:
        ad.polygon(path + [(path[-1][0], py1), (path[0][0], py1)], fill=(*D.rgb(SKY), 46))
    img.paste(area, (0, 0), area)
    if len(path) >= 2:
        for a, b in zip(path, path[1:]):
            d.line((a, b), fill=D.mix(SKY, MINT, (a[0] - px0) / max(1, px1 - px0)), width=12)
            d.ellipse((a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6), fill=D.mix(SKY, MINT, (a[0] - px0) / max(1, px1 - px0)))
    vf = D.font(FONT, "black", int(min(40, (px1 - px0) / n * 0.34)))
    for i in range(shown):
        x, y = pts[i]
        done = i < shown - 1 or p >= 0.999 or shown == 1
        if not done:
            continue
        big = i == hl
        r = 18 if big else 12
        d.ellipse((x - r, y - r, x + r, y + r), fill="white", outline=RED if big else NAVY, width=7 if big else 5)
        vt = _fmt(vals[i], unit, like=items[i].get("value"))
        slot = (px1 - px0) / (n - 1) * 0.92
        ff = vf
        while ff.getlength(vt) > slot and ff.size > 18:
            ff = D.font(FONT, "black", ff.size - 2)
        if big:
            bf = D.font(FONT, "black", 46)
            w = bf.getlength(vt) + 44
            bx = min(max(x - w / 2, x0), x1 - w)
            D.paste_gradient_rounded(img, (bx, y - 104, bx + w, y - 34), RED, MINT, 30)
            d.text((bx + 22, y - 99), vt, font=bf, fill="white")
        else:
            D.center_text(d, x, y - ff.size - 30, vt, ff, NAVY)
    # 맨 앞에서 움직이는 점
    hx, hy = path[-1]
    if not (shown == n and p >= 0.999):
        d.ellipse((hx - 30, hy - 30, hx + 30, hy + 30), fill=(*D.mix("#FFFFFF", SKY, 0.35),))
        d.ellipse((hx - 16, hy - 16, hx + 16, hy + 16), fill=RED)


def _donut(img, d, spec, box, shown: int, p: float) -> None:
    """도넛: 조각이 시계 방향으로 하나씩 채워진다."""
    items = list(spec.get("items") or [])[:6]
    n = len(items)
    if not n:
        return
    x0, y0, x1, y1 = box
    vals = [_num(it) for it in items]
    tot = sum(vals) or 1
    unit = spec.get("unit", "")
    hl = _hl(spec, n)
    leg_h = 80 * math.ceil(n / 2) + 20
    size = int(min(x1 - x0 - 40, y1 - y0 - leg_h - 30))
    cx, cy = D.W / 2, y0 + size / 2 + 10
    s = 2
    layer = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse((0, 0, size * s - 1, size * s - 1), fill=(*D.rgb("#EEF1F5"), 255))
    start = -90.0
    for i in range(min(shown, n)):
        ext = 360 * vals[i] / tot * (_ease(p) if i == shown - 1 else 1.0)
        col = PALETTE[i % len(PALETTE)]
        grow = 0 if i != hl else 0
        ld.pieslice((grow, grow, size * s - 1 - grow, size * s - 1 - grow), start, start + ext, fill=(*D.rgb(col), 255))
        start += 360 * vals[i] / tot
    hole = size * s * 0.29
    c = size * s / 2
    ld.ellipse((c - hole, c - hole, c + hole, c + hole), fill=(0, 0, 0, 0))
    # 조각 사이 흰 틈
    start = -90.0
    for i in range(min(shown, n)):
        a = math.radians(start)
        ld.line((c + hole * math.cos(a), c + hole * math.sin(a), c + c * math.cos(a), c + c * math.sin(a)), fill=(255, 255, 255, 255), width=8)
        start += 360 * vals[i] / tot
    layer = layer.resize((size, size), Image.LANCZOS)
    img.paste(layer, (int(cx - size / 2), int(y0 + 10)), layer)
    # 가운데 숫자: 공개 중인 조각 (다 열리면 강조 조각)
    k = hl if shown >= n else max(0, shown - 1)
    if shown > 0:
        q = 1.0 if shown >= n or k != shown - 1 else p
        vt = _fmt(_count(vals[k], q), unit, like=items[k].get("value"))
        bf = D.font(FONT, "black", int(size * 0.15))
        D.center_text(d, cx, cy - bf.size * 0.75, vt, bf, D.mix(PALETTE[k % len(PALETTE)], INK, 0.0 if k < 2 else 0.35))
        lf = D.font(FONT, "black", int(size * 0.06))
        lab = str(items[k].get("label", ""))
        while lf.getlength(lab) > hole * 1.7 / s * 2 and lf.size > 18:
            lf = D.font(FONT, "black", lf.size - 2)
        D.center_text(d, cx, cy + bf.size * 0.42, lab, lf, INK)
    # 범례 2열
    ly = y0 + size + 40
    cw = (x1 - x0) / 2
    lf = D.font(FONT, "black", 34)
    for i, it in enumerate(items):
        r, cc = divmod(i, 2)
        lx, yy = x0 + cc * cw + 20, ly + r * 80
        on = i < shown
        d.rounded_rectangle((lx, yy + 8, lx + 34, yy + 42), radius=10, fill=PALETTE[i % len(PALETTE)] if on else "#E2E6EC")
        lab = str(it.get("label", ""))
        vt = _fmt(vals[i], unit, like=it.get("value")) if on else "?"
        d.text((lx + 52, yy + 4), lab, font=lf, fill=INK if on else "#B8C0CC")
        d.text((lx + cw - 60 - lf.getlength(vt), yy + 4), vt, font=lf, fill=NAVY if on else "#B8C0CC")


def _versus(img, d, spec, box, shown: int, p: float) -> None:
    """VS 대결: 두 기둥이 차례로 솟고, 다 열리면 'N배' 배지 + 줄다리기 막대."""
    items = list(spec.get("items") or [])[:2]
    if len(items) < 2:
        return _column(img, d, spec, box, shown, p)
    x0, y0, x1, y1 = box
    vals = [_num(it) for it in items]
    vmax = max(vals) or 1
    unit = spec.get("unit", "")
    cols = [(RED, SKY), (MINT, "#7DD3C8")]
    small = (y1 - y0) < 1000          # 피드 4:5
    base = y1 - (190 if small else 260)
    top = y0 + (210 if small else 330)
    half = (x1 - x0) / 2
    bw = 250
    lf = D.font(FONT, "black", 54)
    for i, it in enumerate(items):
        cx = x0 + half * i + half / 2
        lab = str(it.get("label", ""))
        ff = lf
        while ff.getlength(lab) > half - 40 and ff.size > 24:
            ff = D.font(FONT, "black", ff.size - 2)
        D.center_text(d, cx, base + 26, lab, ff, INK)
        if it.get("sub"):
            D.center_text(d, cx, base + 34 + ff.size, str(it["sub"]), D.font(FONT, "bold", 28), SUB)
        d.rounded_rectangle((cx - bw / 2, top, cx + bw / 2, base), radius=40, fill="#EEF1F5")
        if i >= shown:
            if not _icon(img, d, it, cx, (top + base) / 2, 80, ring=LINE, idx=i):
                qf = D.font(FONT, "black", 120)
                D.center_text(d, cx, (top + base) / 2 - 80, "?", qf, "#C3C9D3")
            continue
        q = p if i == shown - 1 else 1.0
        h = max(80, (base - top) * vals[i] / vmax * _ease(q))
        _vgrad_rounded(img, (cx - bw / 2, base - h, cx + bw / 2, base), cols[i][0], cols[i][1], 40)
        if _has_icons(items):
            _icon(img, d, it, cx, base - min(h, 220) / 2 if h < 220 else base - 110, min(70, max(34, h / 2 - 12)), idx=i)
        vt = _fmt(_count(vals[i], q), unit, like=it.get("value"))
        vf = D.font(FONT, "black", 76 if small else 92)
        while vf.getlength(vt) > half - 130 and vf.size > 40:
            vf = D.font(FONT, "black", vf.size - 4)
        D.center_text(d, cx, base - h - vf.size - (22 if small else 30), vt, vf, cols[i][0] if i == 0 else "#0F9F8F")
    # 가운데 VS
    vs = D.font(FONT, "black", 54)
    mx, my = D.W / 2, (top + base) / 2 + 60
    d.ellipse((mx - 62, my - 62, mx + 62, my + 62), fill=NAVY)
    D.center_text(d, mx, my - vs.size * 0.66, "VS", vs, "white")
    # 줄다리기 막대 + 배수 배지
    ty = y1 - 70
    d.rounded_rectangle((x0, ty, x1, ty + 44), radius=22, fill="#EEF1F5")
    if shown >= 2:
        e = _ease(p)
        share = vals[0] / (sum(vals) or 1)
        mid = x0 + (x1 - x0) * (0.5 + (share - 0.5) * e)
        D.paste_gradient_rounded(img, (x0, ty, mid, ty + 44), RED, SKY, 22)
        D.paste_gradient_rounded(img, (mid, ty, x1, ty + 44), "#7DD3C8", MINT, 22)
        sf = D.font(FONT, "black", 28)
        t1, t2 = f"{share * 100:.0f}%", f"{(1 - share) * 100:.0f}%"
        if mid - x0 > sf.getlength(t1) + 44:
            d.text((x0 + 22, ty + 6), t1, font=sf, fill="white")
        else:
            d.text((x0 + 4, ty - 40), t1, font=sf, fill=RED)
        if x1 - mid > sf.getlength(t2) + 44:
            d.text((x1 - 22 - sf.getlength(t2), ty + 6), t2, font=sf, fill="white")
        else:
            d.text((x1 - 4 - sf.getlength(t2), ty - 40), t2, font=sf, fill="#0F9F8F")
        lo = min(vals) or 1
        ratio = max(vals) / lo
        if e > 0.6:
            rt = spec.get("ratio_text") or f"약 {ratio:.1f}배 차이"
            bf = D.font(FONT, "black", 50)
            w = bf.getlength(rt) + 70
            D.paste_gradient_rounded(img, (D.W / 2 - w / 2, y0 + 10, D.W / 2 + w / 2, y0 + 100), RED, MINT, 45)
            D.center_text(d, D.W / 2, y0 + 22, rt, bf, "white")



# ---------- 1:1 스탯 대결 (좁은 범위: 사람 vs 사람, 브랜드 vs 브랜드, 도시 vs 도시) ----------
def _row_vals(r: dict) -> list[float]:
    out = []
    for v in (r.get("values") or [0, 0])[:2]:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            out.append(0.0)
    return (out + [0.0, 0.0])[:2]


def matchup_winner(r: dict) -> int:
    """행의 승자 0/1, 동점 -1. lower_better면 작은 쪽이 이김."""
    a, b = _row_vals(r)
    if a == b:
        return -1
    return int((a > b) == bool(r.get("lower_better")))


def matchup_score(spec: dict, upto: int | None = None) -> tuple[int, int]:
    rows = list(spec.get("rows") or [])[: upto if upto is not None else None]
    w = [matchup_winner(r) for r in rows if not r.get("no_score")]
    return w.count(0), w.count(1)


def _fmt_row(v: float, r: dict, like) -> str:
    dec = r.get("decimals")
    if dec is None:
        dec = len(str(like).split(".")[1]) if "." in str(like) else 0
    return f"{v:,.{int(dec)}f}{r.get('unit', '')}"


def _matchup(img, d, spec, box, shown: int, p: float) -> None:
    """위: 두 주인공(아이콘·이름) + 가운데 스코어. 아래: 지표 행이 하나씩 열리며 이긴 쪽으로 막대가 뻗는다."""
    sides = (list(spec.get("sides") or []) + [{}, {}])[:2]
    rows = list(spec.get("rows") or [])[:7]
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    cols = [RED, "#0F9F8F"]
    grads = [(SKY, RED), (MINT, "#0F9F8F")]
    # 주인공
    hr = 74
    hy = y0 + hr + 6
    nf = D.font(FONT, "black", 46)
    for i, s in enumerate(sides):
        sx = x0 + 130 if i == 0 else x1 - 130
        if not _icon(img, d, s, sx, hy, hr, ring=cols[i], idx=i):
            d.ellipse((sx - hr, hy - hr, sx + hr, hy + hr), fill=cols[i])
            ch = str(s.get("label", "?"))[:1] or "?"
            D.center_text(d, sx, hy - hr * 0.64, ch, D.font(FONT, "black", hr), "white")
        lab = str(s.get("label", ""))
        ff = nf
        while ff.getlength(lab) > 300 and ff.size > 24:
            ff = D.font(FONT, "black", ff.size - 2)
        D.center_text(d, sx, hy + hr + 14, lab, ff, INK)
        if s.get("sub"):
            D.center_text(d, sx, hy + hr + 20 + ff.size, str(s["sub"]), D.font(FONT, "bold", 26), SUB)
    total = len(rows)
    a, b = matchup_score(spec, upto=shown if shown < total else total)
    if shown >= total and total:
        sf = D.font(FONT, "black", 92)
        txt = f"{a} : {b}"
        w = sf.getlength(txt)
        # 이긴 쪽 숫자만 색
        lx = cx - w / 2
        for k, part in enumerate([str(a), " : ", str(b)]):
            col = INK if k == 1 else (cols[0] if k == 0 and a > b else cols[1] if k == 2 and b > a else "#9AA3B0")
            d.text((lx, hy - sf.size * 0.66), part, font=sf, fill=col)
            lx += sf.getlength(part)
        D.center_text(d, cx, hy + 52, "SCORE", D.font(FONT, "black", 26), SUB)
    else:
        vs = D.font(FONT, "black", 50)
        d.ellipse((cx - 56, hy - 56, cx + 56, hy + 56), fill=NAVY)
        D.center_text(d, cx, hy - vs.size * 0.66, "VS", vs, "white")
    # 지표 행
    top = hy + hr + 110
    rh = min(124, (y1 - top) / max(1, total))
    half = (x1 - x0) / 2
    pill_w = 210
    bar_max = half - pill_w / 2 - 20
    vf = D.font(FONT, "black", int(min(44, rh * 0.38)))
    lf = D.font(FONT, "black", int(min(30, rh * 0.26)))
    for i, r in enumerate(rows):
        y = top + i * rh
        my = y + rh / 2
        vals = _row_vals(r)
        on = i < shown
        q = (p if i == shown - 1 else 1.0) if on else 0.0
        e = _ease(q)
        win = matchup_winner(r)
        bh = rh * 0.62
        # 배경 트랙
        d.rounded_rectangle((x0, my - bh / 2, x1, my + bh / 2), radius=int(bh / 2), fill="#EEF1F5")
        vmax = max(vals) or 1
        for k in (0, 1):
            if not on:
                continue
            frac = vals[k] / vmax if not r.get("lower_better") else (min(vals) or 1) / (vals[k] or 1)
            w = max(bh, bar_max * max(0.12, frac) * e)
            if k == 0:
                bx = (cx - pill_w / 2 - w, my - bh / 2, cx - pill_w / 2 + bh, my + bh / 2)
            else:
                bx = (cx + pill_w / 2 - bh, my - bh / 2, cx + pill_w / 2 + w, my + bh / 2)
            if win == k:
                D.paste_gradient_rounded(img, bx, *(grads[k] if k == 1 else grads[k][::-1]), int(bh / 2))
            else:
                d.rounded_rectangle(bx, radius=int(bh / 2), fill=BAR if win != -1 else "#C7D2E0")
            vt = _fmt_row(vals[k] * (e if not r.get("lower_better") else 1), r, (r.get("values") or [0, 0])[k])
            fc = "white" if win == k else NAVY
            if k == 0:
                d.text((x0 + 26, my - vf.size * 0.62), vt, font=vf, fill=fc if w > vf.getlength(vt) + 60 else NAVY)
            else:
                d.text((x1 - 26 - vf.getlength(vt), my - vf.size * 0.62), vt, font=vf, fill=fc if w > vf.getlength(vt) + 60 else NAVY)
        # 가운데 지표 이름
        d.rounded_rectangle((cx - pill_w / 2, my - bh / 2 - 4, cx + pill_w / 2, my + bh / 2 + 4), radius=int(bh / 2), fill=NAVY if on else "#C3C9D3")
        lab = str(r.get("label", ""))
        ff = lf
        while ff.getlength(lab) > pill_w - 24 and ff.size > 18:
            ff = D.font(FONT, "black", ff.size - 2)
        D.center_text(d, cx, my - ff.size * 0.64, lab, ff, "white")


def _person(d, x, y, s, col) -> None:
    hr = s * 0.2
    d.ellipse((x - hr, y, x + hr, y + hr * 2), fill=col)
    d.rounded_rectangle((x - s * 0.34, y + hr * 2 + s * 0.05, x + s * 0.34, y + s * 0.95), radius=int(s * 0.26), fill=col)


def _picto(img, d, spec, box, shown: int, p: float) -> None:
    """사람 아이콘: '100명 중 N명'이 하나씩 색칠된다."""
    items = list(spec.get("items") or [])[:4]
    total = int(spec.get("total") or 100)
    total = 10 if total <= 10 else 100
    x0, y0, x1, y1 = box
    leg_h = 70 * len(items) + 20
    room = y1 - y0 - leg_h - 20
    grids = [(5, 2), (10, 1)] if total == 10 else [(10, 10), (20, 5)]
    ncol, nrow = max(grids, key=lambda g: min((x1 - x0) / g[0], room / g[1] / 1.15))
    chh = min((x1 - x0) / ncol * 1.25, room / nrow)
    cw = min((x1 - x0) / ncol, chh * 1.05)
    cell = min(cw, chh)
    gx = D.W / 2 - cw * ncol / 2
    counts = [round(_num(it)) for it in items]
    owner = []
    for i, c in enumerate(counts):
        owner += [i] * c
    lit = 0
    for i in range(min(shown, len(items))):
        lit += counts[i] if i < shown - 1 else round(counts[i] * _ease(p))
    for k in range(total):
        r, c = divmod(k, ncol)
        col = PALETTE[owner[k] % len(PALETTE)] if k < lit and k < len(owner) else "#DCE2EA"
        _person(d, gx + cw * c + cw / 2, y0 + chh * r + (chh - cell * 0.9) / 2, cell * 0.9, col)
    ly = y0 + chh * nrow + 30
    lf = D.font(FONT, "black", 40)
    unit = spec.get("unit", "명")
    for i, it in enumerate(items):
        on = i < shown
        yy = ly + i * 70
        col = PALETTE[i % len(PALETTE)] if on else "#E2E6EC"
        d.rounded_rectangle((x0 + 40, yy + 8, x0 + 82, yy + 50), radius=12, fill=col)
        d.text((x0 + 100, yy + 2), str(it.get("label", "")), font=lf, fill=INK if on else "#B8C0CC")
        q = p if i == shown - 1 else 1.0
        vt = f"{total}{unit} 중 " + (_fmt(_count(_num(it), q), unit, like=it.get("value")) if on else "?")
        d.text((x1 - 40 - lf.getlength(vt), yy + 2), vt, font=lf, fill=col if on and i == 0 else (NAVY if on else "#B8C0CC"))


# ---------- 참여 요소: 맞혀보기 + 진행 막대 ----------
GUESS_SEC, ANSWER_SEC = 3.0, 1.2


def render_guess(spec: dict, handle: str, logo: str = "", t: float = 0.0, reveal: bool = False) -> Image.Image:
    g = spec.get("guess") or {}
    img = _paper()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, logo)
    pf = D.font(FONT, "black", 40)
    tag = "정답 공개" if reveal else "먼저 맞혀보기"
    w = pf.getlength(tag) + 80
    D.paste_gradient_rounded(img, (D.W / 2 - w / 2, 150, D.W / 2 + w / 2, 222), RED, MINT, 36)
    D.center_text(d, D.W / 2, 161, tag, pf, "white")
    qf = D.font(FONT, "black", 68)
    lines = D.wrap(str(g.get("q", "")), qf, D.W - 2 * M - 40)
    while len(lines) > 2 and qf.size > 44:
        qf = D.font(FONT, "black", qf.size - 4)
        lines = D.wrap(str(g.get("q", "")), qf, D.W - 2 * M - 40)
    y = 270
    for ln in lines[:3]:
        D.center_text(d, D.W / 2, y, ln, qf, INK)
        y += qf.size * 1.25
    choices = list(g.get("choices") or [])[:4]
    ans = int(g.get("answer", 0) or 0)
    cy = max(y + 50, 500)
    ch = 124
    cf = D.font(FONT, "black", 52)
    for i, c in enumerate(choices):
        bx = (M + 40, cy + i * (ch + 22), D.W - M - 40, cy + i * (ch + 22) + ch)
        right = reveal and i == ans
        if right:
            D.paste_gradient_rounded(img, bx, RED, MINT, 36)
        else:
            d.rounded_rectangle(bx, radius=36, fill="white" if not reveal else "#F1F4F8", outline=LINE, width=3)
        letter = "ABCD"[i]
        d.ellipse((bx[0] + 28, bx[1] + ch / 2 - 36, bx[0] + 100, bx[1] + ch / 2 + 36), fill="white" if right else SOFT)
        lf = D.font(FONT, "black", 40)
        D.center_text(d, bx[0] + 64, bx[1] + ch / 2 - 26, letter, lf, RED)
        d.text((bx[0] + 128, bx[1] + ch / 2 - cf.size * 0.62), str(c), font=cf,
               fill="white" if right else ("#B8C0CC" if reveal else INK))
        if right:
            mx, my = bx[2] - 80, bx[1] + ch / 2
            d.line([(mx - 28, my), (mx - 8, my + 22), (mx + 30, my - 24)], fill="white", width=12, joint="curve")
    if not reveal:
        # 3·2·1 카운트다운 링
        rx, ry, r = D.W / 2, 1100, 80
        left = 1 - t
        d.ellipse((rx - r, ry - r, rx + r, ry + r), outline="#E2E8F0", width=16)
        if left > 0:
            seg = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(seg).arc((rx - r, ry - r, rx + r, ry + r), -90, -90 + 360 * left, fill=(*D.rgb(SKY), 255), width=16)
            img.paste(seg, (0, 0), seg)
        num = str(max(1, math.ceil(left * GUESS_SEC - 1e-6)))
        nf = D.font(FONT, "black", 84)
        D.center_text(d, rx, ry - nf.size * 0.68, num, nf, NAVY)
    _footer(d, spec, handle)
    return img


def _progress(img: Image.Image, frac: float) -> Image.Image:
    img = img.copy()
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, D.W, 10), fill="#E3EBF5")
    w = int(D.W * max(0.0, min(1.0, frac)))
    if w > 2:
        img.paste(D.hgradient((w, 10), SKY, MINT), (0, 0))
    return img


@lru_cache(maxsize=1)
def _paper_full() -> Image.Image:
    """9:16 배경: 흰색 → 아주 옅은 하늘색 + 바닥 물결 (프로필 무드)."""
    img = D.vgradient((D.W, D.H), "#FFFFFF", "#EAF5FF").convert("RGBA")
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(layer)
    for k, (col, a, amp, ph) in enumerate([(SKY, 40, 26, 0.0), (MINT, 46, 22, 1.7)]):
        pts = [(x, D.H - 60 + k * 18 + amp * math.sin(x / 160 + ph)) for x in range(0, D.W + 20, 20)]
        dd.polygon(pts + [(D.W, D.H), (0, D.H)], fill=(*D.rgb(col), a))
    img.alpha_composite(layer)
    return img.convert("RGB")


def _paper(height: int = D.CANVAS_H) -> Image.Image:
    """4:5 캔버스 배경 (9:16 배경에서 캔버스 자리만 잘라 씀 → 릴스에 붙여도 이음새 없음)."""
    return D.canvas_from(_paper_full()).copy()


def reel(canvas: Image.Image) -> Image.Image:
    return D.to_reel(canvas, _paper_full())


def _header(img, d, spec, logo) -> None:
    """머리줄: 로고 + factual. + 분야."""
    lg = D.logo_circle(logo, 64)
    x = M
    if lg:
        img.paste(lg, (M, 46), lg)
        x = M + 80
    wf = D.font(FONT, "black", 34)
    d.text((x, 58), "factual", font=wf, fill=NAVY)
    d.text((x + wf.getlength("factual"), 58), ".", font=wf, fill=RED)
    cat = str(spec.get("category", ""))
    if cat:
        cf = D.font(FONT, "bold", 26)
        w = cf.getlength(cat) + 40
        d.rounded_rectangle((D.W - M - w, 52, D.W - M, 100), radius=24, fill=NAVY)
        d.text((D.W - M - w + 20, 60), cat, font=cf, fill="white")


def steps_of(spec: dict) -> int:
    kind = spec.get("type", "table")
    if kind == "tier":
        return len([t for t in spec.get("tiers") or [] if t.get("items")])
    if kind == "versus":
        return min(2, len(spec.get("items") or []))
    if kind == "tree":
        return len([n for n in spec.get("nodes") or [] if n.get("label")][:14])
    if kind == "matchup":
        return min(7, len(spec.get("rows") or []))
    if kind == "reveal":
        return 1 + len(((spec.get("reveal") or {}).get("lines") or [])[:4])
    return len(spec.get("items") or [])


# ---------- 지도 (17개 시도 타일 지도) ----------
SIDO = {"서울": (1, 0), "인천": (0, 0), "강원": (2, 0), "경기": (1, 1), "충북": (2, 1), "충남": (0, 2),
        "세종": (1, 2), "경북": (3, 2), "대전": (1, 3), "대구": (3, 3), "전북": (0, 4), "경남": (2, 4),
        "울산": (3, 4), "광주": (0, 5), "전남": (1, 5), "부산": (3, 5), "제주": (0, 6.3)}
_SIDO_ALIAS = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "광주광역시": "광주",
               "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원",
               "강원도": "강원", "충청북도": "충북", "충청남도": "충남", "전북특별자치도": "전북", "전라북도": "전북",
               "전라남도": "전남", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주", "제주도": "제주"}


def _sido(label: str) -> str:
    lab = str(label).strip()
    return _SIDO_ALIAS.get(lab, lab[:2] if lab[:2] in SIDO else lab)


def _map(img, d, spec, box, shown: int, p: float) -> None:
    """시도별 값: 낮은 곳부터 하나씩 색칠되고, 높을수록 진한 파랑. 1위는 테두리 + 왕관 배지."""
    vals = {_sido(it.get("label", "")): _num(it) for it in spec.get("items") or []}
    vals = {k: v for k, v in vals.items() if k in SIDO}
    if not vals:
        return _bars(img, d, spec, box, shown, p)
    order = sorted(vals, key=lambda k: vals[k])          # 공개 순서: 낮은 곳 → 높은 곳
    lo, hi = min(vals.values()), max(vals.values())
    x0, y0, x1, y1 = box
    leg_w = 150
    cs = min((x1 - x0 - leg_w - 40) / 4.3, (y1 - y0) / 7.6 / 0.72)
    rh, gap = cs * 0.72, cs * 0.08
    gx = x0 + max(10, ((x1 - x0 - leg_w) - (4 * cs + 3 * gap)) / 2)
    gy = y0 + ((y1 - y0) - (6.3 * (rh + gap) + rh)) / 2
    unit = spec.get("unit", "")
    top = order[-1]
    nf = D.font(FONT, "black", int(cs * 0.24))
    vf = D.font(FONT, "black", int(cs * 0.2))
    for name, (cx, cy) in SIDO.items():
        bx = (gx + cx * (cs + gap), gy + cy * (rh + gap), gx + cx * (cs + gap) + cs, gy + cy * (rh + gap) + rh)
        v = vals.get(name)
        idx = order.index(name) if name in vals else -1
        on = idx >= 0 and idx < shown
        q = p if idx == shown - 1 else 1.0
        if on:
            t = (v - lo) / ((hi - lo) or 1)
            col = D.mix("#FFFFFF", D.mix(SOFT, RED, 0.12 + 0.88 * t), _ease(q))
            fg = "white" if t > 0.5 and q > 0.6 else INK
        else:
            col, fg = "#EDF0F4", "#A9B2BF"
        d.rounded_rectangle(bx, radius=int(cs * 0.12), fill=col, outline="white", width=3)
        if on and vals[name] >= hi and q > 0.5:  # 공동 1위도 모두 표시
            d.rounded_rectangle((bx[0] - 5, bx[1] - 5, bx[2] + 5, bx[3] + 5), radius=int(cs * 0.14), outline=NAVY, width=6)
            bf = D.font(FONT, "black", 24)
            w = bf.getlength("1위") + 26
            D.paste_gradient_rounded(img, (bx[2] - w + 8, bx[1] - 22, bx[2] + 8, bx[1] + 14), RED, MINT, 18)
            d.text((bx[2] - w + 21, bx[1] - 20), "1위", font=bf, fill="white")
        D.center_text(d, (bx[0] + bx[2]) / 2, bx[1] + rh * 0.14, name, nf, fg)
        if on:
            D.center_text(d, (bx[0] + bx[2]) / 2, bx[1] + rh * 0.52, _fmt(_count(v, q), unit, like=v), vf, fg)
    # 범례 (높음 ↔ 낮음)
    lx, ly0, ly1 = x1 - leg_w + 40, gy + 20, gy + rh * 4
    leg = D.vgradient((28, int(ly1 - ly0)), RED, SOFT)
    img.paste(leg, (int(lx), int(ly0)))
    lf = D.font(FONT, "bold", 24)
    d.text((lx + 40, ly0 - 4), _fmt(hi, unit, like=hi), font=lf, fill=NAVY)
    d.text((lx + 40, ly1 - 24), _fmt(lo, unit, like=lo), font=lf, fill=SUB)
    d.text((lx - 4, ly0 - 40), "높음", font=lf, fill=NAVY)
    d.text((lx - 4, ly1 + 10), "낮음", font=lf, fill=SUB)


# ---------- 구조도 (지배구조·관계도) ----------
def _tree_levels(nodes: list[dict]) -> list[list[dict]]:
    ids = {str(n.get("id")): n for n in nodes}
    depth: dict[str, int] = {}

    def dep(n, seen=()):
        k = str(n.get("id"))
        if k in depth:
            return depth[k]
        par = ids.get(str(n.get("parent", "")))
        depth[k] = 0 if par is None or k in seen else dep(par, seen + (k,)) + 1
        return depth[k]

    for n in nodes:
        dep(n)
    levels: list[list[dict]] = []
    for n in nodes:
        d = min(depth[str(n.get("id"))], 3)
        while len(levels) <= d:
            levels.append([])
        levels[d].append(n)
    return levels


def _tree(img, d, spec, box, shown: int, p: float) -> None:
    """구조도: 맨 위(정점) → 아래로 노드가 하나씩 나타나고 연결선이 그려진다. 선 위에 지분율·관계."""
    nodes = [n for n in (spec.get("nodes") or []) if n.get("label")][:14]
    if not nodes:
        return _bars(img, d, spec, box, shown, p)
    order = [str(n.get("id")) for n in nodes]
    levels = _tree_levels(nodes)
    x0, y0, x1, y1 = box
    L = len(levels)
    row_h = (y1 - y0) / max(1, L)
    bh = min(150, row_h * 0.52)
    pos: dict[str, tuple[float, float, float]] = {}
    for li, lv in enumerate(levels):
        # 부모 위치 순으로 정렬해서 선이 꼬이지 않게
        lv.sort(key=lambda n: pos.get(str(n.get("parent", "")), (0, 0, 0))[0])
        k = len(lv)
        gap = 18
        bw = min(330, (x1 - x0 - gap * (k - 1)) / k)
        tot = bw * k + gap * (k - 1)
        sx = x0 + (x1 - x0 - tot) / 2
        cy = y0 + row_h * li + (row_h - bh) / 2
        for i, n in enumerate(lv):
            pos[str(n.get("id"))] = (sx + i * (bw + gap) + bw / 2, cy, bw)
    ef = D.font(FONT, "black", int(min(32, bh * 0.26)))
    # 연결선 먼저
    for n in nodes:
        k, par = str(n.get("id")), str(n.get("parent", ""))
        if par not in pos or k not in pos:
            continue
        idx = order.index(k)
        if idx >= shown:
            continue
        q = _ease(p) if idx == shown - 1 else 1.0
        (px, py, _), (cx, cy, _) = pos[par], pos[k]
        a, mid_y, b = (px, py + bh), py + bh + (cy - py - bh) / 2, (cx, cy)
        pts = [a, (px, mid_y), (cx, mid_y), b]
        seg = [(pts[0][0], pts[0][1])]
        total_len = sum(abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]) for i in range(3))
        left = total_len * q
        for i in range(3):
            (ax, ay), (bx2, by2) = pts[i], pts[i + 1]
            ln = abs(bx2 - ax) + abs(by2 - ay)
            if left <= 0:
                break
            f = min(1.0, left / ln) if ln else 1.0
            seg.append((ax + (bx2 - ax) * f, ay + (by2 - ay) * f))
            left -= ln
        d.line(seg, fill=D.mix(SKY, NAVY, 0.25), width=6, joint="curve")
        edge = str(n.get("edge", "")).strip()
        if edge and q > 0.85:
            w = ef.getlength(edge) + 26
            ex, ey = cx, mid_y + (cy - mid_y) / 2
            d.rounded_rectangle((ex - w / 2, ey - ef.size * 0.75, ex + w / 2, ey + ef.size * 0.75), radius=14, fill="white",
                                outline=SKY, width=3)
            D.center_text(d, ex, ey - ef.size * 0.64, edge, ef, RED)
    # 노드
    hl = {str(x) for x in (spec.get("highlight_ids") or [])}
    for n in nodes:
        k = str(n.get("id"))
        idx = order.index(k)
        cx, cy, bw = pos[k]
        bx = (cx - bw / 2, cy, cx + bw / 2, cy + bh)
        if idx >= shown:
            d.rounded_rectangle(bx, radius=24, outline="#DCE2EA", width=3, fill="#F4F6F9")
            qf = D.font(FONT, "black", int(bh * 0.34))
            D.center_text(d, cx, cy + bh / 2 - qf.size * 0.64, "?", qf, "#C3C9D3")
            continue
        q = _ease(p) if idx == shown - 1 else 1.0
        top = levels[0] and k == str(levels[0][0].get("id"))
        if top or k in hl:
            D.shadow(img, bx, radius=24, alpha=int(40 * q))
            D.paste_gradient_rounded(img, bx, RED, MINT, 24)
            fg, sfg = "white", "#E8F4FF"
        else:
            D.shadow(img, bx, radius=24, alpha=int(25 * q))
            d.rounded_rectangle(bx, radius=24, fill=D.mix(PAPER, "#FFFFFF", q), outline=D.mix("#FFFFFF", SKY, q), width=4)
            fg, sfg = INK, SUB
        lab, sub = str(n.get("label", "")), str(n.get("sub", ""))
        if _has_icons([n]):
            ir = min(bh * 0.32, bw * 0.16)
            _icon(img, d, n, bx[0] + 14 + ir, cy + bh / 2, ir, idx=idx)
            cx = cx + ir + 4
            bw = bw - 2 * ir - 16
        lf = D.font(FONT, "black", int(min(46, bh * 0.34)))
        while lf.getlength(lab) > bw - 24 and lf.size > 18:
            lf = D.font(FONT, "black", lf.size - 2)
        sf = D.font(FONT, "bold", int(min(28, bh * 0.2)))
        while sub and sf.getlength(sub) > bw - 20 and sf.size > 14:
            sf = D.font(FONT, "bold", sf.size - 2)
        if sub:
            D.center_text(d, cx, cy + bh / 2 - lf.size * 0.95, lab, lf, fg)
            D.center_text(d, cx, cy + bh / 2 + 6, sub, sf, sfg)
        else:
            D.center_text(d, cx, cy + bh / 2 - lf.size * 0.64, lab, lf, fg)


# ---------- 이야기 장면 (상식 깨기 · 2막 해설 · 체감 환산 · 한 줄 정리) ----------
def _tag(img, d, text: str, y: int = 160) -> None:
    pf = D.font(FONT, "black", 40)
    w = pf.getlength(text) + 80
    D.paste_gradient_rounded(img, (D.W / 2 - w / 2, y, D.W / 2 + w / 2, y + 72), RED, MINT, 36)
    D.center_text(d, D.W / 2, y + 11, text, pf, "white")


def _lines_block(img, d, lines: list[str], y: float, max_size: int = 96, alpha: float = 1.0) -> float:
    lines = [ln for ln in lines if ln]
    if not lines:
        return y
    hf = _headline_font(lines, max_size, D.W - 2 * M - 40)
    for ln in lines:
        _rich(d, D.W / 2, y, ln, hf, color=D.mix("#FFFFFF", INK, alpha), accent=D.mix("#FFFFFF", RED, alpha))
        y += hf.size * 1.22
    return y


def render_myth(spec: dict, handle: str, logo: str = "", t: float = 1.0) -> Image.Image:
    """상식 깨기: '다들 이렇게 알고 있죠' → 잠시 뒤 '사실은?' 도장."""
    m = spec.get("myth") or {}
    img = _paper()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, logo)
    _tag(img, d, str(m.get("label") or "흔히 이렇게 알고 있죠"))
    lines = str(m.get("belief", "")).split("\n")
    y = _lines_block(img, d, lines, 420, 96, alpha=min(1.0, t * 3))
    if t > 0.45:
        q = _ease((t - 0.45) / 0.3)
        f = D.font(FONT, "black", int(70 + 30 * (1 - q)))
        txt = str(m.get("twist") or "과연 그럴까요?")
        w = f.getlength(txt) + 90
        cy = y + 140
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        ld.rounded_rectangle((D.W / 2 - w / 2, cy - 20, D.W / 2 + w / 2, cy + f.size + 30), radius=24,
                             outline=(*D.rgb(RED), int(255 * q)), width=8)
        ld.text((D.W / 2 - f.getlength(txt) / 2, cy), txt, font=f, fill=(*D.rgb(RED), int(255 * q)))
        layer = layer.rotate(-4, center=(D.W / 2, cy + 40), resample=Image.Resampling.BICUBIC)
        img.paste(layer, (0, 0), layer)
    _footer(d, spec, handle)
    return img


def act2_steps(spec: dict) -> int:
    a = spec.get("act2") or {}
    if a.get("chart"):
        return max(1, steps_of(a["chart"]))
    return max(1, len(a.get("points") or []))


def render_act2(spec: dict, handle: str, logo: str = "", shown: int | None = None, p: float = 1.0) -> Image.Image:
    """2막: '왜 그럴까 / 세부 내역' — 두 번째 차트 또는 큰 숫자 카드 2~3개."""
    a = spec.get("act2") or {}
    img = _paper()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, logo)
    _tag(img, d, str(a.get("tag") or "더 들여다보면"), y=140)
    y = _lines_block(img, d, str(a.get("title", "")).split("\n"), 250, 70)
    total = act2_steps(spec)
    shown = total if shown is None else shown
    bottom = D.CANVAS_H - 260
    if a.get("chart"):
        ch = dict(a["chart"])
        if ch.get("subtitle"):
            sf = D.font(FONT, "bold", 34)
            D.center_text(d, D.W / 2, y, str(ch["subtitle"]), sf, "#30353D")
            y += 50
        _DEC[0] = ch.get("decimals")
        CHARTS.get(ch.get("type", "bars"), _bars)(img, d, ch, (M + 20, y + 20, D.W - 120, bottom), shown, p)
        _DEC[0] = spec.get("decimals")
    else:
        pts = list(a.get("points") or [])[:3]
        n = max(1, len(pts))
        gap = 22
        ch = min(230, (bottom - y - 20 - gap * (n - 1)) / n)
        for i, pt in enumerate(pts):
            if i >= shown:
                break
            q = _ease(p) if i == shown - 1 else 1.0
            top = y + 20 + i * (ch + gap) + (1 - q) * 40
            bx = (M + 30, top, D.W - 120, top + ch)
            D.shadow(img, bx, radius=28, alpha=int(30 * q))
            d.rounded_rectangle(bx, radius=28, fill=D.mix(PAPER, "#FFFFFF", q), outline=LINE, width=2)
            d.rounded_rectangle((bx[0], bx[1], bx[0] + 14, bx[3]), radius=7, fill=PALETTE[i % len(PALETTE)])
            bf = D.font(FONT, "black", int(min(84, ch * 0.42)))
            big = str(pt.get("big", ""))
            while bf.getlength(big) > 330 and bf.size > 36:
                bf = D.font(FONT, "black", bf.size - 4)
            d.text((bx[0] + 44, (bx[1] + bx[3]) / 2 - bf.size * 0.64), big, font=bf, fill=RED)
            tf = D.font(FONT, "bold", int(min(38, ch * 0.2)))
            tx = bx[0] + 44 + max(330, bf.getlength(big)) + 30
            tl = D.wrap(str(pt.get("text", "")), tf, bx[2] - tx - 24)[:3]
            D.text_block(d, (tx, (bx[1] + bx[3]) / 2 - len(tl) * tf.size * 0.68), tl, tf, INK, spacing=1.3)
    _footer(d, spec, handle)
    return img


def render_scale(spec: dict, handle: str, logo: str = "", t: float = 1.0) -> Image.Image:
    """체감 환산: 큰 숫자를 내 생활 단위로 (예: 지하철 한 칸 160명 중 32명)."""
    sc = spec.get("scale") or {}
    img = _paper()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, logo)
    _tag(img, d, str(sc.get("tag") or "내 생활로 바꾸면"))
    y = _lines_block(img, d, str(sc.get("lead", "")).split("\n"), 380, 72)
    big = str(sc.get("big", ""))
    if big:
        q = _ease(min(1.0, t * 2))
        bf = D.font(FONT, "black", int(240 * (0.7 + 0.3 * q)))
        while bf.getlength(big) > D.W - 2 * M and bf.size > 90:
            bf = D.font(FONT, "black", bf.size - 10)
        tmp = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((D.W / 2 - bf.getlength(big) / 2, y + 30), big, font=bf, fill=(*D.rgb(RED), int(255 * q)))
        img.paste(tmp, (0, 0), tmp)
        y += 30 + bf.size * 1.15
    if t > 0.4:
        sf = D.font(FONT, "bold", 44)
        for ln in str(sc.get("sub", "")).split("\n")[:3]:
            _rich(d, D.W / 2, y, ln, sf, color="#30353D")
            y += 62
    _footer(d, spec, handle)
    return img


def render_takeaway(spec: dict, handle: str, logo: str = "") -> Image.Image:
    img = _paper()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, logo)
    _tag(img, d, "한 줄 정리", y=380)
    _lines_block(img, d, str(spec.get("takeaway", "")).split("\n"), 520, 92)
    sf = D.font(FONT, "bold", 30)
    src = str(spec.get("source", "")).strip()
    if src:
        lines = D.wrap("출처 · " + src, sf, D.W - 2 * M - 120)[:2]
        yy = 880
        for ln in lines:
            D.center_text(d, D.W / 2, yy, ln, sf, SUB)
            yy += 44
    _footer(d, spec, handle)
    return img


def _reveal(img, d, spec, box, shown: int, p: float) -> None:
    """정체 공개 (차트 없는 '이건 뭘까? / 잘못 알고 있던 것'): 큰 정답 → 설명 줄이 하나씩.
    spec["reveal"] = {"tag": "정체는", "big": "마이크", "lines": ["...", "..."]}"""
    r = spec.get("reveal") or {}
    lines = [str(x) for x in (r.get("lines") or [])][:4]
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    y = y0 + 10
    photo = spec.get("reveal_photo_path") or spec.get("cover_photo_path")
    if _ok(photo):
        ph = int(min(300, (y1 - y0) * 0.32))
        im = _photo_fit(photo, int(x1 - x0), ph)
        if im is not None:
            m = Image.new("L", im.size, 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=28, fill=255)
            img.paste(im, (int(x0), int(y)), m)
            y += ph + 24
    if shown >= 1:
        q = _ease(p) if shown == 1 else 1.0
        tag = str(r.get("tag") or "정답은")
        tf = D.font(FONT, "black", 38)
        D.center_text(d, cx, y, tag, tf, SUB)
        y += 56
        big = str(r.get("big", ""))
        bf = D.font(FONT, "black", 104)
        while bf.getlength(big) > (x1 - x0) - 120 and bf.size > 48:
            bf = D.font(FONT, "black", bf.size - 4)
        w = bf.getlength(big) + 90
        h = bf.size * 1.45
        s_ = 0.85 + 0.15 * q
        bw, bh = w * s_, h * s_
        D.paste_gradient_rounded(img, (cx - bw / 2, y, cx + bw / 2, y + bh), RED, MINT, int(bh / 2))
        f2 = D.font(FONT, "black", max(20, int(bf.size * s_)))
        D.center_text(d, cx, y + bh / 2 - f2.size * 0.64, big, f2, "white")
        y += h + 34
    else:
        qf = D.font(FONT, "black", 160)
        D.center_text(d, cx, y + 40, "?", qf, "#DCE2EA")
        return
    n = max(1, len(lines))
    gap = 18
    rh = min(150, (y1 - y - gap * (n - 1)) / n)
    lf = D.font(FONT, "bold", 40)
    for i, ln in enumerate(lines):
        k = i + 2   # 1단계는 정답
        if shown < k:
            break
        q = _ease(p) if shown == k else 1.0
        top = y + i * (rh + gap) + (1 - q) * 30
        bx = (x0 + 10, top, x1 - 10, top + rh)
        d.rounded_rectangle(bx, radius=24, fill=D.mix(PAPER, "#FFFFFF", q), outline=LINE, width=2)
        nf = D.font(FONT, "black", 44)
        d.ellipse((bx[0] + 26, (bx[1] + bx[3]) / 2 - 32, bx[0] + 90, (bx[1] + bx[3]) / 2 + 32), fill=PALETTE[i % len(PALETTE)])
        D.center_text(d, bx[0] + 58, (bx[1] + bx[3]) / 2 - nf.size * 0.62, str(i + 1), nf, "white")
        tl = D.wrap(ln.replace("*", ""), lf, bx[2] - bx[0] - 150)[:2]
        ty = (bx[1] + bx[3]) / 2 - len(tl) * lf.size * 0.66
        for t in tl:
            _rich(d, bx[0] + 120 + _rich_width(t, lf) / 2, ty, t, lf)
            ty += lf.size * 1.3


CHARTS = {"table": _table, "tier": _tier, "bars": _bars, "column": _column, "line": _line,
          "donut": _donut, "versus": _versus, "picto": _picto, "map": _map, "tree": _tree,
          "matchup": _matchup, "reveal": _reveal}


FEED_H = D.CANVAS_H   # 모든 화면은 4:5 캔버스 (피드 게시물 그대로, 릴스는 세이프존 안에 붙임)


def _kicker(img: Image.Image, cx: float, y: float, text: str, size: int = 46) -> float:
    """표지 헤드라인 위 스티커 (예: '의외 주의'). 살짝 기울인 남색 알약 + 흰 글씨. 그린 높이를 돌려준다."""
    text = str(text or "").strip()
    if not text:
        return 0
    kf = D.font(FONT, "black", size)
    w, h = int(kf.getlength(text) + size * 1.4), int(size * 1.7)
    tag = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    td = ImageDraw.Draw(tag)
    td.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=NAVY)
    td.text((size * 0.7, h / 2 - size * 0.62), text, font=kf, fill="white")
    tag = tag.rotate(3, expand=True, resample=Image.BICUBIC)
    img.paste(tag, (int(cx - tag.width / 2), int(y)), tag)
    return tag.height


def _cover_sub(img, d, spec: dict, y: float, size: int = 46) -> float:
    """표지 티저 한 줄(cover_sub, 오답을 지우거나 궁금증을 키우는 말) + 작은 기준·단위. 다음 y를 돌려준다."""
    teaser = str(spec.get("cover_sub") or "").strip()
    if teaser:
        tf = D.font(FONT, "black", size)
        while _rich_width(teaser, tf) > D.W - 2 * M and tf.size > 30:
            tf = D.font(FONT, "black", tf.size - 2)
        _rich(d, D.W / 2, y + 30, teaser, tf, color="#30353D")
        y += 30 + tf.size * 1.2
        if spec.get("subtitle"):
            sf = D.font(FONT, "bold", 32)
            D.center_text(d, D.W / 2, y + 12, str(spec["subtitle"]), sf, SUB)
            y += 12 + 32
        return y
    if spec.get("subtitle"):
        sf = D.font(FONT, "bold", 44)
        D.center_text(d, D.W / 2, y + 40, str(spec["subtitle"]), sf, "#30353D")
        y += 40 + 44
    return y


def render(spec: dict, handle: str, logo: str = "", shown: int | None = None, p: float = 1.0,
           hook_only: bool = False, height: int = D.CANVAS_H, curiosity: bool = False) -> Image.Image:
    """height=1920 릴스(9:16), height=1350 피드 게시물(4:5, 자르기 없이 올라가는 크기)."""
    img = _paper(height)
    feed = True
    d = ImageDraw.Draw(img)
    _DEC[0] = spec.get("decimals")
    total = steps_of(spec)
    shown = total if shown is None else shown
    _header(img, d, spec, logo)
    # 헤드라인
    lines = str(spec.get("hook") or spec.get("title", "")).split("\n")
    if hook_only and has_cover_photo(spec):
        _photo_cover(img, d, spec, 118, 720)
        _header(img, d, spec, logo)   # 사진 위로 머리줄 다시
        hf = _headline_font(lines, 104, D.W - 2 * M)
        lh = hf.size * 1.14
        y = 726
        _kicker(img, D.W / 2, 640, spec.get("kicker", ""), 42)
        mask = mask_words(spec) if curiosity else None
        for ln in lines:
            _rich(d, D.W / 2, y, ln, hf, mask=mask, img=img)
            y += lh
        if spec.get("cover_sub"):
            y = _cover_sub(img, d, spec, y - 12, 42)
        elif spec.get("subtitle"):
            sf = D.font(FONT, "bold", 40)
            D.center_text(d, D.W / 2, y + 18, str(spec["subtitle"]), sf, "#30353D")
            y += 18 + 40
        kind = spec.get("cta") or {"versus": "대결 공개", "matchup": "1:1 대결 공개"}.get(spec.get("type", ""), "데이터 공개")
        pf = D.font(FONT, "black", 40)
        w = pf.getlength(kind) + 86
        y = min(y, height - 270)
        D.paste_gradient_rounded(img, (D.W / 2 - w / 2, y + 34, D.W / 2 + w / 2, y + 106), RED, MINT, 36)
        d.polygon([(D.W / 2 - w / 2 + 32, y + 54), (D.W / 2 - w / 2 + 32, y + 86), (D.W / 2 - w / 2 + 58, y + 70)], fill="white")
        d.text((D.W / 2 - w / 2 + 70, y + 46), kind, font=pf, fill="white")
        _footer(d, spec, handle, height)
        return img
    if hook_only:
        hf = _headline_font(lines, 132, D.W - 2 * M)
        lh = hf.size * 1.18
        y = (height - lh * len(lines)) / 2 - 140
        mask = mask_words(spec) if curiosity else None
        for ln in lines:
            _rich(d, D.W / 2, y, ln, hf, mask=mask, img=img)
            y += lh
        top = (height - lh * len(lines)) / 2 - 140
        if spec.get("kicker"):
            _kicker(img, D.W / 2, top - 112, spec["kicker"])
        else:
            D.paste_gradient_rounded(img, (D.W / 2 - 60, top - 70, D.W / 2 + 60, top - 56), SKY, MINT, 7)
        y = _cover_sub(img, d, spec, y)
        hook_icons = [it for it in (spec.get("items") or spec.get("nodes") or spec.get("sides") or []) if _has_icons([it])][:5]
        hook_icons.sort(key=lambda it: str(it.get("label", "")))  # 순위 순서대로 보여주면 답이 드러나서 가나다순
        if hook_icons:
            r = 58
            n_ic = len(hook_icons)
            step_x = r * 2 - 14
            sx = D.W / 2 - step_x * (n_ic - 1) / 2
            for k, it in enumerate(hook_icons):
                _icon(img, d, it, sx + k * step_x, y + 70 + r, r, idx=k)
            y += 2 * r + 50
        kind = spec.get("cta") or {"tier": "티어 공개", "bars": "비교 공개", "column": "비교 공개", "line": "변화 공개",
                "donut": "비중 공개", "versus": "대결 공개", "picto": "결과 공개", "map": "지도 공개", "tree": "구조 공개",
                "matchup": "1:1 대결 공개", "reveal": "정답 공개"}.get(spec.get("type", ""), f"TOP {steps_of(spec)} 공개")
        pf = D.font(FONT, "black", 44)
        w = pf.getlength(kind) + 90
        D.paste_gradient_rounded(img, (D.W / 2 - w / 2, y + 70, D.W / 2 + w / 2, y + 150), RED, MINT, 40)
        d.polygon([(D.W / 2 - w / 2 + 34, y + 92), (D.W / 2 - w / 2 + 34, y + 128), (D.W / 2 - w / 2 + 62, y + 110)], fill="white")
        d.text((D.W / 2 - w / 2 + 74, y + 84), kind, font=pf, fill="white")
        _footer(d, spec, handle, height)
        return img
    hf = _headline_font(lines, 84 if feed else 108, D.W - 2 * M)
    lh = hf.size * 1.16
    y = 128 if feed else 140
    for ln in lines:
        _rich(d, D.W / 2, y, ln, hf)
        y += lh
    if spec.get("subtitle"):
        sf = D.font(FONT, "bold", 38)
        D.center_text(d, D.W / 2, y + 12, str(spec["subtitle"]), sf, "#30353D")
        y += 12 + 38
    insight = str(spec.get("insight", "")).strip()
    bottom = height - (260 if insight else 150)
    box = (M + 20, y + 30, D.W - 120, bottom)  # 오른쪽은 릴스 좋아요·댓글 버튼 자리를 비움
    kind = spec.get("type", "table")
    if kind in ("topn", "compare", "trend", "stat"):  # 예전 형식
        kind = "bars"
    CHARTS.get(kind, _table)(img, d, spec, box, shown, p)
    if insight and shown >= total:
        ib = (M + 40, height - 236, D.W - 120, height - 150)
        d.rounded_rectangle(ib, radius=24, fill=SOFT)
        f = D.font(FONT, "black", 38)
        while _rich_width(insight, f) > ib[2] - ib[0] - 40 and f.size > 24:
            f = D.font(FONT, "black", f.size - 2)
        _rich(d, D.W / 2, (ib[1] + ib[3]) / 2 - f.size * 0.62, insight, f)
    _footer(d, spec, handle, height)
    return img


def _footer(d, spec, handle, height: int = D.CANVAS_H) -> None:
    src = str(spec.get("source", "")).strip() or "출처 확인 필요"
    ff = D.font(FONT, "regular", 24)
    lines = D.wrap("출처: " + src, ff, 700)[:2]
    if spec.get("note"):
        lines = D.wrap("※ " + str(spec["note"]), ff, 700)[:1] + lines
    credits = [c for c in spec.get("photo_credits") or [] if c]
    if credits:
        lines = lines[-2:]
        cf = D.font(FONT, "regular", 18)
        ct = D.wrap("사진: " + " · ".join(c.replace("사진: ", "", 1) for c in credits), cf, 700)[:1]
        D.text_block(d, (M, height - 148), ct, cf, "#9AA3B0", spacing=1.2)
    D.text_block(d, (M, height - 120), lines, ff, "#6B7280", spacing=1.3)
    hf = D.font(FONT, "black", 28)
    d.text((D.W - 130 - hf.getlength(handle), height - 90), handle, font=hf, fill=NAVY)  # 오른쪽 끝은 릴스 버튼 자리


class FactualConcept(SpecConcept):
    name = "factual"
    description = "한국·세계 데이터 릴스 (훅 → 맞혀보기 → 표·차트 공개, 출처 필수)"
    sample_file = "factual.json"
    web_search = True
    chunk = 1  # 한 편씩 꼼꼼히 (3막 구성 + 자체 점검) — 편당 API 1회
    REEL_VER = "5"
    SYSTEM, USER, MANUAL_USER = prompts.SYSTEM, prompts.USER, prompts.MANUAL_USER

    def post_from(self, pid: str, d: dict) -> Post:
        post = super().post_from(pid, d)
        spec = post.extra.get("spec", {})
        if self.account.options.get("photos", True):
            self.attach_photos(spec)
            credits = spec.get("photo_credits") or []
            if credits and "사진:" not in post.caption:
                post.caption = post.caption.rstrip() + "\n" + "\n".join(credits)
        self.attach_icons(spec, only_local=self.sample)
        return post

    def attach_photos(self, spec: dict) -> None:
        """비교 대상의 실사진(사람·제품·브랜드·장소)을 받는다: 표지 좌우 분할·원형 아이콘에 쓰인다.
        항목의 "photo"(없으면 "icon"이 wiki:일 때 그 이름), 표지 한 장은 spec["cover_photo"]."""
        from instagen.core.images import photos

        cache = self.account.dir / "photo_cache"
        targets: list[tuple[dict, str, str]] = []
        kind = spec.get("type")
        pair = (spec.get("sides") if kind == "matchup" else spec.get("items") if kind == "versus" else None) or []
        for it in pair[:2]:
            if isinstance(it, dict):
                ref = it.get("photo") or (it.get("icon") if str(it.get("icon", "")).startswith("wiki:") else "")
                if ref:
                    targets.append((it, "photo_path", str(ref)))
        if spec.get("cover_photo"):
            targets.append((spec, "cover_photo_path", str(spec["cover_photo"])))
        credits: list[str] = list(spec.get("photo_credits") or [])
        got = 0
        for holder, key, ref in targets:
            if _ok(holder.get(key)):
                continue
            asset = photos.fetch(ref, cache)
            if asset and asset.path:
                holder[key] = asset.path
                got += 1
                line = asset.credit_line().replace("wikipedia", "위키백과")
                if line and line not in credits:
                    credits.append(line)
        if credits:
            spec["photo_credits"] = credits
        if targets:
            self.log(f"사진 {got}/{len(targets)}장 받음" + (" (못 찾은 건 원형 아이콘·글자로 표시)" if got < len(targets) else ""))

    def attach_icons(self, spec: dict, only_local: bool = False) -> None:
        """항목·노드의 icon(flag:kr / wiki:이름) → 작은 이미지를 받아 icon_path에 적는다. 계정 폴더에 캐시."""
        from instagen.core.images import icons

        groups = [spec.get("items") or [], spec.get("nodes") or [], spec.get("sides") or [],
                  ((spec.get("act2") or {}).get("chart") or {}).get("items") or []]
        groups += [t.get("items") or [] for t in spec.get("tiers") or []]
        n = ok = 0
        for group in groups:
            for it in group:
                if isinstance(it, dict) and it.get("icon") and not it.get("icon_path"):
                    if only_local and not str(it["icon"]).startswith("flag:"):
                        continue
                    n += 1
                    path = icons.fetch(str(it["icon"]), self.account.dir / "icon_cache")
                    if path:
                        it["icon_path"] = path
                        ok += 1
        if n:
            self.log(f"아이콘 {ok}/{n}개 받음" + (" (못 찾은 건 첫 글자 원으로 표시)" if ok < n else ""))

    def prompt_vars(self, count: int, topic: str) -> dict:
        """최근 배치에서 쓴 이야기 형식 → 이번에는 다른 형식을 고르게."""
        from instagen.core.models import load_json

        seen: list[str] = []
        for b in self.account.batches()[:10]:
            try:
                seen += [p["extra"]["spec"].get("story", "") for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        for p in self.load() if self.posts_path.exists() else []:
            seen.append(p.extra.get("spec", {}).get("story", ""))
        seen = [x for x in seen if x][-4:]
        cats: list[str] = []
        for b in self.account.batches()[:10]:
            try:
                cats += [p["extra"]["spec"].get("category", "") for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        cats = list(dict.fromkeys(c for c in cats if c))[:8]
        mode = str(self.account.options.get("scope", "mix"))
        if mode in SCOPE_RULE:
            rule = SCOPE_RULE[mode]
        else:   # 섞기: 최근 게시물 범위를 보고 반대쪽으로
            scopes: list[str] = []
            for b in self.account.batches()[:10]:
                try:
                    scopes += [p["extra"]["spec"].get("scope", "") for p in load_json(b / "posts.json")["posts"]]
                except Exception:  # noqa: BLE001
                    continue
            scopes += [p.extra.get("spec", {}).get("scope", "") for p in (self.load() if self.posts_path.exists() else [])]
            last = [x for x in scopes if x in ("wide", "narrow")][-1:] or ["wide"]
            rule = ("넓은 범위와 좁은 범위를 섞되, 직전 게시물이 넓은 범위였으니 이번 첫 편은 좁은 범위(scope narrow: 1:1 대결·작은 집단)로."
                    if last[0] == "wide" else
                    "넓은 범위와 좁은 범위를 섞되, 직전 게시물이 좁은 범위였으니 이번 첫 편은 넓은 범위(scope wide)로.")
        angles: list[str] = []
        for b in self.account.batches()[:10]:
            try:
                angles += [(p["extra"]["spec"].get("click") or {}).get("angle", "") for p in load_json(b / "posts.json")["posts"]]
            except Exception:  # noqa: BLE001
                continue
        angles += [(p.extra.get("spec", {}).get("click") or {}).get("angle", "")
                   for p in (self.load() if self.posts_path.exists() else [])]
        angles = [x for x in angles if x][-4:]
        return {"recent_story": ", ".join(STORIES.get(x, x) for x in seen) or "(없음)",
                "recent_cat": ", ".join(cats) or "(없음)", "scope_rule": rule,
                "recent_angle": ", ".join(ANGLES.get(x, x) for x in angles) or "(없음)"}

    def filter_items(self, items: list[dict], recent: list[str]) -> list[dict]:
        """이전 게시물과 겹치는 것을 빼고, 클릭 점수(click.score) 높은 순으로. 기준 미만은 다른 후보가 있을 때만 버린다."""
        items = sorted(super().filter_items(items, recent), key=lambda d: -click_score(d))
        good = [d for d in items if click_score(d) >= CLICK_MIN]
        if len(good) < len(items):
            self.log(f"클릭 점수 {CLICK_MIN}점 미만 후보 {len(items) - len(good)}개" + (" 제외" if good else " (대안이 없어 그대로 사용)"))
        return good or items

    def card_paths(self, post: Post) -> list[Path]:
        """[완성 화면 4:5 = 피드 게시물, 릴스 커버(훅 화면) 4:5]"""
        base = self.card_path(post)
        return [base, base.with_name(f"{post.id}_cover.png")]

    def frames(self, post: Post):
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        return [render(spec, h, lg), render(spec, h, lg, hook_only=True, curiosity=self.curiosity)]

    @property
    def curiosity(self) -> bool:
        """설정의 '궁금증 설정' 체크: 표지 헤드라인의 결과 숫자를 네모로 가림."""
        return bool(self.account.options.get("curiosity", True))

    def reel_version(self) -> str:
        return f"{super().reel_version()}-{'q' if self.curiosity else 'n'}"

    def scenes(self, post: Post):
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        return build_scenes(spec, h, lg, Image.open(self.card_path(post)), curiosity=self.curiosity)


MIN_SEC = 10.0      # 릴스 한 편 최소 길이
STORY_MIN_SEC = 15.0  # 2막·정리가 있는 3막 구성은 15초 이상
MAX_STEP_SEC = 1.4
MYTH_SEC, ACT2_SEC, SCALE_SEC, TAKE_SEC, BOARD_HOLD = 2.8, 4.2, 3.2, 2.6, 2.6


def _has_story(spec: dict) -> bool:
    return bool(spec.get("act2") or spec.get("takeaway") or spec.get("myth") or spec.get("scale"))


def _timing(spec: dict) -> tuple[bool, float, float]:
    """(맞혀보기 여부, 항목당 공개 시간, 완성 화면 유지 시간). 최소 길이가 안 되면 공개를 천천히, 그래도 모자라면 유지 시간을 늘린다."""
    guess = bool((spec.get("guess") or {}).get("choices"))
    n = max(1, steps_of(spec))
    kind = spec.get("type")
    step = LINE_STEP_SEC if kind in ("line", "versus", "donut", "picto", "matchup") else STEP_SEC
    if kind == "map":
        step = 0.32
    if kind == "tree":
        step = 0.7
    if kind == "reveal":
        step = 1.7   # 설명 한 줄씩 읽을 시간
    story = _has_story(spec)
    extra = ((MYTH_SEC if spec.get("myth") else 0) + (ACT2_SEC if spec.get("act2") else 0)
             + (SCALE_SEC if spec.get("scale") else 0) + (TAKE_SEC if spec.get("takeaway") else 0))
    base_hold = BOARD_HOLD if story else HOLD_SEC
    floor = STORY_MIN_SEC if story else MIN_SEC
    fixed = HOOK_SEC + (GUESS_SEC + ANSWER_SEC if guess else 0) + 0.5 + extra
    short = floor + 0.5 - (fixed + n * step + base_hold)
    if short > 0:
        step = min(MAX_STEP_SEC, step + short / n)
    hold = max(base_hold, floor + 0.5 - (fixed + n * step))
    return guess, step, hold


def _reveal_secs(spec: dict, step: float) -> float:
    n = max(1, steps_of(spec))
    return step * n + (step * 1.5 if spec.get("story") == "countdown" else 0)  # 1위는 뜸 들여 공개


def build_scenes_plan(spec: dict):
    """그림 없이 장면 길이만 (테스트·미리보기용)."""
    guess, step, hold = _timing(spec)
    plan = [(HOOK_SEC, None)]
    if spec.get("myth"):
        plan.append((MYTH_SEC, None))
    if guess:
        plan += [(GUESS_SEC, None), (ANSWER_SEC, None)]
    plan += [(0.5, None), (_reveal_secs(spec, step), None), (hold, None)]
    for key, sec in (("act2", ACT2_SEC), ("scale", SCALE_SEC), ("takeaway", TAKE_SEC)):
        if spec.get(key):
            plan.append((sec, None))
    return plan


def duration(spec: dict) -> float:
    return sum(sec for sec, _ in build_scenes_plan(spec))


def build_scenes(spec: dict, handle: str, logo: str, final: Image.Image | None = None, curiosity: bool = False):
    """1막: 훅 → (상식 깨기) → (맞혀보기 3·2·1 → 정답) → 항목 하나씩 공개 → 완성 화면
    2막: 해설·세부 차트 → (체감 환산)   3막: 한 줄 정리. 맨 위에 진행 막대.

    움직이는 구간은 매 프레임(30fps)마다 새로 그린다 → 막대·선·숫자가 끊김 없이 움직인다.
    """
    h, lg = handle, logo
    guess, step, hold = _timing(spec)
    total = max(1, steps_of(spec))
    sc = [(HOOK_SEC, render(spec, h, lg, hook_only=True, curiosity=curiosity))]
    if spec.get("myth"):
        sc.append((MYTH_SEC, lambda t: render_myth(spec, h, lg, t=t)))
    if guess:
        sc.append((GUESS_SEC, lambda t: render_guess(spec, h, lg, t=t)))
        sc.append((ANSWER_SEC, render_guess(spec, h, lg, reveal=True)))
    sc.append((0.5, render(spec, h, lg, shown=0)))
    rsec = _reveal_secs(spec, step)
    last_w = 2.5 if spec.get("story") == "countdown" else 1.0   # 카운트다운: 마지막(1위)은 2.5배 천천히

    def reveal(t: float) -> Image.Image:
        units = (total - 1) + last_w
        pos = min(t, 1.0) * units
        if pos < total - 1:
            k, frac = int(pos) + 1, pos - int(pos)
        else:
            k, frac = total, (pos - (total - 1)) / last_w
        return render(spec, h, lg, shown=k, p=min(1.0, frac))

    sc.append((rsec, reveal))
    sc.append((hold, final if final is not None else render(spec, h, lg)))
    if spec.get("act2"):
        n2 = act2_steps(spec)

        def act2(t: float) -> Image.Image:
            pos = min(1.0, t / 0.7) * n2          # 앞 70% 동안 하나씩 공개, 나머지는 멈춰서 읽기
            k = min(n2, int(pos) + 1)
            return render_act2(spec, h, lg, shown=k, p=min(1.0, pos - (k - 1)))
        sc.append((ACT2_SEC, act2))
    if spec.get("scale"):
        sc.append((SCALE_SEC, lambda t: render_scale(spec, h, lg, t=t)))
    if spec.get("takeaway"):
        sc.append((TAKE_SEC, render_takeaway(spec, h, lg)))
    # 진행 막대
    dur = sum(sec for sec, _ in sc)
    out, start = [], 0.0
    for sec, fr in sc:
        def f(t, fr=fr, s0=start, sec=sec):
            return reel(_progress(fr(t) if callable(fr) else fr, (s0 + t * sec) / dur))
        out.append((sec, f))
        start += sec
    return out
