"""factual. — 한국·세계 데이터 시각화. 게시물 1개 = 세로 이미지 1장 (릴스로 올림).

무드(프로필): 흰색→하늘색 그라데이션, 파랑→민트 물결, 네이비 글자, 둥근 그라데이션 막대.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

from instagen.concepts.factual import prompts
from instagen.concepts.spec_base import SpecConcept
from instagen.core import draw as D
from instagen.core.models import Post

NAVY = "#0D2B55"
SUB = "#5B7192"
BLUE = "#2F7BF6"
MINT = "#38D9C5"
SOFT_L, SOFT_R = "#A9CDF8", "#BDEFE7"
FONT = "pretendard"
TYPES = {"topn": "순위 TOP N", "compare": "비교", "trend": "변화 추이", "stat": "숫자 하나 (평균·비율)"}


def _waves(img: Image.Image, y0: int) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k, (col, a, amp, ph) in enumerate([(BLUE, 46, 34, 0.0), (MINT, 60, 28, 1.6), ("#7CC4FA", 70, 22, 3.1)]):
        pts = [(x, y0 + k * 34 + amp * math.sin(x / 170 + ph)) for x in range(0, D.W + 20, 20)]
        d.polygon(pts + [(D.W, D.H), (0, D.H)], fill=(*D.rgb(col), a))
    img.alpha_composite(layer)


def _gradient_text(img: Image.Image, xy, text: str, f) -> None:
    box = f.getbbox(text)
    w, h = box[2] + 4, box[3] + 4
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).text((0, 0), text, font=f, fill=255)
    g = D.hgradient((w, h), BLUE, MINT)
    img.paste(g, (int(xy[0]), int(xy[1])), m)


def _bar_rows(img, d, items, box, p, unit, highlight, ranks=True):
    x0, y0, x1, y1 = box
    n = max(1, len(items))
    vmax = max(float(it.get("value", 0) or 0) for it in items) or 1
    row = (y1 - y0) / n
    lab_f = D.font(FONT, "bold", int(min(40, row * 0.3)))
    val_f = D.font(FONT, "black", int(min(40, row * 0.3)))
    rank_f = D.font(FONT, "black", int(min(30, row * 0.24)))
    bar_h = int(min(46, row * 0.3))
    for i, it in enumerate(items):
        y = y0 + row * i + (row - (lab_f.size * 1.3 + bar_h)) / 2
        hl = i == highlight
        lx = x0
        if ranks:
            r = int(rank_f.size * 0.95)
            cx, cy = x0 + r, y + lab_f.size * 0.62
            if hl:
                D.paste_gradient_rounded(img, (cx - r, cy - r, cx + r, cy + r), BLUE, MINT, r)
            else:
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#E8F1FC")
            D.center_text(d, cx, cy - rank_f.size * 0.62, str(i + 1), rank_f, "white" if hl else NAVY)
            lx = x0 + 2 * r + 20
        d.text((lx, y), str(it.get("label", "")), font=lab_f, fill=NAVY)
        val = D.fmt_num(it.get("value", "")) + (it.get("unit") or "")
        by = y + lab_f.size * 1.3
        val_w = val_f.getlength(val) + 24
        maxw = (x1 - lx) - val_w
        bw = max(bar_h, maxw * (float(it.get("value", 0) or 0) / vmax) * p)
        d.rounded_rectangle((lx, by, x1 - val_w, by + bar_h), radius=bar_h // 2, fill="#EEF4FB")
        D.paste_gradient_rounded(img, (lx, by, lx + bw, by + bar_h), *((BLUE, MINT) if hl else (SOFT_L, SOFT_R)), bar_h // 2)
        if p > 0.6:
            d.text((lx + bw + 18, by + (bar_h - val_f.size) / 2 - 4), val, font=val_f, fill=NAVY if hl else SUB)


def _compare(img, d, items, box, p, highlight):
    x0, y0, x1, y1 = box
    n = max(1, len(items))
    vmax = max(float(it.get("value", 0) or 0) for it in items) or 1
    slot = (x1 - x0) / n
    bw = min(170, slot * 0.58)
    lab_f = D.font(FONT, "bold", 36 if n <= 3 else 30)
    val_f = D.font(FONT, "black", 42 if n <= 3 else 34)
    base = y1 - 70
    top = y0 + 70
    d.line((x0, base, x1, base), fill="#D5E3F3", width=3)
    for i, it in enumerate(items):
        cx = x0 + slot * (i + 0.5)
        v = float(it.get("value", 0) or 0)
        h = max(12, (base - top) * v / vmax * p)
        hl = i == highlight
        D.paste_gradient_rounded(img, (cx - bw / 2, base - h, cx + bw / 2, base), *((BLUE, MINT) if hl else (SOFT_L, SOFT_R)), 26)
        if p > 0.6:
            val = D.fmt_num(v) + (it.get("unit") or "")
            D.center_text(d, cx, base - h - val_f.size - 16, val, val_f, NAVY if hl else SUB)
        for k, ln in enumerate(D.wrap(str(it.get("label", "")), lab_f, int(slot - 10))[:2]):
            D.center_text(d, cx, base + 18 + k * lab_f.size * 1.2, ln, lab_f, NAVY)


def _trend(img, d, items, box, p, highlight):
    x0, y0, x1, y1 = box
    vals = [float(it.get("value", 0) or 0) for it in items]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.25 or 1
    lo, hi = lo - pad, hi + pad
    n = len(items)
    base = y1 - 70
    top = y0 + 80
    xs = [x0 + 40 + (x1 - x0 - 80) * i / max(1, n - 1) for i in range(n)]
    ys = [base - (base - top) * (v - lo) / (hi - lo) for v in vals]
    lab_f = D.font(FONT, "bold", 30 if n <= 6 else 26)
    val_f = D.font(FONT, "black", 34 if n <= 6 else 28)
    for gy in range(4):
        yy = top + (base - top) * gy / 3
        d.line((x0, yy, x1, yy), fill="#EAF1FA", width=2)
    shown = max(1, math.ceil(n * p))
    # 영역 채우기
    poly = [(xs[0], base)] + list(zip(xs[:shown], ys[:shown])) + [(xs[shown - 1], base)]
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).polygon(poly, fill=80)
    area = D.vgradient(img.size, "#7FB8FA", "#E9FBF7").convert("RGBA")
    area.putalpha(m)
    img.alpha_composite(area)
    pts = list(zip(xs[:shown], ys[:shown]))
    if len(pts) > 1:
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            t = ax / D.W
            d.line((ax, ay, bx, by), fill=D.mix(BLUE, MINT, t), width=9)
    hl = highlight if 0 <= highlight < n else n - 1
    for i in range(shown):
        r = 16 if i == hl else 11
        d.ellipse((xs[i] - r, ys[i] - r, xs[i] + r, ys[i] + r), fill="white", outline=BLUE if i != hl else MINT, width=6)
        val = D.fmt_num(vals[i]) + (items[i].get("unit") or "")
        if i == hl:
            w = val_f.getlength(val) + 40
            bx0 = min(max(x0, xs[i] - w / 2), x1 - w)
            by0 = ys[i] - val_f.size - 60
            D.paste_gradient_rounded(img, (bx0, by0, bx0 + w, by0 + val_f.size + 26), BLUE, MINT, 30)
            d.text((bx0 + 20, by0 + 8), val, font=val_f, fill="white")
        else:
            f = D.font(FONT, "bold", int(val_f.size * 0.85))
            D.center_text(d, xs[i], ys[i] - f.size - 26, val, f, SUB)
        D.center_text(d, xs[i], base + 22, str(items[i].get("label", "")), lab_f, NAVY if i == hl else SUB)


def _stat(img, d, spec, box, p):
    x0, y0, x1, y1 = box
    big = spec.get("big") or {}
    items = spec.get("items") or []
    val, unit = str(big.get("value", "")), str(big.get("unit", ""))
    area_h = (y1 - y0) * (0.55 if items else 1)
    vf = D.font(FONT, "black", 230)
    while vf.size > 90 and vf.getlength(val) + D.font(FONT, "black", vf.size // 3).getlength(unit) > x1 - x0 - 40:
        vf = D.font(FONT, "black", vf.size - 10)
    uf = D.font(FONT, "black", max(40, vf.size // 3))
    tw = vf.getlength(val) + 12 + uf.getlength(unit)
    cx = (x0 + x1) / 2
    ty = y0 + area_h / 2 - vf.size * 0.75
    lf = D.font(FONT, "bold", 38)
    D.center_text(d, cx, ty - 70, str(big.get("label", "")), lf, SUB)
    _gradient_text(img, (cx - tw / 2, ty), val, vf)
    d.text((cx - tw / 2 + vf.getlength(val) + 12, ty + vf.size - uf.size * 1.05), unit, font=uf, fill=NAVY)
    if items:
        d.line((x0, y0 + area_h, x1, y0 + area_h), fill="#E3ECF7", width=2)
        _bar_rows(img, d, items, (x0, y0 + area_h + 30, x1, y1), p, spec.get("unit", ""), int(spec.get("highlight", 0)), ranks=False)


def render(spec: dict, handle: str, logo: str = "", p: float = 1.0) -> Image.Image:
    img = D.vgradient((D.W, D.H), "#FFFFFF", "#E6F2FF").convert("RGBA")
    _waves(img, 1790)
    d = ImageDraw.Draw(img)
    m = 72
    # 머리: 로고 + factual. + 슬로건
    lg = D.logo_circle(logo, 86)
    x = m
    if lg:
        img.alpha_composite(lg, (m, 64))
        x = m + 104
    wf = D.font(FONT, "black", 44)
    d.text((x, 76), "factual", font=wf, fill=NAVY)
    d.text((x + wf.getlength("factual") + 2, 76), ".", font=wf, fill=MINT)
    sf = D.font(FONT, "bold", 22)
    slogan = "DATA  ×  INSIGHT  ×  TREND"
    d.text((D.W - m - sf.getlength(slogan), 92), slogan, font=sf, fill="#7D93B2")
    # 분야 pill
    cf = D.font(FONT, "bold", 30)
    cat = str(spec.get("category", "")) or "DATA"
    pw = cf.getlength(cat) + 56
    D.paste_gradient_rounded(img, (m, 214, m + pw, 274), BLUE, MINT, 30)
    d.text((m + 28, 226), cat, font=cf, fill="white")
    # 제목·부제
    tf, tl = D.fit(str(spec.get("title", "")), FONT, "black", 84, D.W - 2 * m, 2, 56)
    y = D.text_block(d, (m, 300), tl, tf, NAVY, spacing=1.22)
    subf = D.font(FONT, "regular", 34)
    if spec.get("subtitle"):
        d.text((m, y + 10), str(spec["subtitle"]), font=subf, fill=SUB)
        y += 10 + 34
    # 차트 카드
    insight = str(spec.get("insight", "")).strip()
    card = (m - 8, y + 60, D.W - m + 8, 1430 if insight else 1660)
    D.shadow(img, card, radius=44, blur=28, alpha=34)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(card, radius=44, fill="white")
    inner = (card[0] + 56, card[1] + 56, card[2] - 56, card[3] - 50)
    items = list(spec.get("items") or [])
    hl = int(spec.get("highlight", 0) or 0)
    kind = spec.get("type", "topn")
    if kind == "stat":
        _stat(img, d, spec, inner, p)
    elif kind == "compare":
        _compare(img, d, items, inner, p, hl)
    elif kind == "trend":
        _trend(img, d, items, inner, p, hl)
    else:
        _bar_rows(img, d, items[:7], inner, p, spec.get("unit", ""), hl)
    d = ImageDraw.Draw(img)
    # 인사이트
    if insight:
        ib = (m - 8, 1466, D.W - m + 8, 1690)
        d.rounded_rectangle(ib, radius=34, fill="#EAF5FF")
        D.paste_gradient_rounded(img, (ib[0], ib[1], ib[0] + 14, ib[3]), BLUE, MINT, 7)
        d = ImageDraw.Draw(img)
        lf = D.font(FONT, "black", 24)
        d.text((ib[0] + 48, ib[1] + 32), "INSIGHT", font=lf, fill=BLUE)
        f, lines = D.fit(insight, FONT, "bold", 38, ib[2] - ib[0] - 96, 3, 28)
        D.text_block(d, (ib[0] + 48, ib[1] + 76), lines, f, NAVY, spacing=1.35)
    # 출처 + 핸들
    src = str(spec.get("source", "")).strip() or "출처 확인 필요"
    ff = D.font(FONT, "regular", 26)
    src_line = D.wrap("출처 · " + src, ff, 700)[:2]
    D.text_block(d, (m, 1724), src_line, ff, "#5E7391", spacing=1.3)
    hf = D.font(FONT, "bold", 28)
    d.text((D.W - m - hf.getlength(handle), 1726), handle, font=hf, fill=NAVY)
    return img.convert("RGB")


class FactualConcept(SpecConcept):
    name = "factual"
    description = "한국·세계 데이터 시각화 (한 장, 출처 필수)"
    sample_file = "factual.json"
    web_search = True
    SYSTEM, USER, MANUAL_USER = prompts.SYSTEM, prompts.USER, prompts.MANUAL_USER

    def card_paths(self, post: Post) -> list[Path]:
        return [self.card_path(post)]

    def frames(self, post: Post):
        return [render(post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path)]

    def scenes(self, post: Post):
        """막대가 1.2초 동안 자라고 그대로 멈춘 화면 (총 10초)."""
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        steps = [render(spec, h, lg, p=(k + 1) / 12) for k in range(12)]
        return [(1.2, lambda t: steps[min(11, int(t * 11.999))]), (8.8, Image.open(self.card_path(post)))]
