"""컨셉 공통 이미지 처리 유틸 (Pillow)."""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

CANVAS = (1080, 1350)  # 인스타그램 세로 4:5


def focal_point(img: Image.Image) -> tuple[float, float]:
    """사진에서 디테일(윤곽선)이 몰린 곳 = 시선이 가는 피사체 위치 (0~1, 0~1)."""
    small = ImageOps.grayscale(img).resize((48, 48))
    edges = small.filter(ImageFilter.FIND_EDGES).load()
    tot = sx = sy = 0.0
    for y in range(1, 47):
        for x in range(1, 47):
            v = edges[x, y] ** 2
            tot += v; sx += v * x; sy += v * y
    if not tot:
        return 0.5, 0.4
    return min(max(sx / tot / 47, 0.2), 0.8), min(max(sy / tot / 47, 0.2), 0.75)


def open_cover(path: str | Path | None, size: tuple[int, int] = CANVAS, focus_y: float = 0.4,
               smart: bool = False) -> Image.Image:
    """이미지를 캔버스 크기로 꽉 채워 자른다(cover). 경로가 없으면 플레이스홀더.
    smart: 피사체 쪽으로 12% 당겨 자르고 대비·채도를 살짝 올린다 (밋밋한 사진을 '어? 뭐지' 느낌으로)."""
    if not path or not Path(path).exists():
        return placeholder(size)
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    if not smart:
        return ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, focus_y))
    fx, fy = focal_point(img)
    fy = (fy + focus_y) / 2  # 피사체와 글자 자리(템플릿 기본값) 사이에서 균형
    zoom = 1.12
    tw, th = int(size[0] * zoom), int(size[1] * zoom)
    big = ImageOps.fit(img, (tw, th), method=Image.Resampling.LANCZOS, centering=(fx, fy))
    left = int((tw - size[0]) * fx)
    top = int((th - size[1]) * fy)
    out = big.crop((left, top, left + size[0], top + size[1]))
    out = ImageEnhance.Contrast(out).enhance(1.1)
    return ImageEnhance.Color(out).enhance(1.12)


def placeholder(size: tuple[int, int] = CANVAS, seed: int = 0) -> Image.Image:
    """이미지를 구하지 못했을 때 쓰는 어두운 질감 배경."""
    rnd = random.Random(seed)
    w, h = size
    small = Image.new("L", (w // 20, h // 20))
    small.putdata([rnd.randint(20, 70) for _ in range((w // 20) * (h // 20))])
    img = small.resize(size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(30))
    return Image.merge("RGB", (img, img, img))


def bottom_gradient(img: Image.Image, start: float = 0.35, max_alpha: int = 235) -> Image.Image:
    """아래로 갈수록 어두워지는 그라데이션 (자막 가독성)."""
    w, h = img.size
    grad = Image.new("L", (1, h))
    s = int(h * start)
    for y in range(h):
        a = 0 if y < s else int(max_alpha * ((y - s) / (h - s)) ** 1.2)
        grad.putpixel((0, y), a)
    alpha = grad.resize((w, h))
    black = Image.new("RGB", (w, h), (0, 0, 0))
    return Image.composite(black, img, alpha)


def top_gradient(img: Image.Image, end: float = 0.22, max_alpha: int = 150) -> Image.Image:
    w, h = img.size
    grad = Image.new("L", (1, h))
    e = int(h * end)
    for y in range(h):
        a = int(max_alpha * (1 - y / e) ** 1.5) if y < e else 0
        grad.putpixel((0, y), a)
    return Image.composite(Image.new("RGB", (w, h)), img, grad.resize((w, h)))


def noir(img: Image.Image, target_mean: float = 52, contrast: float = 1.35, vignette: float = 0.75, grain: int = 10) -> Image.Image:
    """흑백 + 고대비 + 어둡게 + 비네팅 + 필름 그레인 (자기계발 계정 톤).
    target_mean: 결과 평균 밝기(0~255). 밝은 사진이든 어두운 사진이든 같은 검정 톤으로 맞춘다."""
    from PIL import ImageStat

    g = ImageOps.grayscale(img)
    g = ImageOps.autocontrast(g, cutoff=1)
    g = ImageEnhance.Contrast(g).enhance(contrast)
    mean = ImageStat.Stat(g).mean[0] or 1
    g = ImageEnhance.Brightness(g).enhance(min(1.0, target_mean / mean))
    w, h = g.size
    # 비네팅
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse((-w * 0.25, -h * 0.15, w * 1.25, h * 1.1), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.18))
    dark = Image.new("L", (w, h), 0)
    g = Image.composite(g, Image.blend(g, dark, vignette), mask)
    # 그레인
    if grain:
        rnd = random.Random(42)
        noise = Image.new("L", (w // 2, h // 2))
        noise.putdata([128 + rnd.randint(-grain, grain) for _ in range((w // 2) * (h // 2))])
        noise = noise.resize((w, h))
        g = Image.blend(g, noise, 0.06)
    return Image.merge("RGB", (g, g, g))


def wrap(text: str, fnt: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """한글 줄바꿈. 사용자가 넣은 \\n은 유지하고, 단어 단위로 감싸되 너무 긴 단어는 글자 단위로 자른다."""
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if fnt.getlength(trial) <= max_width:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:
                if fnt.getlength(cur + ch) <= max_width:
                    cur += ch
                else:
                    lines.append(cur)
                    cur = ch
        lines.append(cur)
    return lines


def fit_text(text: str, kind_font, max_width: int, max_lines: int, start: int, minimum: int) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """max_lines 안에 들어가는 가장 큰 폰트 크기를 찾는다. kind_font: size -> font."""
    size = start
    while size >= minimum:
        f = kind_font(size)
        lines = wrap(text, f, max_width)
        if len(lines) <= max_lines:
            return f, lines
        size -= 4
    f = kind_font(minimum)
    return f, wrap(text, f, max_width)[:max_lines]


def draw_lines(draw: ImageDraw.ImageDraw, lines: list[str], fnt, x: int, y: int, fill, line_gap: float = 1.32,
               align: str = "left", width: int = 0, shadow: bool = False) -> int:
    """여러 줄을 그리고 마지막 y를 돌려준다."""
    asc, desc = fnt.getmetrics()
    lh = int((asc + desc) * line_gap)
    for line in lines:
        lx = x
        if align == "center":
            lx = x + (width - fnt.getlength(line)) / 2
        if shadow:
            draw.text((lx + 2, y + 3), line, font=fnt, fill=(0, 0, 0))
        draw.text((lx, y), line, font=fnt, fill=fill)
        y += lh
    return y


def text_block_height(lines: list[str], fnt, line_gap: float = 1.32) -> int:
    asc, desc = fnt.getmetrics()
    return int((asc + desc) * line_gap) * len(lines)


def contact_sheet(paths: list[Path], labels: list[str], out: Path, cols: int = 4, thumb_w: int = 360) -> Path:
    """후보 이미지들을 한 장에 모아 번호와 함께 보여주는 미리보기."""
    from instagen.core.fonts import font

    thumb_h = int(thumb_w * CANVAS[1] / CANVAS[0])
    pad, label_h = 16, 46
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (thumb_w + pad) + pad, rows * (thumb_h + label_h + pad) + pad), (18, 18, 18))
    d = ImageDraw.Draw(sheet)
    f = font("bold", 26)
    for i, (p, label) in enumerate(zip(paths, labels)):
        r, c = divmod(i, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + label_h + pad)
        im = Image.open(p).convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(im, (x, y + label_h))
        d.text((x, y + 8), label, font=f, fill=(235, 235, 235))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    return out
