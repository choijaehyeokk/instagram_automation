"""뉴스 매거진 카드 렌더링: 실사진 풀블리드 + 하단 요약 자막."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PIL import ImageDraw

from instagen.config import settings
from instagen.core.fonts import font
from instagen.core.models import Post
from instagen.core.render import (CANVAS, bottom_gradient, draw_lines, fit_text, open_cover, placeholder,
                                  text_block_height, top_gradient)

ACCENT = (255, 214, 10)   # 포인트 컬러 (노랑)
WHITE = (255, 255, 255)
SOFT = (225, 225, 225)
MARGIN = 72

_WEEKDAY = "월화수목금토일"


def render_post(post: Post, index: int, total: int, date: str, out_path: Path) -> Path:
    w, h = CANVAS
    if post.image.path:
        img = open_cover(post.image.path, focus_y=0.4)
    else:
        img = placeholder(seed=index)
    img = top_gradient(img)
    img = bottom_gradient(img, start=0.38)
    d = ImageDraw.Draw(img)

    # 상단: 브랜드 / 날짜 / 순번
    f_small = font("bold", 30)
    d.text((MARGIN, 64), settings.brand_news, font=f_small, fill=WHITE)
    dt = datetime.strptime(date, "%Y-%m-%d")
    date_txt = f"{dt.month}.{dt.day} ({_WEEKDAY[dt.weekday()]})"
    num = f"{index:02d}/{total:02d}"
    right = f"{date_txt}   {num}"
    d.text((w - MARGIN - f_small.getlength(right), 64), right, font=f_small, fill=WHITE)

    # 하단 텍스트 블록 (아래에서 위로 쌓기)
    max_w = w - MARGIN * 2
    f_head, head_lines = fit_text(post.headline, lambda s: font("bold", s), max_w, 3, 88, 60)
    f_sub = font("regular", 36)
    sub_lines = fit_text(post.subline, lambda s: font("regular", s), max_w, 2, 36, 28)[1] if post.subline else []
    f_cat = font("bold", 30)

    credit = post.image.credit_line()
    f_credit = font("regular", 20)
    bottom = h - 64 - (34 if credit else 0)

    sub_h = text_block_height(sub_lines, f_sub, 1.35) if sub_lines else 0
    head_h = text_block_height(head_lines, f_head, 1.22)
    y = bottom - sub_h - (28 if sub_lines else 0) - head_h - 34 - 54

    # 분야 태그 (노란 pill)
    cat = post.category or "NEWS"
    pad_x = 20
    tw = f_cat.getlength(cat)
    d.rounded_rectangle((MARGIN, y, MARGIN + tw + pad_x * 2, y + 54), radius=27, fill=ACCENT)
    d.text((MARGIN + pad_x, y + 9), cat, font=f_cat, fill=(20, 20, 20))
    y += 54 + 34

    y = draw_lines(d, head_lines, f_head, MARGIN, y, WHITE, line_gap=1.22, shadow=True)
    if sub_lines:
        d.rectangle((MARGIN, y + 6, MARGIN + 60, y + 11), fill=ACCENT)
        y += 28
        draw_lines(d, sub_lines, f_sub, MARGIN, y, SOFT, line_gap=1.35)

    if credit:
        d.text((w - MARGIN - f_credit.getlength(credit[:90]), h - 52), credit[:90], font=f_credit, fill=(170, 170, 170))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path
