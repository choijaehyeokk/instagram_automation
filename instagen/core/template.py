"""계정별 디자인 템플릿.

StyleSpec 하나가 카드 한 장의 디자인을 결정한다. 계정 설정(account.json)의 style에 저장되고,
레퍼런스 캡쳐를 분석하면 Claude가 이 필드들을 채워준다. 화면에서 직접 수정도 가능.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from instagen.core.fonts import font
from instagen.core.models import Post
from instagen.core.render import (CANVAS, bottom_gradient, draw_lines, fit_text, noir, open_cover, placeholder,
                                  text_block_height, top_gradient, wrap)

LAYOUTS = {
    "sense": "센스 카드뉴스 6장 (표지 훅·30초 요약·숫자 그래픽·스토리·비교·한 줄)",
    "trend": "메인 사진 + 하이라이트 헤드라인 (트렌드 뉴스형)",
    "news_caption": "메인 사진 + 배지 + 3줄 자막",
    "photo_bottom": "사진 꽉 채우기 + 하단 자막 (뉴스형)",
    "cinema": "흑백 사진 + 가운데 명조 문장 (명언형)",
    "split": "위·아래 두 장면 + 한 줄씩 (반전형)",
    "black": "검은 배경 + 가운데 한글 문장 (문장 릴스)",
    "center": "가운데 문장",
    "bottom": "하단 굵은 문장 + 세로 라인",
    "keyword": "큰 키워드 + 문장",
}
TREATMENTS = {"color": "원본 색감", "grayscale": "흑백", "noir": "흑백 + 어둡게 + 비네팅"}
_WEEKDAY = "월화수목금토일"


@dataclass
class StyleSpec:
    layout: str = "photo_bottom"
    treatment: str = "color"
    brightness: int = 0              # noir 목표 평균 밝기(0이면 레이아웃 기본값)
    overlay: float = 0.0             # 전체 검정 덮개 0~0.8
    bottom_shade: bool = True        # 하단 그라데이션
    accent: str = "#FFD60A"
    text_color: str = "#FFFFFF"
    sub_color: str = "#E1E1E1"
    headline_size: int = 88          # 최대 글자 크기 (자동 축소)
    headline_max_lines: int = 3
    font: str = "bold"               # (구버전 호환) bold / serif
    font_title: str = "pretendard"   # 제목 폰트 (core/font_catalog.py 키)
    font_body: str = "pretendard"    # 본문 폰트
    align: str = "left"              # left / center
    show_category: bool = True       # 분야 태그(pill)
    show_label: bool = False         # 상단 영문 라벨 (DISCIPLINE 등)
    show_index: bool = True          # 01/10
    show_date: bool = True
    show_credit: bool = True
    margin: int = 72
    bg_mode: str = "photo"           # photo(사진) / solid(단색)
    bg_color: str = "#0F172A"        # 단색 배경색 / 테마색
    body_overlay: float = 0.68       # 내용 카드 배경 어둡기 0~0.9 (가독성)
    logo_path: str = ""              # 로고 이미지 (없으면 계정명 텍스트)
    logo_pos: str = "left"           # left / center / right
    show_swipe: bool = True          # 표지/내용 카드 하단 'Swipe →'
    badge_text: str = "NEWS"         # 뉴스 매거진형 배지 (빈 값이면 숨김)
    badge_color: str = "#E11D2A"
    line_colors: list[str] = field(default_factory=lambda: ["#FFFFFF", "#FFE500", "#FFFFFF"])  # 자막 줄별 색
    photo_ratio: float = 0.62        # 뉴스 매거진형: 사진이 또렷하게 보이는 위쪽 비율
    notes: str = ""                  # 레퍼런스 분석 요약 (사람이 읽는 메모)
    text_stroke: int = 0             # 글자 굵게 보정 0~3 (얇은 붓글씨·궁서체를 더 묵직하게)
    copy_tone: str = ""              # 레퍼런스에서 읽은 글 톤 → 글 생성 프롬프트에 사용
    image_subjects: list[str] = field(default_factory=list)  # 레퍼런스에 자주 나오는 사진 소재 (영문)

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "StyleSpec":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def merged(self, **over: Any) -> "StyleSpec":
        d = self.to_dict()
        d.update({k: v for k, v in over.items() if v not in (None, "")})
        return StyleSpec.from_dict(d)


def _rgb(hex_: str, default=(255, 255, 255)) -> tuple[int, int, int]:
    try:
        h = hex_.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except (ValueError, AttributeError):
        return default


def _fonts_ctx(s: StyleSpec):
    from instagen.core import fonts as F

    title = s.font_title or ("nanummyeongjo" if s.font == "serif" else "pretendard")
    return F.using(title, s.font_body or "pretendard")


def render_card(post: Post, style: StyleSpec, out_path: Path, *, brand: str = "", index: int = 0, total: int = 0,
                date: str = "", label: str = "") -> Path:
    """표지 카드: Post + StyleSpec → 1080x1350 PNG."""
    s = style.merged(**(post.extra or {}).get("style_override", {}))
    with _fonts_ctx(s):
        return _render_card(post, style, out_path, brand=brand, index=index, total=total, date=date, label=label)


def render_slide(post: Post, slide, n: int, style: StyleSpec, out_path: Path, *, brand: str = "") -> Path:
    """카드뉴스 내용 카드 (n = 2부터)."""
    s = style.merged(**(post.extra or {}).get("style_override", {}))
    with _fonts_ctx(s):
        return _render_slide(post, slide, n, style, out_path, brand=brand)


def _render_card(post: Post, style: StyleSpec, out_path: Path, *, brand: str = "", index: int = 0, total: int = 0,
                 date: str = "", label: str = "") -> Path:
    slides_total = post.slide_count
    s = style.merged(**(post.extra or {}).get("style_override", {}))
    if s.layout == "news_caption":
        return _render_news_caption(post, s, out_path, brand=brand)
    if s.layout in ("cinema", "split", "black"):
        from instagen.core import template_cinema

        return template_cinema.render_cover(post, s, out_path, brand=brand, seed=index or 1)
    if s.layout == "sense":
        from instagen.core import template_sense

        return template_sense.render_cover(post, s, out_path, brand=brand, index=index, total=total)
    if s.layout == "trend":
        return _render_trend_cover(post, s, out_path, brand=brand, index=index, total=total, date=date)
    w, h = CANVAS
    m = s.margin
    seed = index or 1

    img = _background(post.image, s, seed, s.overlay, cover=True)
    d = ImageDraw.Draw(img)
    text_c, sub_c, accent = _rgb(s.text_color), _rgb(s.sub_color, (225, 225, 225)), _rgb(s.accent, (255, 214, 10))
    kind = "heavy"

    # 2) 상단 바: 로고(또는 계정명) / 라벨 / 날짜·순번
    _header(img, d, s, brand, label=label if s.show_label else "", date=date if s.show_date else "",
            counter=f"{index:02d}/{total:02d}" if (s.show_index and index and total) else "")

    # 3) 본문 텍스트
    max_w = w - m * 2
    author = (post.extra or {}).get("author", "")
    sub = f"— {author}" if author else post.subline
    credit = post.image.credit_line() if s.show_credit else ""
    hf = lambda size: font(kind, size)  # noqa: E731

    if s.layout == "center":
        f_q, lines = _fit_rich(post.headline, kind, max_w, s.headline_max_lines + 1, min(s.headline_size, 80), 48)
        block = _rich_block_h(lines, f_q, 1.38)
        y = (h - block) // 2 - 30
        d.rectangle((w // 2 - 30, y - 60, w // 2 + 30, y - 56), fill=accent)
        y = _draw_rich_color(d, lines, f_q, m, y, text_c, accent, 1.38, "center", max_w)
        if sub:
            draw_lines(d, [sub], font("regular", 32), m, y + 36, sub_c, align="center", width=max_w)

    elif s.layout == "keyword":
        kw = (post.extra or {}).get("keyword") or ""
        f_q, lines = _fit_rich(post.headline, kind, max_w, s.headline_max_lines, min(s.headline_size, 64), 44)
        q_h = _rich_block_h(lines, f_q, 1.36)
        y_q = h - 110 - q_h - (60 if sub else 0)
        if kw:
            f_kw, kw_lines = fit_text(kw, hf, max_w, 1, 220, 110)
            y_kw = y_q - text_block_height(kw_lines, f_kw, 1.0) - 40
            draw_lines(d, kw_lines, f_kw, m - 6, y_kw, text_c, line_gap=1.0)
        d.rectangle((m, y_q - 18, m + 90, y_q - 12), fill=accent)
        y = _draw_rich_color(d, lines, f_q, m, y_q + 10, text_c, accent, 1.36)
        if sub:
            draw_lines(d, [sub], font("regular", 30), m, y + 18, sub_c)

    elif s.layout == "bottom":
        f_q, lines = _fit_rich(post.headline, kind, max_w - 34, s.headline_max_lines + 1, min(s.headline_size, 76), 48)
        q_h = _rich_block_h(lines, f_q, 1.34)
        y = h - 120 - q_h - (56 if sub else 0)
        d.rectangle((m, y - 40, m + 6, y - 20 + q_h), fill=accent)
        y = _draw_rich_color(d, lines, f_q, m + 34, y - 30, text_c, accent, 1.34)
        if sub:
            draw_lines(d, [sub], font("regular", 30), m + 34, y + 20, sub_c)

    else:  # photo_bottom (뉴스형)
        f_head, head_lines = fit_text(post.headline.replace("*", ""), hf, max_w, s.headline_max_lines, s.headline_size, 56)
        sub_lines = fit_text(sub, lambda z: font("regular", z), max_w, 2, 36, 28)[1] if sub else []
        f_sub = font("regular", 36)
        bottom = h - 64 - (34 if credit else 0)
        sub_h = text_block_height(sub_lines, f_sub, 1.35) if sub_lines else 0
        head_h = text_block_height(head_lines, f_head, 1.22)
        cat = post.category if s.show_category else ""
        y = bottom - sub_h - (28 if sub_lines else 0) - head_h - ((34 + 54) if cat else 0)
        if cat:
            f_cat = font("bold", 30)
            tw = f_cat.getlength(cat)
            x0 = m if s.align == "left" else (w - tw - 40) / 2
            d.rounded_rectangle((x0, y, x0 + tw + 40, y + 54), radius=27, fill=accent)
            d.text((x0 + 20, y + 9), cat, font=f_cat, fill=(20, 20, 20))
            y += 54 + 34
        y = draw_lines(d, head_lines, f_head, m, y, text_c, line_gap=1.22, shadow=True, align=s.align, width=max_w)
        if sub_lines:
            bx = m if s.align == "left" else w // 2 - 30
            d.rectangle((bx, y + 6, bx + 60, y + 11), fill=accent)
            draw_lines(d, sub_lines, f_sub, m, y + 28, sub_c, line_gap=1.35, align=s.align, width=max_w)

    if credit:
        f_c = font("regular", 20)
        d.text((w - m - f_c.getlength(credit[:90]), h - 52), credit[:90], font=f_c, fill=(170, 170, 170))
    if s.show_swipe and slides_total > 1 and not credit:
        _swipe(d, s)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _background(image, s: StyleSpec, seed: int, overlay: float, cover: bool) -> Image.Image:
    """배경: 사진(원본/흑백/누아르) 또는 단색 테마 배경."""
    if s.bg_mode == "solid" or not (image.path and Path(image.path).exists()):
        if s.bg_mode == "solid":
            base = Image.new("RGB", CANVAS, _rgb(s.bg_color, (15, 23, 42)))
            return bottom_gradient(base, start=0.45, max_alpha=110)
        img = placeholder(seed=seed)
    else:
        base = open_cover(image.path, focus_y=0.38, smart=s.treatment == 'color')
        if s.treatment == "noir":
            target = s.brightness or (45 if s.layout == "center" else 58)
            img = noir(base, target_mean=target)
        elif s.treatment == "grayscale":
            img = Image.merge("RGB", [base.convert("L")] * 3)
        else:
            img = base
    if overlay:
        img = Image.blend(img, Image.new("RGB", CANVAS), max(0.0, min(0.9, overlay)))
    img = top_gradient(img, end=0.2, max_alpha=160)
    if cover and s.bottom_shade and s.layout != "center":
        img = bottom_gradient(img, start=0.32 if s.layout != "photo_bottom" else 0.38, max_alpha=240)
    return img


def _header(img: Image.Image, d: ImageDraw.ImageDraw, s: StyleSpec, brand: str, label: str = "", date: str = "",
            counter: str = "") -> None:
    w, _ = CANVAS
    m = s.margin
    text_c, sub_c = _rgb(s.text_color), _rgb(s.sub_color, (225, 225, 225))
    f_top = font("bold", 28)
    y = 66
    # 로고 / 계정명
    if s.logo_path and Path(s.logo_path).exists():
        logo = Image.open(s.logo_path).convert("RGBA")
        logo.thumbnail((240, 56))
        x = {"left": m, "center": (w - logo.width) // 2, "right": w - m - logo.width}.get(s.logo_pos, m)
        img.paste(logo, (int(x), y - 6), logo)
    elif brand:
        bw = f_top.getlength(brand)
        x = {"left": m, "center": (w - bw) / 2, "right": w - m - bw}.get(s.logo_pos, m)
        d.text((x, y), brand, font=f_top, fill=text_c)
    # 라벨은 로고가 왼쪽이 아닐 때 왼쪽에
    if label and s.logo_pos != "left":
        _spaced(d, (m, y + 4), label, font("bold", 26), sub_c, 6)
    elif label:
        _spaced(d, (m, y + 52), label, font("bold", 24), sub_c, 6)
    # 오른쪽: 날짜·순번 (로고가 오른쪽이면 왼쪽 아래로)
    right_parts = []
    if date:
        try:
            dt = datetime.strptime(date, "%Y-%m-%d")
            right_parts.append(f"{dt.month}.{dt.day} ({_WEEKDAY[dt.weekday()]})")
        except ValueError:
            pass
    if counter:
        right_parts.append(counter)
    right = "   ".join(right_parts)
    if right:
        f_r = font("regular", 26)
        if s.logo_pos == "right":
            d.text((m, y + 2), right, font=f_r, fill=sub_c)
        else:
            d.text((w - m - f_r.getlength(right), y + 2), right, font=f_r, fill=text_c)


def _swipe(d: ImageDraw.ImageDraw, s: StyleSpec, text: str = "Swipe →") -> None:
    w, h = CANVAS
    f = font("regular", 24)
    d.text((w - s.margin - f.getlength(text), h - 56), text, font=f, fill=_rgb(s.sub_color, (200, 200, 200)))


def _render_slide(post: Post, slide, n: int, style: StyleSpec, out_path: Path, *, brand: str = "") -> Path:
    """카드뉴스 내용 카드 (n = 2부터). 상단 분야 태그 + n/전체, 가운데 제목·구분선·내용, 하단 계정명 + Swipe."""
    s = style.merged(**(post.extra or {}).get("style_override", {}))
    if s.layout == "news_caption":
        return _render_news_slide(post, slide, n, s, out_path, brand=brand)
    if s.layout in ("cinema", "split", "black"):
        from instagen.core import template_cinema

        return template_cinema.render_line_slide(post, slide, n, s, out_path, brand=brand)
    if s.layout == "sense":
        from instagen.core import template_sense

        return template_sense.render_slide(post, slide, n, s, out_path, brand=brand)
    if s.layout == "trend":
        return _render_trend_slide(post, slide, n, s, out_path, brand=brand)
    w, h = CANVAS
    m = s.margin
    total = post.slide_count
    img = _background(slide.image if slide.image.path else post.image, s, n, s.body_overlay, cover=False)
    d = ImageDraw.Draw(img)
    text_c, sub_c, accent = _rgb(s.text_color), _rgb(s.sub_color, (225, 225, 225)), _rgb(s.accent, (255, 214, 10))
    kind = "heavy"

    # 상단: 분야 pill + n / total + 얇은 선
    tag = post.category if (s.show_category and post.category and post.concept == "news") else ""
    f_tag = font("bold", 28)
    y0 = 70
    if tag:
        tw = f_tag.getlength(tag)
        d.rounded_rectangle((m, y0 - 6, m + tw + 36, y0 + 44), radius=25, fill=accent)
        d.text((m + 18, y0 + 1), tag, font=f_tag, fill=(20, 20, 20))
    elif brand:
        d.text((m, y0), brand, font=f_tag, fill=text_c)
    cnt = f"{n} / {total}"
    f_cnt = font("bold", 28)
    d.text((w - m - f_cnt.getlength(cnt), y0 + 2), cnt, font=f_cnt, fill=text_c)
    d.line((m, y0 + 74, w - m, y0 + 74), fill=sub_c, width=2)

    # 가운데 블록
    max_w = w - m * 2 - 20
    f_t, t_lines = fit_text(slide.title, lambda z: font(kind, z), max_w, 3, min(s.headline_size, 72), 44)
    f_b, b_lines = fit_text(slide.body, lambda z: font("regular", z), max_w, 9, 40, 28)
    t_h = text_block_height(t_lines, f_t, 1.3)
    b_h = text_block_height(b_lines, f_b, 1.55)
    block = t_h + 70 + b_h
    y = max(200, (h - block) // 2)
    align = s.align
    y = draw_lines(d, t_lines, f_t, m + 10, y, text_c, line_gap=1.3, align=align, width=max_w, shadow=True)
    lx = (w // 2 - 40) if align == "center" else m + 10
    d.rectangle((lx, y + 24, lx + 80, y + 30), fill=accent)
    draw_lines(d, b_lines, f_b, m + 10, y + 70, sub_c, line_gap=1.55, align=align, width=max_w)

    # 하단
    d.line((m, h - 120, w - m, h - 120), fill=sub_c, width=2)
    f_f = font("bold", 26)
    if tag and brand:
        d.text((m, h - 92), brand, font=f_f, fill=text_c)
    credit = (slide.image.credit_line() if slide.image.path else post.image.credit_line()) if s.show_credit else ""
    if credit:
        f_c = font("regular", 18)
        d.text((w - m - f_c.getlength(credit[:80]), h - 40), credit[:80], font=f_c, fill=(160, 160, 160))
    if s.show_swipe and n < total:
        f_s = font("regular", 26)
        d.text((w - m - f_s.getlength("Swipe →"), h - 92), "Swipe →", font=f_s, fill=text_c)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _spaced(d: ImageDraw.ImageDraw, xy, text: str, fnt, fill, spacing: int = 4) -> None:
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=fnt, fill=fill)
        x += fnt.getlength(ch) + spacing


# 컨셉별 기본 스타일
NEWS_DEFAULT = StyleSpec(layout="sense", margin=64, headline_size=88, accent="#D7FF3A", show_date=True,
                         show_index=True, logo_pos="left", show_category=True, font_title="pretendard",
                         font_body="pretendard", sub_color="#D4D4D4", bg_color="#0A0A0A")
MINDSET_DEFAULT = StyleSpec(layout="cinema", treatment="noir", accent="#958372", sub_color="#A8A8A8",
                            headline_size=64, font_title="chosungs", font_body="nanummyeongjo", show_category=False, show_label=True, show_index=False,
                            show_date=False, show_credit=False, margin=84, logo_pos="right", bg_color="#000000",
                            body_overlay=0.35)


# ---------------------------------------------------------------- 뉴스 매거진형 (메인 사진 + NEWS 배지 + 3줄 자막)
def _rich_segments(text: str) -> list[tuple[str, bool]]:
    """'*강조*' 표시를 (문자열, 강조여부) 조각으로."""
    parts = text.split("*")
    return [(p, i % 2 == 1) for i, p in enumerate(parts) if p]


def _rich_width(text: str, fnt) -> float:
    return sum(fnt.getlength(seg) for seg, _ in _rich_segments(text))


def _draw_rich(d: ImageDraw.ImageDraw, x: float, y: float, text: str, fnt, color, accent, stroke: int = 3) -> None:
    for seg, em in _rich_segments(text):
        d.text((x, y), seg, font=fnt, fill=accent if em else color, stroke_width=stroke, stroke_fill=(0, 0, 0))
        x += fnt.getlength(seg)


def _fit_line(text: str, kind: str, max_w: int, start: int, minimum: int):
    size = start
    while size > minimum and _rich_width(text, font(kind, size)) > max_w:
        size -= 2
    return font(kind, size)


def _news_photo(image, s: StyleSpec, seed: int, extra_dark: float = 0.0) -> Image.Image:
    """사진을 캔버스 전체에 깔고, photo_ratio 아래는 검정으로 자연스럽게 이어지게."""
    w, h = CANVAS
    if s.bg_mode != "solid" and image.path and Path(image.path).exists():
        base = open_cover(image.path, focus_y=0.3, smart=s.treatment == 'color')
        if s.treatment == "grayscale":
            base = Image.merge("RGB", [base.convert("L")] * 3)
        elif s.treatment == "noir":
            base = noir(base, target_mean=s.brightness or 70)
    elif s.bg_mode == "solid":
        base = Image.new("RGB", CANVAS, _rgb(s.bg_color, (15, 23, 42)))
    else:
        base = placeholder(seed=seed)
    dark = max(0.0, min(0.9, s.overlay + extra_dark))
    if dark:
        base = Image.blend(base, Image.new("RGB", CANVAS), dark)
    grad = Image.new("L", (1, h))
    top = int(h * (s.photo_ratio - 0.16))
    full = int(h * (s.photo_ratio + 0.08))
    for y in range(h):
        a = 0 if y < top else 255 if y >= full else int(255 * ((y - top) / (full - top)) ** 1.1)
        grad.putpixel((0, y), a)
    img = Image.composite(Image.new("RGB", CANVAS), base, grad.resize(CANVAS))
    return top_gradient(img, end=0.14, max_alpha=140)  # 상단 로고 가독성


def _badge(d: ImageDraw.ImageDraw, x: int, y: int, s: StyleSpec, size: int = 34) -> int:
    if not s.badge_text:
        return y
    f = font("heavy", size)
    tw = f.getlength(s.badge_text)
    d.rectangle((x, y, x + tw + 24, y + size + 16), fill=_rgb(s.badge_color, (225, 29, 42)))
    d.text((x + 12, y + 5), s.badge_text, font=f, fill=(255, 255, 255))
    return y + size + 16


def _render_news_caption(post: Post, s: StyleSpec, out_path: Path, *, brand: str = "") -> Path:
    w, h = CANVAS
    m = min(s.margin, 48)
    img = _news_photo(post.image, s, 1)
    d = ImageDraw.Draw(img)
    lines = [ln.strip() for ln in post.headline.split("\n") if ln.strip()]
    if len(lines) < 3 and post.subline:
        lines.append(post.subline)
    lines = lines[:3]
    colors = [_rgb(c) for c in (s.line_colors or ["#FFFFFF"])]
    accent = _rgb(s.accent, (255, 214, 10))
    max_w = w - m * 2
    starts = [max(80, s.headline_size + 28), 92, 72]
    mins = [56, 44, 36]
    fonts_ = [_fit_line(t, "heavy", max_w, starts[i], mins[i]) for i, t in enumerate(lines)]
    gaps = [int(f.size * 0.28) for f in fonts_]
    block = sum(f.size + g for f, g in zip(fonts_, gaps))
    credit = post.image.credit_line() if s.show_credit else ""
    bottom = h - (70 if credit else 56)
    y = bottom - block
    y = _badge(d, m, y - 72, s) + 18 if s.badge_text else y
    y = bottom - block
    for i, (t, f) in enumerate(zip(lines, fonts_)):
        _draw_rich(d, m, y, t, f, colors[i % len(colors)], accent, stroke=max(2, f.size // 28))
        y += f.size + gaps[i]
    # 로고 / 계정명 (상단)
    _header(img, d, s, brand)
    if credit:
        f_c = font("regular", 20)
        d.text((w - m - f_c.getlength(credit[:90]), h - 40), credit[:90], font=f_c, fill=(150, 150, 150))
    if s.show_swipe and post.slide_count > 1:
        f_s = font("regular", 24)
        d.text((w - m - f_s.getlength("Swipe →"), h - (70 if credit else 44)), "Swipe →" if not credit else "",
               font=f_s, fill=(200, 200, 200))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _render_news_slide(post: Post, slide, n: int, s: StyleSpec, out_path: Path, *, brand: str = "") -> Path:
    """내용 카드: 위 사진(조금 더 어둡게) + 아래 검정 영역에 노란 소제목 + 상세 내용."""
    w, h = CANVAS
    m = min(s.margin, 56)
    s2 = s.merged(photo_ratio=max(0.3, s.photo_ratio - 0.22))
    img = _news_photo(slide.image if slide.image.path else post.image, s2, n, extra_dark=0.15)
    d = ImageDraw.Draw(img)
    colors = [_rgb(c) for c in (s.line_colors or ["#FFFFFF"])]
    title_c = colors[1] if len(colors) > 1 else _rgb(s.accent)
    accent = _rgb(s.accent, (255, 214, 10))
    max_w = w - m * 2
    f_b, b_lines = fit_text(slide.body.replace("*", ""), lambda z: font("bold", z), max_w, 9, 42, 30)
    f_t, t_lines = fit_text(slide.title, lambda z: font("heavy", z), max_w, 2, 70, 46)
    b_h = text_block_height(b_lines, f_b, 1.5)
    t_h = text_block_height(t_lines, f_t, 1.2)
    y = max(int(h * 0.36), h - 110 - b_h - 36 - t_h)
    y = _badge(d, m, y - 64, s, size=28) + 14 if s.badge_text else y
    for ln in t_lines:
        _draw_rich(d, m, y, ln, f_t, title_c, accent, stroke=2)
        y += int(f_t.size * 1.2)
    y += 26
    draw_lines(d, b_lines, f_b, m, y, (240, 240, 240), line_gap=1.5)
    _header(img, d, s, brand, counter=f"{n} / {post.slide_count}")
    if s.show_swipe and n < post.slide_count:
        f_s = font("regular", 24)
        d.text((w - m - f_s.getlength("Swipe →"), h - 52), "Swipe →", font=f_s, fill=(190, 190, 190))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


# ---------------------------------------------------------------- 트렌드 뉴스형 (NowAry: 사진 + 라임 하이라이트 헤드라인)
class _W(str):
    """줄바꿈 단위 단어. glue=True면 앞 단어에 띄어쓰기 없이 붙는다 (예: *포기한 것*도)."""
    glue = False


def _word(w: str, glue: bool) -> _W:
    x = _W(w)
    x.glue = glue
    return x


def _join(words) -> str:
    out = ""
    for i, w in enumerate(words):
        out += w if i == 0 or getattr(w, "glue", False) else " " + w
    return out


def _rich_words(text: str) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    prev_space = True
    for seg, em in _rich_segments(text):
        parts = seg.split(" ")
        for k, w in enumerate(parts):
            if w:
                glue = bool(out) and k == 0 and not prev_space
                out.append((_word(w, glue), em))
        prev_space = seg.endswith(" ") or (not seg and prev_space)
    return out


def _wrap_rich(text: str, fnt, max_w: int) -> list[list[tuple[str, bool]]]:
    lines: list[list[tuple[str, bool]]] = []
    for para in text.split("\n"):
        cur: list[tuple[str, bool]] = []
        for w, em in _rich_words(para):
            trial = _join(x for x, _ in cur + [(w, em)])
            if cur and not w.glue and fnt.getlength(trial) > max_w:
                lines.append(cur)
                cur = []
            cur.append((w, em))
        if cur:
            if not isinstance(cur[0][0], _W) or cur[0][0].glue:
                cur[0] = (_word(str(cur[0][0]), False), cur[0][1])
            lines.append(cur)
    return lines


def _fit_rich(text: str, kind: str, max_w: int, max_lines: int, start: int, minimum: int):
    size = start
    while size >= minimum:
        f = font(kind, size)
        lines = _wrap_rich(text, f, max_w)
        if len(lines) <= max_lines and all(f.getlength(_join(w for w, _ in ln)) <= max_w for ln in lines):
            return f, lines
        size -= 4
    f = font(kind, minimum)
    return f, _wrap_rich(text, f, max_w)[:max_lines]


def _draw_rich_lines(d, lines, f, x: int, y: int, color, accent, line_gap: float = 1.22) -> int:
    """*강조* 단어는 포인트 색 형광펜 박스 + 검정 글씨."""
    sp = f.getlength(" ")
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * line_gap)
    for ln in lines:
        cx = x
        i = 0
        while i < len(ln):
            w, em = ln[i]
            if i and not getattr(w, "glue", False):
                cx += sp
            if em:  # 연속된 강조 단어를 한 박스로
                j = i
                while j + 1 < len(ln) and ln[j + 1][1]:
                    j += 1
                phrase = _join(t for t, _ in ln[i:j + 1])
                pw = f.getlength(phrase)
                d.rectangle((cx - 8, y + int(asc * 0.12), cx + pw + 8, y + asc + int(desc * 0.6)), fill=accent)
                d.text((cx, y), phrase, font=f, fill=(10, 10, 10))
                cx += pw
                i = j + 1
            else:
                d.text((cx, y), w, font=f, fill=color)
                cx += f.getlength(w)
                i += 1
        y += lh
    return y


def _trend_photo(image, s: StyleSpec, seed: int, start: float, end: float, extra_dark: float = 0.0) -> Image.Image:
    w, h = CANVAS
    if s.bg_mode != "solid" and image.path and Path(image.path).exists():
        base = open_cover(image.path, focus_y=0.32, smart=s.treatment == 'color')
        if s.treatment == "grayscale":
            base = Image.merge("RGB", [base.convert("L")] * 3)
        elif s.treatment == "noir":
            base = noir(base, target_mean=s.brightness or 70)
    elif s.bg_mode == "solid":
        base = Image.new("RGB", CANVAS, _rgb(s.bg_color, (10, 10, 10)))
    else:
        base = placeholder(seed=seed)
    dark = max(0.0, min(0.9, s.overlay + extra_dark))
    if dark:
        base = Image.blend(base, Image.new("RGB", CANVAS), dark)
    bg = Image.new("RGB", CANVAS, _rgb(s.bg_color, (10, 10, 10)))
    grad = Image.new("L", (1, h))
    a0, a1 = int(h * start), int(h * end)
    for y in range(h):
        a = 0 if y < a0 else 255 if y >= a1 else int(255 * ((y - a0) / max(1, a1 - a0)) ** 1.3)
        grad.putpixel((0, y), a)
    img = Image.composite(bg, base, grad.resize(CANVAS))
    return top_gradient(img, end=0.16, max_alpha=150)


def _trend_top(img, d, s: StyleSpec, brand: str, right: str) -> None:
    w, _ = CANVAS
    m = s.margin
    _header(img, d, s.merged(logo_pos="left"), brand)
    if right:
        f = font("bold", 26)
        d.text((w - m - f.getlength(right), 70), right, font=f, fill=(235, 235, 235))


def _render_trend_cover(post: Post, s: StyleSpec, out_path: Path, *, brand: str = "", index: int = 0, total: int = 0,
                        date: str = "") -> Path:
    w, h = CANVAS
    m = s.margin
    accent = _rgb(s.accent, (192, 250, 11))
    img = _trend_photo(post.image, s, index or 1, start=0.42, end=0.78)
    d = ImageDraw.Draw(img)
    max_w = w - m * 2
    f_h, h_lines = _fit_rich(post.headline, "heavy", max_w, s.headline_max_lines, s.headline_size, 52)
    f_s = font("regular", 34)
    sub_lines = wrap(post.subline.replace("*", ""), f_s, max_w)[:2] if post.subline else []
    credit = post.image.credit_line() if s.show_credit else ""
    bottom = h - (78 if credit else 64)
    asc, desc = f_h.getmetrics()
    head_h = int((asc + desc) * 1.2) * len(h_lines)
    sub_h = text_block_height(sub_lines, f_s, 1.4) if sub_lines else 0
    kicker = post.category if s.show_category else ""
    y = bottom - sub_h - (30 if sub_lines else 0) - head_h - (64 if kicker else 0)
    if kicker:
        f_k = font("bold", 30)
        d.ellipse((m, y + 12, m + 16, y + 28), fill=accent)
        d.text((m + 28, y), kicker, font=f_k, fill=accent)
        y += 64
    y = _draw_rich_lines(d, h_lines, f_h, m, y, _rgb(s.text_color), accent, line_gap=1.2)
    if sub_lines:
        y += 30
        draw_lines(d, sub_lines, f_s, m, y - 8, _rgb(s.sub_color, (212, 212, 212)), line_gap=1.4)
    right_parts = []
    if s.show_date and date:
        try:
            dt = datetime.strptime(date, "%Y-%m-%d")
            right_parts.append(f"{dt.year}.{dt.month:02d}.{dt.day:02d}")
        except ValueError:
            pass
    if s.show_index and index and total:
        right_parts.append(f"{index:02d} / {total:02d}")
    _trend_top(img, d, s, brand, "  ·  ".join(right_parts))
    if credit:
        f_c = font("regular", 20)
        d.text((w - m - f_c.getlength(credit[:90]), h - 44), credit[:90], font=f_c, fill=(140, 140, 140))
    elif s.show_swipe and post.slide_count > 1:
        f_sw = font("regular", 24)
        d.text((w - m - f_sw.getlength("Swipe →"), h - 48), "Swipe →", font=f_sw, fill=(200, 200, 200))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _render_trend_slide(post: Post, slide, n: int, s: StyleSpec, out_path: Path, *, brand: str = "") -> Path:
    w, h = CANVAS
    m = s.margin
    accent = _rgb(s.accent, (192, 250, 11))
    img = _trend_photo(slide.image if slide.image.path else post.image, s, n, start=0.12, end=0.42, extra_dark=0.1)
    d = ImageDraw.Draw(img)
    max_w = w - m * 2
    f_n = font("heavy", 96)
    f_t, t_lines = _fit_rich(slide.title, "heavy", max_w, 2, 66, 44)
    f_b, b_lines = fit_text(slide.body.replace("*", ""), lambda z: font("regular", z), max_w, 10, 40, 30)
    y = int(h * 0.36)
    d.text((m, y), f"{n - 1:02d}", font=f_n, fill=accent)
    y += 120
    y = _draw_rich_lines(d, t_lines, f_t, m, y, _rgb(s.text_color), accent, line_gap=1.22)
    d.rectangle((m, y + 18, m + 64, y + 24), fill=accent)
    draw_lines(d, b_lines, f_b, m, y + 56, _rgb(s.sub_color, (212, 212, 212)), line_gap=1.55)
    _trend_top(img, d, s, brand, f"{n} / {post.slide_count}")
    if s.show_swipe and n < post.slide_count:
        f_sw = font("regular", 24)
        d.text((w - m - f_sw.getlength("Swipe →"), h - 56), "Swipe →", font=f_sw, fill=(200, 200, 200))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, quality=95)
    return out_path


def _rich_block_h(lines, f, gap: float) -> int:
    asc, desc = f.getmetrics()
    return int((asc + desc) * gap) * len(lines)


def _draw_rich_color(d, lines, f, x: int, y: int, color, accent, gap: float = 1.3, align: str = "left",
                     width: int = 0) -> int:
    """*강조* 단어를 포인트 색 글자로 (그림자 포함)."""
    sp = f.getlength(" ")
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * gap)
    for ln in lines:
        lw = f.getlength(_join(w for w, _ in ln))
        cx = x + (width - lw) / 2 if align == "center" else x
        for k, (w, em) in enumerate(ln):
            if k and not getattr(w, "glue", False):
                cx += sp
            d.text((cx + 2, y + 3), w, font=f, fill=(0, 0, 0))
            d.text((cx, y), w, font=f, fill=accent if em else color)
            cx += f.getlength(w)
        y += lh
    return y
