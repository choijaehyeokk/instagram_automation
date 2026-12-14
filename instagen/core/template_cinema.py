"""자기계발 계정용 '시네마' 레이아웃.

- cinema: 흑백 사진 한 장 + 화면 가운데 명조체 문장. 명언이면 영어 원문 / 한국어 / 출처 3단.
- split:  표지를 위·아래 두 장면으로 나누고, 장면마다 문장 한 줄씩 (1줄은 상황, 2줄은 반전).
- black:  사진 없이 검은 배경 + 가운데 한글 문장. 문장 릴스(10장 안팎)용.
내용 카드(slides)는 같은 톤으로 한 장에 한 줄씩 이어진다.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from instagen.core.fonts import font
from instagen.core.models import ImageAsset
from instagen.core.render import CANVAS, noir, open_cover, placeholder, wrap


def _rgb(c: str, default=(255, 255, 255)):
    try:
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError):
        return default


_ctx = threading.local()


def _sw(fnt) -> int:
    """text_stroke 단계(0~3) → 글자 크기에 비례한 외곽선 두께 (같은 색으로 칠해 굵어 보이게)."""
    level = getattr(_ctx, "stroke", 0) or 0
    return max(0, round(fnt.size * 0.014 * level))


def _set_stroke(s) -> None:
    _ctx.stroke = int(getattr(s, "text_stroke", 0) or 0)


def _photo(image: ImageAsset | None, size: tuple[int, int], seed: int, mean: float, focus_y: float = 0.4) -> Image.Image:
    if image and image.path and Path(image.path).exists():
        img = noir(open_cover(image.path, size=size, focus_y=focus_y), target_mean=mean, vignette=0.6, grain=14)
    else:
        img = placeholder(size, seed=seed)
    return img


def _fade_bottom(img: Image.Image, start: float = 0.45) -> Image.Image:
    """아래로 갈수록 검게 (인물 사진 아래에 문장을 얹을 자리)."""
    w, h = img.size
    grad = Image.new("L", (1, h), 0)
    y0 = int(h * start)
    for y in range(y0, h):
        grad.putpixel((0, y), min(255, int(255 * ((y - y0) / (h - y0)) ** 0.8 * 0.92)))
    return Image.composite(Image.new("RGB", img.size), img, grad.resize((w, h)))


def _shadow_text(img: Image.Image, xy, text: str, fnt, fill, blur: int = 10) -> None:
    """글자 뒤에 부드러운 그림자 (사진이 밝아도 읽히게)."""
    layer = Image.new("L", img.size, 0)
    sw = _sw(fnt)
    ImageDraw.Draw(layer).text(xy, text, font=fnt, fill=200, stroke_width=sw, stroke_fill=200)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.paste(Image.new("RGB", img.size, (0, 0, 0)), (0, 0), layer)
    ImageDraw.Draw(img).text(xy, text, font=fnt, fill=fill, stroke_width=sw, stroke_fill=fill)


def _centered(img: Image.Image, lines: list[str], fnt, cy: float, fill, gap: float = 1.42, x0: int = 0,
              width: int = 0) -> tuple[int, int]:
    """가운데 정렬로 여러 줄을 cy 기준 세로 중앙에 그린다. (top, bottom) 반환."""
    width = width or img.width
    asc, desc = fnt.getmetrics()
    lh = int((asc + desc) * gap)
    total = lh * (len(lines) - 1) + asc + desc
    y = int(cy - total / 2)
    top = y
    for ln in lines:
        x = x0 + (width - fnt.getlength(ln)) / 2
        _shadow_text(img, (x, y), ln, fnt, fill)
        y += lh
    return top, top + total


def _fit(text: str, kind: str, max_w: int, max_lines: int, start: int, minimum: int):
    parts = [p for p in text.split("\n") if p.strip()]
    # 작업자가 나눈 줄바꿈을 그대로 지킬 수 있으면 그 크기를 쓴다 (어색한 줄넘김 방지)
    for size in range(start, max(minimum, int(start * 0.72)) - 1, -2):
        f = font(kind, size)
        if all(f.getlength(p) <= max_w for p in parts):
            return f, parts
    size = start
    while size >= minimum:
        f = font(kind, size)
        lines = [ln for part in text.split("\n") for ln in wrap(part, f, max_w)]
        if len(lines) <= max_lines:
            return f, lines
        size -= 4
    f = font(kind, minimum)
    return f, [ln for part in text.split("\n") for ln in wrap(part, f, max_w)][:max_lines]


def _footer(img: Image.Image, s, brand: str, accent) -> None:
    w, h = img.size
    d = ImageDraw.Draw(img)
    if s.logo_path and Path(s.logo_path).exists():
        logo = Image.open(s.logo_path).convert("RGBA")
        logo.thumbnail((200, 48))
        img.paste(logo, ((w - logo.width) // 2, h - 96), logo)
        return
    if not brand:
        return
    f = font("serif_body", 30)
    text = brand.lstrip("@")
    tw = f.getlength(text)
    d.text(((w - tw) / 2, h - 92), text, font=f, fill=(150, 150, 150))
    d.rectangle((w // 2 - 14, h - 112, w // 2 + 14, h - 110), fill=accent)


def _clean(t: str) -> str:
    return (t or "").replace("*", "").strip()


def render_black(text: str, s, out_path: Path, *, brand: str = "") -> Path:
    """검은 배경 + 화면 정가운데 한글 문장 (따옴표 포함)."""
    _set_stroke(s)
    w, h = CANVAS
    img = Image.new("RGB", CANVAS, _rgb(s.bg_color, (0, 0, 0)) if s.bg_color else (0, 0, 0))
    accent = _rgb(s.accent, (149, 131, 114))
    body = _clean(text)
    if body and not body.startswith(("“", '"')):
        body = f"“{body}”"
    f, lines = _fit(body, "serif_title", w - s.margin * 2 - 40, 5, min(s.headline_size, 80), 40)
    d = ImageDraw.Draw(img)
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * 1.5)
    y = int(h * 0.5 - (lh * (len(lines) - 1) + asc + desc) / 2)
    for ln in lines:
        c = _rgb(s.text_color)
        d.text(((w - f.getlength(ln)) / 2, y), ln, font=f, fill=c, stroke_width=_sw(f), stroke_fill=c)
        y += lh
    _footer(img, s, brand, accent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def render_cover(post, s, out_path: Path, *, brand: str = "", seed: int = 1) -> Path:
    if s.layout == "black":
        return render_black(post.headline, s, out_path, brand=brand)
    _set_stroke(s)
    w, h = CANVAS
    accent = _rgb(s.accent, (149, 131, 114))
    text_c, sub_c = _rgb(s.text_color), _rgb(s.sub_color, (170, 170, 170))
    head = _clean(post.headline)
    lines = [ln for ln in head.split("\n") if ln.strip()]
    extra = post.extra or {}
    max_w = w - s.margin * 2

    if s.layout == "split" and len(lines) >= 2 and not extra.get("author"):
        half = h // 2
        top = _photo(post.image, (w, half), seed, s.brightness or 62, focus_y=0.35)
        panel = extra.get("panel_image") or {}
        bottom = _photo(ImageAsset(**panel) if panel else post.image, (w, h - half), seed + 7,
                        s.brightness or 58, focus_y=0.75 if not panel else 0.4)
        img = Image.new("RGB", CANVAS)
        img.paste(top, (0, 0))
        img.paste(bottom, (0, half))
        ImageDraw.Draw(img).line((0, half, w, half), fill=(0, 0, 0), width=4)
        first, rest = lines[0], " ".join(lines[1:])
        f1, l1 = _fit(first, "serif_title", max_w, 2, min(s.headline_size, 64), 40)
        f2, l2 = _fit(rest, "serif_title", max_w, 2, f1.size, 40)
        f = font("serif_title", min(f1.size, f2.size))
        _centered(img, l1, f, half * 0.56, text_c)
        _centered(img, l2, f, half + (h - half) * 0.5, text_c)
    else:
        portrait = bool(extra.get("source_photo"))   # 명언을 한 인물·작품 사진: 위쪽은 사진, 문장은 아래쪽
        img = _photo(post.image, CANVAS, seed, s.brightness or (66 if portrait else 58), focus_y=0.28 if portrait else 0.4)
        img = Image.blend(img, Image.new("RGB", CANVAS), 0.12)
        if portrait:
            img = _fade_bottom(img, start=0.42)
        quote_en = _clean(extra.get("quote_en", ""))
        author = extra.get("author", "")
        f_main, main_lines = _fit(head, "serif_title", max_w, 4, min(s.headline_size + 8, 84), 44)
        if quote_en or author:
            f_en, en_lines = _fit(f"“{quote_en}”", "serif_body", max_w, 3, 44, 30) if quote_en else (None, [])
            asc, desc = f_main.getmetrics()
            main_h = int((asc + desc) * 1.32) * len(main_lines)
            cy = h * (0.72 if portrait else 0.5)
            if en_lines:
                _, en_bot = _centered(img, en_lines, f_en, cy - main_h / 2 - 70, sub_c, 1.3)
                _, bot = _centered(img, main_lines, f_main, max(cy, en_bot + 40 + main_h / 2), text_c, 1.32)
            else:
                _, bot = _centered(img, main_lines, f_main, cy, text_c, 1.32)
            src = author or _clean(post.subline)
            if src:
                _centered(img, [src], font("serif_body", 34), bot + 70, sub_c)
        else:
            _, bot = _centered(img, main_lines, f_main, h * 0.5, text_c, 1.42)
            if post.subline:
                _centered(img, [_clean(post.subline)], font("serif_body", 34), bot + 64, sub_c)
    _footer(img, s, brand, accent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def render_line_slide(post, slide, n: int, s, out_path: Path, *, brand: str = "") -> Path:
    """내용 카드: 사진 한 장 + 가운데 한 줄 (문장이 장마다 이어진다)."""
    if s.layout == "black":
        return render_black(slide.title or slide.body, s, out_path, brand=brand)
    _set_stroke(s)
    w, h = CANVAS
    accent = _rgb(s.accent, (149, 131, 114))
    text_c, sub_c = _rgb(s.text_color), _rgb(s.sub_color, (170, 170, 170))
    image = slide.image if slide.image.path else post.image
    img = _photo(image, CANVAS, n * 13, s.brightness or 55, focus_y=0.45 if slide.image.path else 0.7)
    img = Image.blend(img, Image.new("RGB", CANVAS), 0.12)
    max_w = w - s.margin * 2
    text = _clean(slide.title or slide.body)
    f, lines = _fit(text, "serif_title", max_w, 4, min(s.headline_size + 4, 76), 40)
    _, bot = _centered(img, lines, f, h * 0.5, text_c, 1.42)
    if slide.title and slide.body:
        f_b, b_lines = _fit(_clean(slide.body), "serif_body", max_w, 6, 36, 28)
        _centered(img, b_lines, f_b, bot + 60 + len(b_lines) * 24, sub_c, 1.5)
    _footer(img, s, brand, accent)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path
