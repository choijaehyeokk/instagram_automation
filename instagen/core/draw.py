"""데이터·퀴즈·타임어택 계정이 같이 쓰는 그리기 도구 (그라데이션, 둥근 상자, 줄바꿈, 가운데 글자)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from instagen.core import fonts

W, H = 1080, 1920


def rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def mix(a, b, t: float):
    a, b = (rgb(a) if isinstance(a, str) else a), (rgb(b) if isinstance(b, str) else b)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font(key: str, weight: str, size: int) -> ImageFont.FreeTypeFont:
    """카탈로그 폰트를 굵기(black/bold/regular)로 직접 고른다. 없으면 fonts 기본 대체."""
    hit = fonts._catalog_file(key, weight)  # noqa: SLF001
    if hit:
        return fonts._load(hit[0], size, hit[1])  # noqa: SLF001
    kind = {"black": "heavy", "bold": "bold"}.get(weight, "regular")
    return fonts.font(kind, size)


def vgradient(size, top, bottom) -> Image.Image:
    w, h = size
    col = Image.new("RGB", (1, h))
    for y in range(h):
        col.putpixel((0, y), mix(top, bottom, y / max(1, h - 1)))
    return col.resize((w, h))


def hgradient(size, left, right) -> Image.Image:
    w, h = size
    row = Image.new("RGB", (w, 1))
    for x in range(w):
        row.putpixel((x, 0), mix(left, right, x / max(1, w - 1)))
    return row.resize((w, h))


def paste_gradient_rounded(img: Image.Image, box, left, right, radius: int) -> None:
    x0, y0, x1, y1 = [int(v) for v in box]
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    g = hgradient((x1 - x0, y1 - y0), left, right)
    m = Image.new("L", g.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, g.size[0] - 1, g.size[1] - 1), radius=min(radius, (y1 - y0) // 2), fill=255)
    img.paste(g, (x0, y0), m)


def shadow(img: Image.Image, box, radius: int = 28, blur: int = 24, color=(13, 43, 85), alpha: int = 40, dy: int = 10) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0 + dy, x1, y1 + dy), radius=radius, fill=(*color, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer) if img.mode == "RGBA" else img.paste(layer, (0, 0), layer)


def glow(img: Image.Image, draw_fn, color, blur: int = 18, strength: int = 2) -> None:
    """draw_fn(ImageDraw)로 그린 모양에 네온 빛번짐을 입힌다."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    halo = layer.filter(ImageFilter.GaussianBlur(blur))
    for _ in range(strength):
        img.alpha_composite(halo) if img.mode == "RGBA" else img.paste(halo, (0, 0), halo)
    img.alpha_composite(layer) if img.mode == "RGBA" else img.paste(layer, (0, 0), layer)


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    """한글은 글자 단위, 공백은 단어 단위로 줄바꿈. 명시적 줄바꿈은 지킨다."""
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split(" "):
            cand = f"{line} {word}".strip() if line else word
            if f.getlength(cand) <= width:
                line = cand
                continue
            if line:
                out.append(line)
            line = ""
            for ch in word:
                if f.getlength(line + ch) > width and line:
                    out.append(line)
                    line = ""
                line += ch
        out.append(line)
    return out


def fit(text: str, key: str, weight: str, max_size: int, width: int, max_lines: int, min_size: int = 26):
    size = max_size
    while size > min_size:
        f = font(key, weight, size)
        lines = wrap(text, f, width)
        if len(lines) <= max_lines:
            return f, lines
        size -= 2
    f = font(key, weight, min_size)
    return f, wrap(text, f, width)[:max_lines]


def text_block(d: ImageDraw.ImageDraw, xy, lines, f, fill, spacing: float = 1.32, align: str = "left", width: int = 0) -> int:
    """여러 줄 글자를 그리고 끝난 y를 돌려준다."""
    x, y = xy
    lh = int(f.size * spacing)
    for ln in lines:
        lx = x
        if align == "center":
            lx = x + (width - f.getlength(ln)) / 2
        elif align == "right":
            lx = x + width - f.getlength(ln)
        d.text((lx, y), ln, font=f, fill=fill)
        y += lh
    return y


def center_text(d: ImageDraw.ImageDraw, cx: float, y: float, text: str, f, fill, **kw) -> None:
    d.text((cx - f.getlength(text) / 2, y), text, font=f, fill=fill, **kw)


def logo_circle(path: str, size: int) -> Image.Image | None:
    if not path or not Path(path).exists():
        return None
    im = Image.open(path).convert("RGBA")
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width + s) // 2, (im.height + s) // 2)).resize((size, size))
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).ellipse((0, 0, size - 1, size - 1), fill=255)
    im.putalpha(m)
    return im


def fmt_num(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if f == int(f):
        return f"{f:,.0f}"
    return f"{f:,.2f}".rstrip("0").rstrip(".")


# ---------- 릴스 세이프존 ----------
# 모든 화면은 피드 게시물과 같은 4:5 캔버스(1080x1350)에 그린다.
# 릴스에서는 이 캔버스를 9:16 화면의 y=230 위치에 놓는다 → 230~1580.
# - 위 ~230px(상태바·릴스 탭), 아래 ~340px(계정명·캡션)을 비운다.
# - 프로필 그리드 미리보기(가운데 3:4, y 240~1680) 안에 캔버스가 다 들어간다.
# - 오른쪽 아래 좋아요·댓글 버튼(x 960 이상, y 1150 이상) 자리는 각 화면에서 비워 둔다.
CANVAS_H = 1350
REEL_Y = 230


def canvas_from(full_bg: Image.Image) -> Image.Image:
    """9:16 배경에서 캔버스 자리만 잘라 그 위에 그린다 (붙였을 때 이음새가 안 보이게)."""
    return full_bg.crop((0, REEL_Y, W, REEL_Y + CANVAS_H))


def to_reel(canvas: Image.Image, full_bg: Image.Image) -> Image.Image:
    out = full_bg.copy().convert(canvas.mode)
    out.paste(canvas, (0, REEL_Y))
    return out
