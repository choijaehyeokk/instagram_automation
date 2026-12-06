"""자기계발 카드 렌더링: 흑백 처리한 사진 + 검정 톤 + 굵은 흰 글씨."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from instagen.concepts.mindset.post_types import BY_KEY
from instagen.config import settings
from instagen.core.fonts import font
from instagen.core.models import Post
from instagen.core.render import (CANVAS, bottom_gradient, top_gradient, draw_lines, fit_text, noir, open_cover, placeholder,
                                  text_block_height)

WHITE = (245, 245, 245)
GREY = (160, 160, 160)
MARGIN = 84


def render_post(post: Post, out_path: Path, seed: int = 0) -> Path:
    t = BY_KEY.get(post.category)
    layout = (post.extra or {}).get("layout") or (t.layout if t else "center")
    w, h = CANVAS

    if post.image.path:
        img = noir(open_cover(post.image.path, focus_y=0.35), target_mean=45 if layout == "center" else 58)
    else:
        img = placeholder(seed=seed)  # 사진이 없을 때는 이미 어두운 질감 배경
    if layout == "center":
        img = Image.blend(img, Image.new("RGB", CANVAS), 0.2)
    else:
        img = bottom_gradient(img, start=0.3, max_alpha=245)
    img = top_gradient(img, end=0.18, max_alpha=170)
    d = ImageDraw.Draw(img)

    # 상단 라벨 + 브랜드
    f_label = font("bold", 26)
    label = t.label if t else (post.category or "").upper()
    _spaced(d, (MARGIN, 72), label, f_label, GREY, spacing=6)
    f_brand = font("regular", 24)
    d.text((w - MARGIN - f_brand.getlength(settings.brand_mindset), 74), settings.brand_mindset, font=f_brand, fill=GREY)

    max_w = w - MARGIN * 2
    author = (post.extra or {}).get("author", "")
    sub = f"— {author}" if author else post.subline

    if layout == "center":
        f_q, lines = fit_text(post.headline, lambda s: font("bold", s), max_w, 4, 78, 52)
        block = text_block_height(lines, f_q, 1.38)
        y = (h - block) // 2 - 30
        d.rectangle((w // 2 - 30, y - 60, w // 2 + 30, y - 56), fill=WHITE)
        y = draw_lines(d, lines, f_q, MARGIN, y, WHITE, line_gap=1.38, align="center", width=max_w, shadow=True)
        if sub:
            f_s = font("regular", 32)
            draw_lines(d, [sub], f_s, MARGIN, y + 36, GREY, align="center", width=max_w)

    elif layout == "keyword":
        kw = (post.extra or {}).get("keyword") or ""
        f_q, lines = fit_text(post.headline, lambda s: font("bold", s), max_w, 3, 64, 46)
        q_h = text_block_height(lines, f_q, 1.36)
        bottom = h - 110
        y_q = bottom - q_h - (60 if sub else 0)
        if kw:
            f_kw, kw_lines = fit_text(kw, lambda s: font("bold", s), max_w, 1, 220, 120)
            kw_h = text_block_height(kw_lines, f_kw, 1.0)
            y_kw = y_q - kw_h - 40
            draw_lines(d, kw_lines, f_kw, MARGIN - 6, y_kw, (255, 255, 255), line_gap=1.0)
        d.rectangle((MARGIN, y_q - 18, MARGIN + 90, y_q - 12), fill=WHITE)
        y = draw_lines(d, lines, f_q, MARGIN, y_q + 10, WHITE, line_gap=1.36, shadow=True)
        if sub:
            draw_lines(d, [sub], font("regular", 30), MARGIN, y + 18, GREY)

    else:  # bottom
        f_q, lines = fit_text(post.headline, lambda s: font("bold", s), max_w, 4, 76, 50)
        q_h = text_block_height(lines, f_q, 1.34)
        bottom = h - 120
        y = bottom - q_h - (56 if sub else 0)
        d.rectangle((MARGIN, y - 40, MARGIN + 6, y - 40 + q_h + 20), fill=WHITE)
        y = draw_lines(d, lines, f_q, MARGIN + 34, y - 30, WHITE, line_gap=1.34, shadow=True)
        if sub:
            draw_lines(d, [sub], font("regular", 30), MARGIN + 34, y + 20, GREY)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _spaced(d: ImageDraw.ImageDraw, xy, text: str, fnt, fill, spacing: int = 4) -> None:
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=fnt, fill=fill)
        x += fnt.getlength(ch) + spacing
