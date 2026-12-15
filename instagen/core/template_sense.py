"""NowAry '센스 카드뉴스' 레이아웃 (layout="sense").

한 주제 6장 세트. 장마다 역할과 생김새를 다르게 해서 넘길 때마다 새 그림이 나오게 한다.
  1 표지      사진 위쪽 70% + 아래 그라데이션 + 스티커 + 2줄 헤드라인 (+ 선택: 숫자 꺾은선 오버레이)
  2 summary  크림 배경, 위쪽 가로 사진 띠 + Q1~Q3 (무슨 일? / 왜 화제? / 반전·나랑 상관?)
  3 chart    흐린 사진 배경 + 막대 그래프 / 아이콘 개수 그래픽 / 전후 막대
  4 story    크림 배경 타임라인 or 1→2→3 흐름 + 단계별 썸네일
  5 compare  VS 카드 두 장
  6 closer   라임 단색, 오늘의 한 줄 + 출처
슬라이드 데이터는 Slide.kind + Slide.data (news_magazine/prompts.SENSE_CARDS 형식).
알 수 없는 kind나 data가 빈 카드는 '텍스트 카드'로 그린다 (예전 배치·샘플도 깨지지 않게).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from instagen.core.fonts import font
from instagen.core.models import Post
from instagen.core.render import CANVAS, open_cover, wrap

W, H = CANVAS
M = 72
INK, PAPER, GREY, MUTE, RED = (14, 14, 14), (243, 240, 232), (42, 42, 42), (138, 138, 138), (255, 90, 78)
WHITE, SOFT = (255, 255, 255), (218, 218, 218)
SENSE_KINDS = ("summary", "chart", "story", "compare", "closer")


def _rgb(h: str, default=(215, 255, 58)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError):
        return default


# ---------------- 그리기 도구 ----------------
def _rich_lines(text: str, size: int, max_w: int, max_lines: int, minimum: int, kind: str = "heavy"):
    """'*강조*'와 \\n이 든 문장 → (폰트, [[(조각, 강조여부)]]). 넘치면 글자를 줄인다."""
    from instagen.core.template import _fit_rich

    return _fit_rich(text or "", kind, max_w, max_lines, size, minimum)


def _draw_rich(d, text, xy, size, *, fg=WHITE, hl=(215, 255, 58), hl_fg=INK, max_w=W - 2 * M, max_lines=3,
               minimum=40, gap=1.2) -> int:
    from instagen.core.template import _join

    f, lines = _rich_lines(text, size, max_w, max_lines, minimum)
    x0, y = xy
    sp = f.getlength(" ")
    asc, desc = f.getmetrics()
    lh = int((asc + desc) * gap)
    for ln in lines:
        x = x0
        i = 0
        while i < len(ln):
            w, em = ln[i]
            if i and not getattr(w, "glue", False):
                x += sp
            j = i
            while j + 1 < len(ln) and ln[j + 1][1] == em:
                j += 1
            phrase = _join(t for t, _ in ln[i:j + 1])
            pw = f.getlength(phrase)
            if em:
                d.rectangle((x - 6, y + int(asc * 0.14), x + pw + 6, y + asc + int(desc * 0.55)), fill=hl)
            d.text((x, y), phrase, font=f, fill=hl_fg if em else fg)
            x += pw
            i = j + 1
        y += lh
    return y


def _para(d, text, xy, size, fg, *, max_w=W - 2 * M, kind="regular", gap=1.5, max_lines=6) -> int:
    f = font(kind, size)
    x, y = xy
    for line in wrap((text or "").replace("*", ""), f, max_w)[:max_lines]:
        d.text((x, y), line, font=f, fill=fg)
        y += int(size * gap)
    return y


def _sticker(d, xy, text, bg, fg, size=30) -> int:
    if not text:
        return xy[1]
    f = font("bold", size)
    x, y = xy
    w = f.getlength(text)
    d.rounded_rectangle((x, y, x + w + 36, y + size + 26), radius=(size + 26) // 2, fill=bg)
    d.text((x + 18, y + 10), text, font=f, fill=fg)
    return y + size + 26


def _chrome(img, d, brand: str, n: int, total: int, *, dark: bool, accent, src: str = "", logo: str = "") -> None:
    fg = WHITE if dark else INK
    if logo and Path(logo).exists():
        lg = Image.open(logo).convert("RGBA")
        lg.thumbnail((240, 52))
        img.paste(lg, (M, 60), lg)
    else:
        name = brand or "NowAry"
        f = font("heavy", 34)
        d.text((M, 62), name, font=f, fill=fg)
        if not name.startswith("@"):   # 브랜드명 뒤 포인트 점 (계정 핸들이면 그대로)
            d.text((M + f.getlength(name) + 2, 62), ".", font=f, fill=accent if dark else RED)
    t = f"{n:02d} / {total:02d}"
    f = font("bold", 26)
    d.text((W - M - f.getlength(t), 70), t, font=f, fill=MUTE)
    if src:
        fs = font("regular", 22)
        d.text((M, H - 92), _clip(src, fs, W - 2 * M - 200), font=fs, fill=MUTE)
    if n < total:
        s = "넘겨보기 →"
        f = font("bold", 26)
        d.text((W - M - f.getlength(s), H - 96), s, font=f, fill=fg)


def _clip(text: str, f, max_w: int) -> str:
    if f.getlength(text) <= max_w:
        return text
    while text and f.getlength(text + "…") > max_w:
        text = text[:-1]
    return text + "…"


def _photo(asset, size, *, blur=0, dark=0.0, focus=0.42):
    if not asset or not asset.path or not Path(asset.path).exists():
        return None
    im = open_cover(asset.path, size, focus_y=focus)
    w, h = size
    if blur:
        im = im.resize((max(1, w // 4), max(1, h // 4))).filter(ImageFilter.GaussianBlur(blur)).resize((w, h))
    if dark:
        im = Image.blend(im, Image.new("RGB", (w, h), INK), dark)
    return im


def _credit(d, asset, xy, fg=(200, 200, 200), anchor_right=False) -> None:
    line = asset.credit_line() if asset else ""
    if not line:
        return
    f = font("regular", 18)
    line = _clip(line, f, 520)
    x, y = xy
    if anchor_right:
        x -= f.getlength(line)
    d.text((x, y), line, font=f, fill=fg)


def _fade_to(img, y0: int, y1: int, color=INK) -> None:
    g = Image.linear_gradient("L").resize((W, max(1, y1 - y0)))
    img.paste(Image.new("RGB", (W, y1 - y0), color), (0, y0), g)
    img.paste(Image.new("RGB", (W, H - y1), color), (0, y1))


def _save(img, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=95)
    return out


def _sources(post: Post) -> str:
    pubs = []
    for s in post.sources or []:
        p = (s.get("publisher") if isinstance(s, dict) else "") or ""
        if p and p not in pubs:
            pubs.append(p)
    return " · ".join(pubs[:3])


def _num(v) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


# ---------------- 표지 ----------------
def render_cover(post: Post, s, out_path: Path, *, brand: str = "", index: int = 0, total: int = 0) -> Path:
    accent = _rgb(s.accent)
    img = Image.new("RGB", CANVAS, INK)
    ph = _photo(post.image, (W, 980), dark=0.18) if s.bg_mode != "solid" else None
    if ph:
        img.paste(ph, (0, 0))
        _fade_to(img, 560, 980)
    d = ImageDraw.Draw(img)
    if ph:
        _credit(d, post.image, (W - M, 935), anchor_right=True)
    _chrome(img, d, brand, 1, post.slide_count, dark=True, accent=accent, logo=s.logo_path)
    extra = post.extra or {}
    _sticker(d, (M, 168), extra.get("sticker") or post.category, accent, INK)
    _cover_line(d, extra.get("cover_points") or [], accent)
    y = _draw_rich(d, post.headline, (M, 960), 96, hl=accent, max_lines=2, minimum=64)
    if post.subline:
        f = font("bold", 34)
        d.text((M, max(y + 8, 1190)), _clip(post.subline.replace("*", ""), f, W - 2 * M), font=f, fill=(207, 207, 207))
    return _save(img, out_path)


def _cover_line(d, pts: list, accent) -> None:
    """표지 위 숫자 꺾은선 (예: 연봉 1억 → 5억 → 2.5억 → 8억). 점 2~5개일 때만."""
    vals = [(str(p.get("label", "")), _num(p.get("value"))) for p in pts if isinstance(p, dict)]
    if not 2 <= len(vals) <= 5 or max(v for _, v in vals) <= 0:
        return
    lo, hi = min(v for _, v in vals), max(v for _, v in vals)
    x0, x1, y_top, y_bot = 110, 980, 330, 820
    xy = []
    for i, (_, v) in enumerate(vals):
        x = x0 + (x1 - x0) * i / (len(vals) - 1)
        y = y_bot - (y_bot - y_top) * ((v - lo) / (hi - lo) if hi > lo else 0.5)
        xy.append((x, y))
    d.line(xy, fill=(20, 20, 20), width=40, joint="curve")
    d.line(xy, fill=accent, width=14, joint="curve")
    for i, ((x, y), (lab, _)) in enumerate(zip(xy, vals)):
        last = i == len(xy) - 1
        r = 34 if last else 22
        d.ellipse((x - r, y - r, x + r, y + r), fill=accent if last else WHITE)
        f = font("heavy", 48 if last else 34)
        d.text((x - f.getlength(lab) / 2, y + r + 8), lab, font=f, fill=WHITE)


# ---------------- 내용 카드 ----------------
def render_slide(post: Post, slide, n: int, s, out_path: Path, *, brand: str = "") -> Path:
    kind = slide.kind if slide.kind in SENSE_KINDS and (slide.data or slide.kind == "closer") else "text"
    fn = {"summary": _summary, "chart": _chart, "story": _story, "compare": _compare, "closer": _closer,
          "text": _text}[kind]
    img = fn(post, slide, n, s, brand)
    return _save(img, out_path)


def _summary(post, sl, n, s, brand):
    accent = _rgb(s.accent)
    data = sl.data or {}
    img = Image.new("RGB", CANVAS, PAPER)
    ph = _photo(sl.image, (W - 2 * M, 250))
    y0 = 250
    if ph:
        img.paste(ph, (M, 150))
        y0 = 510
    d = ImageDraw.Draw(img)
    if ph:
        _credit(d, sl.image, (W - M - 12, 372), fg=WHITE, anchor_right=True)
    _chrome(img, d, brand, n, post.slide_count, dark=False, accent=accent, src=_sources(post), logo=s.logo_path)
    _sticker(d, (M, y0 - 76 if ph else 170), data.get("sticker") or "30초 요약", INK, accent)
    y = _draw_rich(d, sl.title, (M, y0), 58 if ph else 64, fg=INK, hl=accent, max_lines=2, minimum=44) + 20
    for i, row in enumerate((data.get("rows") or [])[:3]):
        d.line((M, y, W - M, y), fill=INK, width=3)
        y += 30
        d.text((M, y), f"Q{i + 1}", font=font("heavy", 30), fill=RED)
        d.text((M + 78, y), str(row.get("q", "")), font=font("bold", 30), fill=INK)
        y = _para(d, row.get("a", ""), (M + 78, y + 50), 34, INK, max_w=W - 2 * M - 78, kind="bold", gap=1.35,
                  max_lines=2) + 20
    d.line((M, y, W - M, y), fill=INK, width=3)
    return img


def _dark_bg(sl, post):
    img = Image.new("RGB", CANVAS, INK)
    ph = _photo(sl.image if sl.image.path else post.image, CANVAS, blur=6, dark=0.8)
    if ph:
        img.paste(ph, (0, 0))
    return img


def _chart(post, sl, n, s, brand):
    accent = _rgb(s.accent)
    data = sl.data or {}
    img = _dark_bg(sl, post)
    d = ImageDraw.Draw(img)
    _chrome(img, d, brand, n, post.slide_count, dark=True, accent=accent, src=_sources(post), logo=s.logo_path)
    _sticker(d, (M, 170), data.get("sticker") or "숫자로 보면", accent, INK)
    y = _draw_rich(d, sl.title, (M, 250), 72, hl=accent, max_lines=2, minimum=48)
    ctype = data.get("type", "bar")
    items = [x for x in data.get("items") or [] if isinstance(x, dict)]
    top = max(y + 40, 470)
    if ctype == "count" and data.get("count"):
        y = _count_grid(d, int(_num(data["count"])), top, accent)
    elif ctype == "before_after" and len(items) >= 2:
        y = _before_after(d, items[:2], top + 60, accent)
    elif items:
        y = _bars(d, items[:5], top, accent)
    if data.get("note"):
        _para(d, data["note"], (M, min(y + 30, 1120)), 30, SOFT, gap=1.45, max_lines=3)
    return img


def _bars(d, items, top, accent) -> int:
    base = 1120
    vals = [_num(x.get("value")) for x in items]
    mx = max(vals) or 1
    k = len(items)
    gap = 48
    bw = min(200, (W - 2 * M - gap * (k - 1)) / k)
    x = M + (W - 2 * M - (bw * k + gap * (k - 1))) / 2
    hl = next((i for i, it in enumerate(items) if it.get("highlight")), k - 1)
    for i, (it, v) in enumerate(zip(items, vals)):
        h = max(8, (base - top - 140) * v / mx)
        note = str(it.get("note", ""))
        neg = note.strip().startswith(("-", "−", "▼"))
        col = accent if i == hl else (RED if neg else WHITE)
        d.rounded_rectangle((x, base - h, x + bw, base), radius=14, fill=col)
        lab = str(it.get("display") or it.get("value"))
        f = font("heavy", 44 if bw > 150 else 34)
        d.text((x + bw / 2 - f.getlength(lab) / 2, base - h - 62), lab, font=f, fill=WHITE)
        if note:
            fn = font("bold", 28)
            d.text((x + bw / 2 - fn.getlength(note) / 2, base - h - 102), note, font=fn, fill=RED if neg else accent)
        fl = font("bold", 30)
        name = _clip(str(it.get("label", "")), fl, bw + gap - 8)
        d.text((x + bw / 2 - fl.getlength(name) / 2, base + 20), name, font=fl, fill=MUTE)
        x += bw + gap
    d.line((M, base, W - M, base), fill=GREY, width=3)
    return base + 70


def _before_after(d, items, top, accent) -> int:
    vals = [_num(x.get("value")) for x in items]
    mx = max(vals) or 1
    y = top
    for i, (it, v) in enumerate(zip(items, vals)):
        d.text((M, y), str(it.get("label", "")), font=font("bold", 32), fill=(207, 207, 207))
        wv = (W - 2 * M) * max(0.08, v / (mx * 1.02))
        col = accent if i == len(items) - 1 else (90, 90, 90)
        d.rounded_rectangle((M, y + 56, M + wv, y + 140), radius=16, fill=col)
        lab = str(it.get("display") or it.get("value"))
        d.text((M + 30, y + 68), lab, font=font("heavy", 50), fill=INK if i == len(items) - 1 else WHITE)
        y += 230
    return y


def _count_grid(d, count: int, top, accent) -> int:
    """'350kg = 1kg 골드바 350개'처럼 개수를 작은 블록으로. 최대 500개."""
    count = max(1, min(count, 500))
    cols = 25 if count > 100 else 10 if count > 20 else 5
    cw = (W - 2 * M) / cols
    ch = min(cw * 0.75, 44 if count > 100 else 80)
    for k in range(count):
        r, c = divmod(k, cols)
        x, y = M + c * cw, top + r * ch
        d.rounded_rectangle((x + 3, y + 3, x + cw - 3, y + ch - 6), radius=4, fill=accent)
    return int(top + (count - 1) // cols * ch + ch + 10)


def _story(post, sl, n, s, brand):
    accent = _rgb(s.accent)
    data = sl.data or {}
    img = Image.new("RGB", CANVAS, PAPER)
    d = ImageDraw.Draw(img)
    thumb = _photo(sl.image, (300, 280))
    if thumb:
        frame = Image.new("RGB", (324, 304), WHITE)
        frame.paste(thumb, (12, 12))
        frame = frame.convert("RGBA").rotate(-4, expand=True, resample=Image.BICUBIC)
        img.paste(frame, (W - M - frame.width + 10, 140), frame)
        _credit(d, sl.image, (W - M, 140 + frame.height + 2), fg=(120, 116, 108), anchor_right=True)
    _chrome(img, d, brand, n, post.slide_count, dark=False, accent=accent, src=_sources(post), logo=s.logo_path)
    _sticker(d, (M, 170), data.get("sticker") or "무슨 일이 있었냐면", INK, accent)
    y = _draw_rich(d, sl.title, (M, 250), 68, fg=INK, hl=accent, max_lines=2, minimum=46,
                   max_w=(W - 2 * M - 330) if thumb else W - 2 * M)
    steps = [x for x in data.get("steps") or [] if isinstance(x, dict)][:4]
    y = max(y + 50, 520)
    if data.get("style") == "flow":
        _flow(d, steps, y, accent)
    else:
        _timeline(d, steps, y)
    return img


def _timeline(d, steps, y) -> None:
    y_start = y
    for st in steps:
        c = {"bad": RED, "good": (90, 122, 0)}.get(st.get("tone"), INK)
        d.ellipse((M, y + 6, M + 32, y + 38), fill=c)
        tag = str(st.get("tag", ""))
        d.text((M + 58, y), tag, font=font("heavy", 30), fill=c)
        hx = M + 58 + max(110, font("heavy", 30).getlength(tag) + 24)
        d.text((hx, y - 2), _clip(str(st.get("head", "")), font("bold", 38), W - M - hx), font=font("bold", 38), fill=INK)
        y = _para(d, st.get("body", ""), (hx, y + 54), 28, (68, 68, 68), max_w=W - M - hx, gap=1.4, max_lines=2) + 34
    if len(steps) > 1:
        d.line((M + 16, y_start + 44, M + 16, y - 70), fill=(189, 184, 172), width=4)


def _flow(d, steps, y, accent) -> None:
    for i, st in enumerate(steps[:3]):
        d.rounded_rectangle((M, y, W - M, y + 170), radius=24, fill=WHITE, outline=INK, width=3)
        d.text((M + 40, y + 34), str(i + 1), font=font("heavy", 64), fill=RED if i == 0 else INK)
        d.text((M + 128, y + 38), _clip(str(st.get("head", "")), font("bold", 38), W - 2 * M - 160), font=font("bold", 38), fill=INK)
        d.text((M + 128, y + 98), _clip(str(st.get("body", "")), font("regular", 28), W - 2 * M - 160),
               font=font("regular", 28), fill=(85, 85, 85))
        y += 170
        if i < min(3, len(steps)) - 1:
            d.polygon([(W / 2 - 22, y + 14), (W / 2 + 22, y + 14), (W / 2, y + 44)], fill=INK)
            y += 58


def _compare(post, sl, n, s, brand):
    accent = _rgb(s.accent)
    data = sl.data or {}
    img = _dark_bg(sl, post)
    d = ImageDraw.Draw(img)
    _chrome(img, d, brand, n, post.slide_count, dark=True, accent=accent, src=_sources(post), logo=s.logo_path)
    _sticker(d, (M, 170), data.get("sticker") or "이게 얼마나냐면", accent, INK)
    _draw_rich(d, sl.title, (M, 250), 68, hl=accent, max_lines=2, minimum=46)
    sides = [data.get("left") or {}, data.get("right") or {}]
    if not any(sd.get("highlight") for sd in sides):
        sides[1]["highlight"] = True
    cw = (W - 2 * M - 20) / 2
    for i, sd in enumerate(sides):
        x0 = M + i * (cw + 20)
        hl = bool(sd.get("highlight"))
        bg, fg = (accent, INK) if hl else (GREY, WHITE)
        d.rounded_rectangle((x0, 520, x0 + cw, 1000), radius=28, fill=bg)
        f = font("heavy", 50)
        d.text((x0 + 36, 556), _clip(str(sd.get("name", "")), f, cw - 72), font=f, fill=fg)
        d.text((x0 + 36, 626), _clip(str(sd.get("sub", "")), font("bold", 28), cw - 72), font=font("bold", 28), fill=fg)
        val = str(sd.get("value", ""))
        size = 120
        while size > 56 and font("heavy", size).getlength(val) > cw - 72:
            size -= 8
        d.text((x0 + 36, 960 - size * 1.25), val, font=font("heavy", size), fill=fg)
        if hl and sd.get("badge"):
            _sticker(d, (x0 + 36, 700), str(sd["badge"]), INK, accent, size=26)
    if data.get("note"):
        _para(d, data["note"], (M, 1050), 32, SOFT, gap=1.45, max_lines=3)
    return img


def _closer(post, sl, n, s, brand):
    accent = _rgb(s.accent)
    img = Image.new("RGB", CANVAS, accent)
    d = ImageDraw.Draw(img)
    name = brand or "NowAry."
    d.text((M, 62), name, font=font("heavy", 34), fill=INK)
    d.text((M, 230), (sl.data or {}).get("sticker") or "오늘의 한 줄", font=font("bold", 34), fill=INK)
    d.line((M, 290, M + 128, 290), fill=INK, width=6)
    y = _draw_rich(d, sl.title, (M, 340), 92, fg=INK, hl=INK, hl_fg=accent, max_lines=4, minimum=60)
    _para(d, sl.body, (M, y + 30), 34, INK, kind="bold", gap=1.45, max_lines=4)
    src = _sources(post)
    if src:
        d.text((M, H - 200), "출처", font=font("bold", 24), fill=INK)
        _para(d, src, (M, H - 160), 24, INK, gap=1.4, max_lines=2)
    return img


def _text(post, sl, n, s, brand):
    """구조 데이터가 없는 카드 (예전 배치·샘플): 크림 배경 + 제목 + 본문."""
    accent = _rgb(s.accent)
    img = Image.new("RGB", CANVAS, PAPER)
    d = ImageDraw.Draw(img)
    ph = _photo(sl.image, (W - 2 * M, 360))
    y = 250
    if ph:
        img.paste(ph, (M, 150))
        _credit(d, sl.image, (W - M - 12, 482), fg=WHITE, anchor_right=True)
        y = 570
    _chrome(img, d, brand, n, post.slide_count, dark=False, accent=accent, src=_sources(post), logo=s.logo_path)
    d.text((M, y - 10), f"{n - 1:02d}", font=font("heavy", 72), fill=RED)
    y = _draw_rich(d, sl.title, (M, y + 80), 60, fg=INK, hl=accent, max_lines=2, minimum=42) + 24
    _para(d, sl.body, (M, y), 36, INK, gap=1.55, max_lines=8)
    return img
