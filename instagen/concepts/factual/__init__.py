"""factual. — 한국·세계 데이터 릴스. 훅 헤드라인 → 순위·티어·막대가 하나씩 공개 → 전체 보드 유지.

레퍼런스: 크고 굵은 도발형 헤드라인(포인트 단어는 빨강), 빽빽한 순위표·티어표, 큰 숫자, 하단 출처.
게시물 1개 = 릴스 1편 (+ 마지막 화면 PNG 1장).
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from instagen.concepts.factual import prompts
from instagen.concepts.spec_base import SpecConcept
from instagen.core import draw as D
from instagen.core.models import Post

INK = "#111418"
SUB = "#5A6270"
RED = "#E5322D"
NAVY = "#14213D"
LINE = "#E6E9EF"
BAR = "#C9D2DE"
PAPER = "#F6F7F9"
FONT = "pretendard"
TYPES = {"table": "순위표 TOP N", "tier": "티어표 S~E", "bars": "막대 비교·추이"}
TIER_COLORS = {"S": "#F5C518", "A": "#34D399", "B": "#60A5FA", "C": "#A78BFA", "D": "#FB923C", "E": "#EF4444"}
MEDAL = {1: "#F5C518", 2: "#B8C2CC", 3: "#D69A6B"}
M = 60
HOOK_SEC, STEP_SEC, HOLD_SEC = 1.8, 0.5, 5.0


# ---------- 글자: *강조* 는 빨강 ----------
def _segments(line: str) -> list[tuple[str, bool]]:
    parts = re.split(r"(\*[^*]+\*)", line)
    return [(p[1:-1], True) if p.startswith("*") and p.endswith("*") else (p, False) for p in parts if p]


def _rich_width(line: str, f) -> float:
    return sum(f.getlength(t) for t, _ in _segments(line))


def _rich(d, cx: float, y: float, line: str, f, color=INK, accent=RED) -> None:
    x = cx - _rich_width(line, f) / 2
    for t, hl in _segments(line):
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
                d.rounded_rectangle((cx0, y + 4, cx1, y + rh - 4), radius=16, fill="#FDECEC")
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
            lab_w = val_r - (cx0 + rank_w + 20) - vf.getlength(_fmt(it.get("value", ""), unit)) - 20
            ff = lf
            while ff.getlength(label) > lab_w and ff.size > 20:
                ff = D.font(FONT, "black", ff.size - 2)
            d.text((cx0 + rank_w + 20, y + rh / 2 - ff.size * 0.62), label, font=ff, fill=INK)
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
    unit = spec.get("unit", "")
    hl = int(spec.get("highlight", 0) or 0)
    val_w = max(vf.getlength(_fmt(v, unit, like=v)) for v in vals) + 24 if vals else 160
    bar_x0, bar_x1 = x0 + lab_w, x1 - val_w
    d.line((bar_x0, top - 10, bar_x0, top + rh * n + 4), fill="#9AA3B0", width=3)
    for i, it in enumerate(items):
        y = top + i * rh
        lab = str(it.get("label", ""))
        ff = lf
        while ff.getlength(lab) > lab_w - 26 and ff.size > 20:
            ff = D.font(FONT, "black", ff.size - 2)
        d.text((bar_x0 - 22 - ff.getlength(lab), y + rh / 2 - ff.size * 0.62), lab, font=ff, fill=INK)
        bh = rh * 0.5
        by = y + (rh - bh) / 2
        d.rounded_rectangle((bar_x0, by, bar_x1, by + bh), radius=bh / 2, fill="#EEF1F5")
        if i >= shown:
            continue
        q = p if i == shown - 1 else 1.0
        w = max(bh, (bar_x1 - bar_x0) * vals[i] / vmax * (1 - (1 - q) ** 3))
        d.rounded_rectangle((bar_x0, by, bar_x0 + w, by + bh), radius=bh / 2, fill=RED if i == hl else BAR)
        vt = _fmt(_count(vals[i], q), unit, like=it.get("value"))
        d.text((bar_x0 + w + 18, y + rh / 2 - vf.size * 0.62), vt, font=vf, fill=RED if i == hl else NAVY)


def steps_of(spec: dict) -> int:
    kind = spec.get("type", "table")
    if kind == "tier":
        return len([t for t in spec.get("tiers") or [] if t.get("items")])
    return len(spec.get("items") or [])


def render(spec: dict, handle: str, logo: str = "", shown: int | None = None, p: float = 1.0,
           hook_only: bool = False) -> Image.Image:
    img = Image.new("RGB", (D.W, D.H), "white")
    d = ImageDraw.Draw(img)
    _DEC[0] = spec.get("decimals")
    total = steps_of(spec)
    shown = total if shown is None else shown
    # 머리줄: 로고 + factual. + 분야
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
    # 헤드라인
    lines = str(spec.get("hook") or spec.get("title", "")).split("\n")
    if hook_only:
        hf = _headline_font(lines, 150, D.W - 2 * M)
        lh = hf.size * 1.18
        y = (D.H - lh * len(lines)) / 2 - 120
        for ln in lines:
            _rich(d, D.W / 2, y, ln, hf)
            y += lh
        d.rounded_rectangle((D.W / 2 - 60, (D.H - lh * len(lines)) / 2 - 190, D.W / 2 + 60, (D.H - lh * len(lines)) / 2 - 176),
                            radius=7, fill=RED)
        if spec.get("subtitle"):
            sf = D.font(FONT, "bold", 44)
            D.center_text(d, D.W / 2, y + 40, str(spec["subtitle"]), sf, "#30353D")
            y += 40 + 44
        kind = {"tier": "티어 공개", "bars": "비교 공개"}.get(spec.get("type", ""), f"TOP {steps_of(spec)} 공개")
        pf = D.font(FONT, "black", 44)
        w = pf.getlength(kind) + 90
        d.rounded_rectangle((D.W / 2 - w / 2, y + 70, D.W / 2 + w / 2, y + 150), radius=40, fill=RED)
        d.polygon([(D.W / 2 - w / 2 + 34, y + 92), (D.W / 2 - w / 2 + 34, y + 128), (D.W / 2 - w / 2 + 62, y + 110)], fill="white")
        d.text((D.W / 2 - w / 2 + 74, y + 84), kind, font=pf, fill="white")
        _footer(d, spec, handle)
        return img
    hf = _headline_font(lines, 108, D.W - 2 * M)
    lh = hf.size * 1.16
    y = 140
    for ln in lines:
        _rich(d, D.W / 2, y, ln, hf)
        y += lh
    if spec.get("subtitle"):
        sf = D.font(FONT, "bold", 38)
        D.center_text(d, D.W / 2, y + 12, str(spec["subtitle"]), sf, "#30353D")
        y += 12 + 38
    insight = str(spec.get("insight", "")).strip()
    bottom = 1660 if insight else 1770
    box = (M, y + 44, D.W - M, bottom)
    kind = spec.get("type", "table")
    if kind in ("topn", "compare", "trend", "stat"):  # 예전 형식
        kind = "bars"
    if kind == "tier":
        _tier(img, d, spec, box, shown, p)
    elif kind == "bars":
        _bars(img, d, spec, box, shown, p)
    else:
        _table(img, d, spec, box, shown, p)
    if insight and shown >= total:
        ib = (M + 40, 1684, D.W - M - 40, 1770)
        d.rounded_rectangle(ib, radius=24, fill="#FDECEC")
        f = D.font(FONT, "black", 38)
        while _rich_width(insight, f) > ib[2] - ib[0] - 40 and f.size > 24:
            f = D.font(FONT, "black", f.size - 2)
        _rich(d, D.W / 2, (ib[1] + ib[3]) / 2 - f.size * 0.62, insight, f)
    _footer(d, spec, handle)
    return img


def _footer(d, spec, handle) -> None:
    src = str(spec.get("source", "")).strip() or "출처 확인 필요"
    ff = D.font(FONT, "regular", 24)
    lines = D.wrap("출처: " + src, ff, 760)[:2]
    if spec.get("note"):
        lines = D.wrap("※ " + str(spec["note"]), ff, 760)[:1] + lines
    D.text_block(d, (M, 1800), lines, ff, "#6B7280", spacing=1.3)
    hf = D.font(FONT, "black", 28)
    d.text((D.W - M - hf.getlength(handle), 1830), handle, font=hf, fill=NAVY)


class FactualConcept(SpecConcept):
    name = "factual"
    description = "한국·세계 데이터 릴스 (훅 → 순위·티어·막대 공개, 출처 필수)"
    sample_file = "factual.json"
    web_search = True
    REEL_VER = "2"
    SYSTEM, USER, MANUAL_USER = prompts.SYSTEM, prompts.USER, prompts.MANUAL_USER

    def card_paths(self, post: Post) -> list[Path]:
        return [self.card_path(post)]

    def frames(self, post: Post):
        return [render(post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path)]

    def scenes(self, post: Post):
        """훅(1.8초) → 항목을 하나씩 공개(항목당 0.5초, 숫자 카운트업) → 완성 화면 5초."""
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        total = steps_of(spec)
        sc = [(HOOK_SEC, render(spec, h, lg, hook_only=True)), (0.5, render(spec, h, lg, shown=0))]
        sub = 6
        for k in range(1, total + 1):
            frames = [render(spec, h, lg, shown=k, p=(j + 1) / sub) for j in range(sub)]
            sc.append((STEP_SEC, lambda t, fr=frames: fr[min(sub - 1, int(t * sub))]))
        sc.append((HOLD_SEC, Image.open(self.card_path(post))))
        return sc
