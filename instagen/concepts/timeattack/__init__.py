"""TIME ATTACK — 난이도별 제한시간 두뇌 문제 릴스 (멘사·IQ·추리·연산·논리·도형).

무드(프로필): 짙은 보라 밤하늘 + 네온 보라 링(스톱워치). 서바이벌 두뇌 게임 예능처럼 긴장감 있게.
영상: 인트로(LEVEL·제한시간) → 문제 + 네온 링 카운트다운 → 정답 + 짧은 풀이. 자세한 풀이는 본문.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from instagen.concepts.spec_base import SpecConcept
from instagen.concepts.timeattack import prompts, puzzles
from instagen.core import draw as D
from instagen.core.models import Post

BG = "#0E0818"
NEON = "#A855F7"
NEON_L = "#E9D5FF"
WHITE = "#F5F0FF"
DIM = "#9C8CB9"
FONT = "pretendard"
LEVELS = {"EASY": (10, "#34D399"), "NORMAL": (20, "#60A5FA"), "HARD": (30, "#FB923C"), "EXTREME": (60, "#F43F5E")}
SHAPES = {"▲": "#22D3EE", "●": "#F472B6", "■": "#FACC15", "★": "#C084FC"}
KINDS = {"sequence": "수열 추리", "equations": "도형 방정식", "grid": "격자 규칙", "text": "논리 추리", **puzzles.NEW_KINDS}
PANEL = (70, 290, D.W - 70, 890)   # 4:5 캔버스 좌표
RING = (D.W // 2, 1080, 128)


# 화면에 보이는 난이도 이름 (내부 키 EASY~EXTREME는 그대로). IQ 테스트도 같은 4단계를 쓴다.
TIERS = {  # key: (등급, IQ, 초)
    "EASY": ("일반인", 100, 10), "NORMAL": ("상위 10%", 120, 20),
    "HARD": ("상위 1%", 135, 30), "EXTREME": ("멘사급", 145, 60),
}
IQ_COLOR = "#FACC15"


def tier_label(key: str, short: bool = False) -> str:
    name, iq, _ = TIERS.get(key, TIERS["EASY"])
    plus = "+" if key == "EXTREME" else ""
    return f"IQ {iq}{plus}" if short else f"{name} · IQ {iq}{plus}"


def iq_key(iq: int) -> str:
    """가장 가까운 등급 (예: 130 → HARD)."""
    iq = int(iq)
    return min(TIERS, key=lambda k: (abs(TIERS[k][1] - iq), -TIERS[k][1]))


def iq_seconds(iq: int) -> int:
    return TIERS[iq_key(iq)][2]


def level_of(spec: dict) -> tuple[str, int, str]:
    lv = str(spec.get("level", "EASY")).upper()
    sec, col = LEVELS.get(lv, LEVELS["EASY"])
    if spec.get("iq"):
        k = iq_key(spec["iq"])
        return tier_label(k), int(spec.get("seconds") or iq_seconds(spec["iq"])), LEVELS[k][1]
    return tier_label(lv) if lv in TIERS else lv, int(spec.get("seconds") or sec), col


BG_STYLES = {"minimal": "미니멀", "mesh": "메시 그라데이션", "focus": "센터 포커스", "dots": "도트 그리드", "stage": "무대 조명", "rings": "네온 링", "stars": "별 + 격자 (처음 버전)"}
_style = ["minimal"]   # 계정 설정에 따라 바뀜 (set_bg_style)


def set_bg_style(style: str) -> None:
    _style[0] = style if style in BG_STYLES else "minimal"


def _bg() -> Image.Image:
    return _bg_of(_style[0])


def _vignette(img: Image.Image, strength: int = 200) -> None:
    m = Image.new("L", (D.W // 8, D.H // 8), 0)
    ImageDraw.Draw(m).ellipse((-30, -20, D.W // 8 + 30, D.H // 8 + 20), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(18)).resize((D.W, D.H))
    dark = Image.new("RGBA", (D.W, D.H), (0, 0, 0, strength))
    dark.putalpha(Image.eval(m, lambda v: int((255 - v) * strength / 255)))
    img.alpha_composite(dark)


def _grain(img: Image.Image, amount: int = 10) -> None:
    rnd = random.Random(5)
    n = Image.new("L", (D.W // 2, D.H // 2))
    n.putdata([128 + rnd.randint(-amount, amount) for _ in range(n.width * n.height)])
    n = n.resize((D.W, D.H))
    layer = Image.merge("RGBA", (n, n, n, Image.new("L", (D.W, D.H), 14)))
    img.alpha_composite(layer)


def _blob(img, box, color, alpha, blur) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(box, fill=(*D.rgb(color), alpha))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


@lru_cache(maxsize=8)
def _bg_of(style: str) -> Image.Image:
    if style == "mesh":  # 트렌디한 오로라 메시: 모서리에만 색, 가운데는 비워 글자에 집중
        img = Image.new("RGBA", (D.W, D.H), "#0A0714")
        _blob(img, (-420, -380, 620, 560), "#7C3AED", 150, 190)
        _blob(img, (560, -200, 1500, 700), "#4F46E5", 110, 200)
        _blob(img, (-300, 1300, 700, 2300), "#C026D3", 90, 210)
        _blob(img, (600, 1450, 1500, 2300), "#2563EB", 80, 210)
        _blob(img, (190, 560, 890, 1260), "#0A0714", 200, 160)
        return img
    if style == "focus":  # 화면 가운데(문제 자리)만 은은하게 밝고 가장자리는 어둡게
        img = Image.new("RGBA", (D.W, D.H), "#07050D")
        _blob(img, (-60, 300, D.W + 60, 1460), "#3B1F70", 170, 180)
        _blob(img, (240, 560, D.W - 240, 1200), "#6D3FD0", 70, 150)
        _vignette(img, 170)
        return img
    if style == "dots":  # 깔끔한 도트 그리드 + 위쪽 빛
        img = D.vgradient((D.W, D.H), "#140B28", "#07050D").convert("RGBA")
        layer = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for y in range(30, D.H, 54):
            for x in range(27, D.W, 54):
                d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(190, 160, 255, 34))
        img.alpha_composite(layer)
        _blob(img, (140, -300, D.W - 140, 500), "#8B5CF6", 90, 170)
        _vignette(img, 150)
        return img
    if style == "stars":
        img = Image.new("RGBA", (D.W, D.H), BG)
        glow = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
        g = ImageDraw.Draw(glow)
        g.ellipse((-200, 300, D.W + 200, 1500), fill=(88, 40, 160, 120))
        g.ellipse((200, 1300, D.W - 200, 1900), fill=(120, 50, 200, 70))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))
        d = ImageDraw.Draw(img)
        for x in range(0, D.W, 90):
            d.line((x, 0, x, D.H), fill="#160E26", width=1)
        for y in range(0, D.H, 90):
            d.line((0, y, D.W, y), fill="#160E26", width=1)
        rnd = random.Random(3)
        for _ in range(90):
            x, y, r = rnd.randint(0, D.W), rnd.randint(0, D.H), rnd.choice([1, 1, 2, 2, 3])
            d.ellipse((x - r, y - r, x + r, y + r), fill=(220, 200, 255, rnd.randint(60, 180)))
        return img
    if style == "minimal":
        img = D.vgradient((D.W, D.H), "#1B0E35", "#06040B").convert("RGBA")
        glow = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((140, 380, D.W - 140, 1200), fill=(110, 60, 200, 60))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(200)))
        _grain(img, 8)
        _vignette(img, 150)
        return img
    if style == "rings":
        img = D.vgradient((D.W, D.H), "#120922", "#05030A").convert("RGBA")
        cx, cy = D.W / 2, 1560
        layer = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for k in range(1, 16):
            r = 170 + k * 95
            a = max(8, 70 - k * 4)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(168, 85, 247, a), width=2)
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.2)))
        glow = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((cx - 420, cy - 420, cx + 420, cy + 420), fill=(140, 60, 230, 70))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))
        _grain(img, 6)
        _vignette(img, 120)
        return img
    # stage: 서바이벌 두뇌 게임 무대 — 위에서 떨어지는 보라 조명 두 줄기 + 바닥 반사
    img = D.vgradient((D.W, D.H), "#0B0616", "#030206").convert("RGBA")
    beams = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(beams)
    for x0, x1 in ((-80, 520), (D.W + 80, D.W - 520)):
        d.polygon([(x0 - 40, -40), (x0 + 80 if x0 < 0 else x0 - 80, -40), (x1 + 160 if x0 < 0 else x1 - 160, D.H * 0.78),
                   (x1 - 160 if x0 < 0 else x1 + 160, D.H * 0.78)], fill=(150, 80, 240, 46))
    img.alpha_composite(beams.filter(ImageFilter.GaussianBlur(50)))
    floor = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
    ImageDraw.Draw(floor).ellipse((60, 1330, D.W - 60, 1800), fill=(130, 60, 220, 90))
    img.alpha_composite(floor.filter(ImageFilter.GaussianBlur(110)))
    top = Image.new("RGBA", (D.W, D.H), (0, 0, 0, 0))
    ImageDraw.Draw(top).ellipse((260, -260, D.W - 260, 260), fill=(200, 150, 255, 70))
    img.alpha_composite(top.filter(ImageFilter.GaussianBlur(120)))
    _grain(img, 7)
    _vignette(img, 140)
    return img


def _glow_text(img, xy, text, f, color, blur=14) -> None:
    D.glow(img, lambda d: d.text(xy, text, font=f, fill=color), color, blur=blur)


def _glow_center(img, cy, text, f, color, blur=14) -> None:
    _glow_text(img, (D.W / 2 - f.getlength(text) / 2, cy), text, f, color, blur)


def _shape(d, tok, cx, cy, s) -> None:
    col = SHAPES[tok]
    r = s / 2
    if tok == "▲":
        d.polygon([(cx, cy - r), (cx + r * 1.05, cy + r * 0.8), (cx - r * 1.05, cy + r * 0.8)], fill=col)
    elif tok == "●":
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    elif tok == "■":
        d.rounded_rectangle((cx - r * 0.9, cy - r * 0.9, cx + r * 0.9, cy + r * 0.9), radius=8, fill=col)
    else:
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r * (1.1 if k % 2 == 0 else 0.46)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        d.polygon(pts, fill=col)


def _header(img, d, spec, handle, logo) -> None:
    lv, sec, col = level_of(spec)
    lg = D.logo_circle(logo, 76)
    x = 70
    if lg:
        img.alpha_composite(lg, (70, 44))
        x = 166
    d.text((x, 56), "TIME ATTACK", font=D.font(FONT, "black", 40), fill=WHITE)
    bf = D.font(FONT, "black", 32)
    t = spec.get("badge") or f"{lv}  ·  {sec}s"
    w = bf.getlength(t) + 52
    d.rounded_rectangle((D.W - 70 - w, 50, D.W - 70, 110), radius=30, outline=col, width=4)
    d.text((D.W - 70 - w + 26, 61), t, font=bf, fill=col)


def _panel(img, col) -> None:
    D.glow(img, lambda d: d.rounded_rectangle(PANEL, radius=40, outline=NEON, width=4), NEON, blur=16, strength=1)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((PANEL[0] + 4, PANEL[1] + 4, PANEL[2] - 4, PANEL[3] - 4), radius=36, fill=(20, 10, 38, 200))
    img.alpha_composite(layer)


def _q_cell(d, box, text, col, reveal, answer, f) -> None:
    hl = text.strip() == "?"
    d.rounded_rectangle(box, radius=24, outline=col if hl else "#5B3F8C", width=5 if hl else 3,
                        fill="#2A1450" if hl else "#1A1030")
    shown = answer if (hl and reveal) else text
    ff = f
    while ff.getlength(shown) > box[2] - box[0] - 20 and ff.size > 30:
        ff = D.font(FONT, "black", ff.size - 6)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    d.text((cx - ff.getlength(shown) / 2, cy - ff.size * 0.62), shown, font=ff, fill=col if hl else WHITE)


def _problem(img, spec: dict, reveal: bool, **kw) -> None:
    lv, sec, col = level_of(spec)
    _panel(img, col)
    d = ImageDraw.Draw(img)
    kind = spec.get("kind", "sequence")
    ans = str(spec.get("answer", ""))
    x0, y0, x1, y1 = PANEL[0] + 50, PANEL[1] + 50, PANEL[2] - 50, PANEL[3] - 50
    pad = {"cubes": 20, "matrix": 34, "spot": 30, "count": 50, "matchstick": 30, "flash": 40}.get(kind, 50)
    if puzzles.render(img, spec, (PANEL[0] + pad, PANEL[1] + pad, PANEL[2] - pad, PANEL[3] - pad), col, reveal, **kw):
        return
    if kind == "sequence":
        items = [str(x) for x in spec.get("items") or []]
        per = min(len(items), 4 if len(items) > 5 else 5)
        rows = [items[i:i + per] for i in range(0, len(items), per)]
        cell = min(170, (x1 - x0 - (per - 1) * 22) / per, (y1 - y0 + 40 - (len(rows) - 1) * 40) / max(1, len(rows)))
        f = D.font(FONT, "black", int(cell * 0.46))
        th = len(rows) * cell + (len(rows) - 1) * 40
        for r, row in enumerate(rows):
            tw = len(row) * cell + (len(row) - 1) * 22
            for k, t in enumerate(row):
                bx = (D.W - tw) / 2 + k * (cell + 22)
                by = (y0 + y1 - th) / 2 + r * (cell + 40)
                _q_cell(d, (bx, by, bx + cell, by + cell), t, col, reveal, ans, f)
    elif kind == "grid":
        rows = [[str(c) for c in row] for row in spec.get("rows") or []]
        n = max(len(r) for r in rows) if rows else 3
        cell = min(210, (x1 - x0 - (n - 1) * 18) / n, (y1 - y0 + 60 - (max(1, len(rows)) - 1) * 18) / max(1, len(rows)))
        f = D.font(FONT, "black", int(cell * 0.36))
        tw, th = n * cell + (n - 1) * 18, len(rows) * cell + (len(rows) - 1) * 18
        for r, row in enumerate(rows):
            for k, t in enumerate(row):
                bx = (D.W - tw) / 2 + k * (cell + 18)
                by = (y0 + y1 - th) / 2 + r * (cell + 18)
                _q_cell(d, (bx, by, bx + cell, by + cell), t, col, reveal, ans, f)
    elif kind == "equations":
        lines = [str(x).split() for x in spec.get("lines") or []]
        s = min(96, (y1 - y0) / max(1, len(lines)) * 0.58)
        f = D.font(FONT, "black", int(s))
        gap = (y1 - y0) / max(1, len(lines))
        for i, toks in enumerate(lines):
            if reveal:
                toks = [ans if t == "?" else t for t in toks]
            widths = [s * 1.1 if t in SHAPES else f.getlength(t) for t in toks]
            tw = sum(widths) + 26 * (len(toks) - 1)
            x = (D.W - tw) / 2
            cy = y0 + gap * (i + 0.5)
            for t, w in zip(toks, widths):
                if t in SHAPES:
                    _shape(d, t, x + w / 2, cy, s)
                else:
                    is_ans = (t == "?") or (reveal and t == ans and i == len(lines) - 1 and toks[-1] == t)
                    d.text((x, cy - s * 0.66), t, font=f, fill=col if is_ans else WHITE)
                x += w + 26
    else:  # text 논리
        note = str(spec.get("note", ""))
        y = y0 + 10
        if note:
            nf, nl = D.fit(note, FONT, "bold", 40, x1 - x0, 2, 28)
            y = D.text_block(d, (x0, y), nl, nf, col, spacing=1.3, align="center", width=x1 - x0) + 30
        lines = [str(x) for x in spec.get("lines") or []]
        bh = min(150, (y1 - y - 20) / max(1, len(lines)) - 22)
        lf = D.font(FONT, "black", 46)
        y += max(0, (y1 - y - (len(lines) * (bh + 22) - 22)) / 2)
        for i, ln in enumerate(lines):
            who, _, said = ln.partition(":")
            if not said:
                who, said = "", ln
            by = y + i * (bh + 22)
            d.rounded_rectangle((x0, by, x1, by + bh), radius=26, fill="#1A1030", outline="#5B3F8C", width=3)
            tx = x0 + 34
            if who:
                r = bh * 0.32
                cx, cy = x0 + 40 + r, by + bh / 2
                hl = reveal and who.strip() == ans.strip()
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col if hl else NEON)
                D.center_text(d, cx, cy - lf.size * 0.62, who.strip(), lf, BG if hl else WHITE)
                tx = cx + r + 30
            sf, sl = D.fit(said.strip(), FONT, "bold", 44, int(x1 - tx - 30), 2, 28)
            D.text_block(d, (tx, by + (bh - len(sl) * sf.size * 1.3) / 2 + 4), sl, sf, WHITE, spacing=1.3)


def _canvas() -> Image.Image:
    """4:5 캔버스(1080x1350). 릴스에서는 9:16 배경 위 y=230에 붙는다."""
    return D.canvas_from(_bg()).copy()


def reel(canvas: Image.Image) -> Image.Image:
    return D.to_reel(canvas.convert("RGBA"), _bg()).convert("RGB")


def _ring(img, frac: float, sec: int, col: str) -> Image.Image:
    cx, cy, r = RING
    pad = 60
    box = (cx - r - pad, cy - r - pad, cx + r + pad, cy + r + pad)
    crop = img.crop(box).convert("RGBA")
    c = (r + pad, r + pad)
    warn = frac < 0.3
    colr = "#F43F5E" if warn else NEON
    ImageDraw.Draw(crop).ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), outline="#2E1A4F", width=16)
    end = -90 + 360 * max(0.0, frac)

    def arc(dd):
        if frac > 0:
            dd.arc((c[0] - r, c[1] - r, c[0] + r, c[1] + r), -90, end, fill=colr, width=16)

    D.glow(crop, arc, colr, blur=12, strength=2)
    d = ImageDraw.Draw(crop)
    left = max(0, int(math.ceil(sec * frac - 1e-6)))
    f = D.font(FONT, "black", 96 if left < 100 else 76)
    t = str(left)
    d.text((c[0] - f.getlength(t) / 2, c[1] - f.size * 0.72), t, font=f, fill="#FFFFFF" if not warn else "#FFC2CD")
    sf = D.font(FONT, "bold", 22)
    d.text((c[0] - sf.getlength("SEC") / 2, c[1] + 40), "SEC", font=sf, fill=DIM)
    out = img.copy()
    out.paste(crop, box[:2])
    return out


def _handle(d, handle) -> None:
    D.center_text(d, D.W / 2, D.CANVAS_H - 62, handle, D.font(FONT, "bold", 28), DIM)


def intro(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _canvas()
    lv, sec, col = level_of(spec)
    lg = D.logo_circle(logo, 190)
    if lg:
        D.glow(img, lambda d: d.ellipse((D.W / 2 - 99, 46, D.W / 2 + 99, 244), outline=NEON, width=5), NEON, blur=18)
        img.alpha_composite(lg, (D.W // 2 - 95, 50))
    _glow_center(img, 290, "TIME ATTACK", D.font(FONT, "black", 104), NEON_L, blur=22)
    d = ImageDraw.Draw(img)
    key = str(spec.get("level", "EASY")).upper()
    D.center_text(d, D.W / 2, 440, "LEVEL", D.font(FONT, "bold", 38), DIM)
    _glow_center(img, 486, TIERS.get(key, TIERS["EASY"])[0], D.font(FONT, "black", 128), col, blur=26)
    d = ImageDraw.Draw(img)
    D.center_text(d, D.W / 2, 640, tier_label(key, short=True), D.font(FONT, "black", 50), col)
    cat = str(spec.get("category") or KINDS.get(spec.get("kind", ""), ""))
    cf = D.font(FONT, "bold", 34)
    w = cf.getlength(cat) + 60
    d.rounded_rectangle((D.W / 2 - w / 2, 730, D.W / 2 + w / 2, 796), radius=33, outline=NEON, width=3)
    D.center_text(d, D.W / 2, 743, cat, cf, NEON_L)
    D.center_text(d, D.W / 2, 840, f"{sec}초 안에 풀어봐", D.font(FONT, "black", 66), WHITE)
    img = _ring(img, 1.0, sec, col)
    _handle(ImageDraw.Draw(img), handle)
    return img.convert("RGB")


def iq_intro(spec: dict, handle: str, logo: str) -> Image.Image:
    """IQ 테스트 인트로: IQ 130+ TEST / N문제 / 문제당 N초."""
    img = _canvas()
    iq, probs = int(spec.get("iq", 130)), spec.get("problems") or []
    sec = iq_seconds(iq) if not probs else int(probs[0].get("seconds") or iq_seconds(iq))
    lg = D.logo_circle(logo, 160)
    if lg:
        img.alpha_composite(lg, (D.W // 2 - 80, 50))
    key = iq_key(iq)
    name, tiq, _ = TIERS[key]
    col = LEVELS[key][1]
    _glow_center(img, 240, "IQ TEST", D.font(FONT, "black", 96), NEON_L, blur=22)
    _glow_center(img, 350, f"{tiq}{'+' if key == 'EXTREME' else ''}", D.font(FONT, "black", 200), col, blur=30)
    d = ImageDraw.Draw(img)
    D.center_text(d, D.W / 2, 600, f"{name} 테스트 · 문제 {len(probs)}개", D.font(FONT, "black", 56), WHITE)
    D.center_text(d, D.W / 2, 690, f"문제당 {sec}초 · 전부 맞히면 {tier_label(key)}", D.font(FONT, "bold", 36), DIM)
    cats = " · ".join(dict.fromkeys(str(p.get("category") or KINDS.get(p.get("kind", ""), "")) for p in probs))
    cf = D.font(FONT, "bold", 32)
    while cf.getlength(cats) > D.W - 260 and cf.size > 22:
        cf = D.font(FONT, "bold", cf.size - 2)
    w = cf.getlength(cats) + 60
    d.rounded_rectangle((D.W / 2 - w / 2, 776, D.W / 2 + w / 2, 840), radius=32, outline=NEON, width=3)
    D.center_text(d, D.W / 2, 789, cats, cf, NEON_L)
    img = _ring(img, 1.0, sec, NEON)
    _handle(ImageDraw.Draw(img), handle)
    return img.convert("RGB")


def iq_result(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _canvas()
    iq, probs = int(spec.get("iq", 130)), spec.get("problems") or []
    _glow_center(img, 70, "RESULT", D.font(FONT, "black", 104), NEON_L, blur=22)
    d = ImageDraw.Draw(img)
    n = len(probs)
    rh = min(110, 600 / max(1, n))
    top = 240
    for i, p in enumerate(probs):
        y = top + i * rh
        d.rounded_rectangle((110, y, D.W - 110, y + rh - 18), radius=24, fill="#1A1030", outline="#5B3F8C", width=3)
        qf = D.font(FONT, "black", int(min(44, rh * 0.42)))
        mid = y + (rh - 18) / 2
        d.text((150, mid - qf.size * 0.62), f"Q{i + 1}", font=qf, fill=DIM)
        cf = D.font(FONT, "bold", int(min(36, rh * 0.34)))
        d.text((280, mid - cf.size * 0.62), str(p.get("category") or KINDS.get(p.get("kind", ""), "")), font=cf, fill=WHITE)
        af = D.font(FONT, "black", int(min(50, rh * 0.46)))
        a = str(p.get("answer", ""))
        d.text((D.W - 150 - af.getlength(a), mid - af.size * 0.62), a, font=af, fill=IQ_COLOR)
    y = top + n * rh + 40
    keys = list(TIERS)
    at = keys.index(iq_key(iq))
    rows = [(max(0, n - k), keys[at - k]) for k in range(min(3, at + 1)) if n - k > 0]
    for k, (cnt, key) in enumerate(rows):
        D.center_text(d, D.W / 2, y + k * 68, f"{cnt}개 정답  →  {tier_label(key)}",
                      D.font(FONT, "black" if k == 0 else "bold", 44 if k == 0 else 36), LEVELS[key][1] if k == 0 else WHITE)
    D.center_text(d, D.W / 2, D.CANVAS_H - 130, "재미로 보는 기준 · 자세한 풀이는 본문에", D.font(FONT, "bold", 30), DIM)
    _handle(d, handle)
    return img.convert("RGB")


def iq_sub(spec: dict, i: int) -> dict:
    """IQ 테스트의 i번째 문제를 일반 문제 spec으로 (머리 배지: IQ 130+ · 2/5)."""
    probs = spec.get("problems") or []
    p = dict(probs[i])
    p["iq"] = spec.get("iq", 130)
    p["badge"] = f"{tier_label(iq_key(p['iq']))}  ·  {i + 1}/{len(probs)}"
    return p


def problem(spec: dict, handle: str, logo: str, reveal: bool = False, **kw) -> Image.Image:
    img = _canvas()
    d = ImageDraw.Draw(img)
    lv, sec, col = level_of(spec)
    _header(img, d, spec, handle, logo)
    q = str(spec.get("question", "") or "?에 들어갈 답은")
    qf, ql = D.fit("Q. " + q, FONT, "black", 58, D.W - 140, 2, 36)
    D.text_block(d, (70, 150), ql, qf, WHITE, spacing=1.22)
    _problem(img, spec, reveal, **kw)
    d = ImageDraw.Draw(img)
    if reveal:
        ans = str(spec.get("answer", ""))
        D.center_text(d, D.W / 2, 925, "정답", D.font(FONT, "bold", 38), DIM)
        af = D.font(FONT, "black", 120)
        while af.getlength(ans) > D.W - 220 and af.size > 50:
            af = D.font(FONT, "black", af.size - 8)
        _glow_center(img, 975, ans, af, col, blur=24)
        d = ImageDraw.Draw(img)
        ex = str(spec.get("explain", ""))
        ef, el = D.fit(ex, FONT, "bold", 38, D.W - 240, 2, 28)
        D.text_block(d, (120, 1125), el, ef, NEON_L, spacing=1.35, align="center", width=D.W - 240)
        D.center_text(d, D.W / 2, D.CANVAS_H - 112, "자세한 풀이는 본문에", D.font(FONT, "bold", 26), DIM)
    _handle(d, handle)
    return img


def _level_key(spec: dict) -> str:
    return iq_key(spec["iq"]) if spec.get("iq") else str(spec.get("level", "EASY")).upper()


def prep(spec: dict) -> dict:
    """새 문제 유형: 정답 자동 계산·검산, 플래시 암산은 연산 개수에 맞춰 제한시간."""
    if not spec or spec.get("mode") == "iq":
        return spec
    puzzles.normalize(spec)
    if spec.get("kind") == "flash":
        step, think = puzzles.flash_timing(spec, _level_key(spec))
        spec["seconds"] = int(math.ceil(len(puzzles.flash_chain(spec)) * step + think))
    return spec


class TimeAttackConcept(SpecConcept):
    name = "timeattack"
    description = "난이도별 타이머 두뇌 문제 릴스 (EASY 10초 ~ EXTREME 60초)"
    sample_file = "timeattack.json"
    REEL_VER = "3"
    SYSTEM, USER, MANUAL_USER = prompts.SYSTEM, prompts.USER, prompts.MANUAL_USER

    def prompt_vars(self, count: int, topic: str) -> dict:
        lv = self.account.options.get("levels") or list(LEVELS)
        mix = " (HARD·EXTREME 위주, EASY·NORMAL은 간간이)" if len(lv) == len(LEVELS) else " 중에서"
        return {"levels": ", ".join(f"{x}({tier_label(x)}) {LEVELS[x][0]}초" for x in lv if x in LEVELS) + mix}

    def post_from(self, pid: str, d: dict) -> Post:
        spec = d.get("spec") or {}
        for sp in [spec] + list(spec.get("problems") or []):
            prep(sp)
        p = super().post_from(pid, d)
        lv, sec, _ = level_of(p.extra["spec"])
        p.category = lv.split(" · ")[0]
        p.subline = f"{sec}초"
        return p

    # ---------- IQ 테스트 (기존 생성과 별도) ----------
    def iq_test(self, iq: int = 135, n: int = 5, topic: str = "") -> list[Post]:
        """목표 IQ 수준의 문제 n개를 릴스 1편으로 묶는다. API 1회."""
        from instagen.concepts.spec_base import SAMPLES
        from instagen.core.models import load_json

        if self.sample:
            items = load_json(SAMPLES / "timeattack_iq.json")["posts"]
        else:
            self.log(f"IQ {iq}+ 테스트 문제 {n}개 작성 중… (API 1회)")
            recent = "\n".join(f"- {r}" for r in self._recent()) or "- (없음)"
            items = self._llm_posts(prompts.IQ_USER.format(iq=iq, n=n, sec=iq_seconds(iq), tier=tier_label(iq_key(iq)),
                                                           topic=topic or "(자유)",
                                                           recent=recent), False)[:1]
        posts = self.load()
        for d in items:
            spec = d.setdefault("spec", {})
            spec["mode"], spec["iq"] = "iq", int(spec.get("iq") or iq)
            for pr in spec.get("problems") or []:
                pr.setdefault("seconds", iq_seconds(spec["iq"]))
            spec.setdefault("title", f"{tier_label(iq_key(spec['iq']))} 테스트")
            p = self.post_from(f"{len(posts) + 1:02d}", d)
            p.category, p.subline = tier_label(iq_key(spec["iq"])), f"{len(spec.get('problems') or [])}문제"
            posts.append(p)
        self.save(posts)
        return posts

    @staticmethod
    def is_iq(post: Post) -> bool:
        return post.extra.get("spec", {}).get("mode") == "iq"

    def filter_items(self, items: list[dict], recent: list[str]) -> list[dict]:
        """정답이 하나로 딱 떨어지지 않는 문제(코드 검산 실패)는 버린다."""
        ok = []
        for d in items:
            spec = d.get("spec") or {}
            try:
                for sp in [spec] + list(spec.get("problems") or []):
                    prep(sp)
                ok.append(d)
            except (puzzles.PuzzleError, KeyError, TypeError, ValueError) as e:
                self.log(f"검산 실패로 1개 뺐어요: {d.get('title', '')} ({e})")
        return super().filter_items(ok, recent)

    def dedupe_keys(self, post: dict) -> list[str]:
        spec = post.get("extra", {}).get("spec", {}) if "extra" in post else post.get("spec", {})
        if spec.get("mode") == "iq":
            return [" ".join(str(x) for x in (p.get("items") or p.get("lines") or p.get("rows") or [p.get("title", "")]))
                    for p in spec.get("problems") or []]
        return super().dedupe_keys(post)

    def reel_version(self) -> str:
        return f"{super().reel_version()}-{self.account.options.get('bg', 'minimal')}"

    def card_paths(self, post: Post) -> list[Path]:
        if self.is_iq(post):
            n = len(post.extra["spec"].get("problems") or [])
            return [self.card_path(post, k) for k in range(1, 2 * n + 3)]
        return [self.card_path(post, k) for k in (1, 2, 3)]

    def frames(self, post: Post):
        set_bg_style(self.account.options.get("bg", "minimal"))
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        if self.is_iq(post):
            out = [iq_intro(spec, h, lg)]
            for i in range(len(spec.get("problems") or [])):
                sub = iq_sub(spec, i)
                _, sec, col = level_of(sub)
                out += [_ring(problem(sub, h, lg), 1.0, sec, col), problem(sub, h, lg, reveal=True)]
            return out + [iq_result(spec, h, lg)]
        lv, sec, col = level_of(spec)
        return [intro(spec, h, lg), _ring(problem(spec, h, lg), 1.0, sec, col), problem(spec, h, lg, reveal=True)]

    def scenes(self, post: Post):
        set_bg_style(self.account.options.get("bg", "minimal"))
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        if self.is_iq(post):
            sc = [(3.0, reel(iq_intro(spec, h, lg)))]
            for i in range(len(spec.get("problems") or [])):
                sub = iq_sub(spec, i)
                sc += self._problem_scenes(sub, h, lg)
            return sc + [(5.0, reel(iq_result(spec, h, lg)))]
        return [(2.5, reel(intro(spec, h, lg)))] + self._problem_scenes(spec, h, lg)

    def _problem_scenes(self, spec, h, lg):
        lv, sec, col = level_of(spec)
        base = problem(spec, h, lg)
        cache: dict[int, Image.Image] = {}

        def tick(t: float) -> Image.Image:
            k = int(t * sec * 10)  # 0.1초 단위로만 다시 그림
            if k not in cache:
                cache.clear()
                cache[k] = reel(_ring(base, 1 - k / (sec * 10), sec, col))
            return cache[k]

        kind = spec.get("kind")
        if kind == "cubes":  # 타이머 동안 큐브를 왼쪽→오른쪽으로 천천히 360° 회전 (20초에 한 바퀴)
            base = problem(spec, h, lg, angle=None)
            period = min(float(sec), 20.0)
            box = (PANEL[0] + 20, PANEL[1] + 20, PANEL[2] - 20, PANEL[3] - 20)

            def tick(t: float) -> Image.Image:  # noqa: F811
                el = t * sec
                img = base.copy()
                puzzles.render_cubes(img, spec, box, col, False, 30.0 - 360.0 * el / period)
                return reel(_ring(img, 1 - el / sec, sec, col))
        elif kind == "flash":  # 숫자와 연산이 하나씩 지나가고, 마지막 '= ?'
            step, _ = puzzles.flash_timing(spec, _level_key(spec))
            n = len(puzzles.flash_chain(spec))
            bases: dict[int, Image.Image] = {}

            def tick(t: float) -> Image.Image:  # noqa: F811
                el = t * sec
                k = min(int(el / step), n)
                if k not in bases:
                    bases[k] = problem(spec, h, lg, step=k)
                kk = (k, int(el * 10))
                if kk not in cache:
                    cache.clear()
                    cache[kk] = reel(_ring(bases[k], 1 - el / sec, sec, col))
                return cache[kk]
        return [(float(sec), tick), (5.0, reel(problem(spec, h, lg, reveal=True)))]
