"""카드뉴스 세트 → 릴스용 세로 영상 (1080x1920, 30fps, H.264 mp4, 무음).

각 카드를 9:16 화면 가운데에 놓고(위아래는 같은 카드를 흐리게 채움), 표지는 첫 프레임부터 천천히
확대되는 움직임으로 3초(정지 화면은 첫 0.5초에 넘겨진다), 나머지 카드는 글자 양에 맞춘 시간(durs)만큼 보여준다. 카드가 1장이면 그 한 장을 6초. 카드 사이는 짧은 크로스페이드. 음악은 인스타그램 앱에서 릴스 올릴 때 추가하면 된다.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30
VERSION = "5"  # 타이밍/효과를 바꾸면 올린다 → 예전 릴스는 다시 만든다


def _frame_base(card: Image.Image) -> tuple[Image.Image, Image.Image]:
    """(배경, 카드) — 배경은 카드를 화면 높이에 맞게 키워 흐리고 어둡게."""
    card = card.convert("RGB")
    scale = H / card.height
    bg = card.resize((int(card.width * scale), H), Image.Resampling.LANCZOS)
    left = (bg.width - W) // 2
    bg = bg.crop((left, 0, left + W, H)).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H)), 0.55)
    fit = card.resize((W, int(card.height * W / card.width)), Image.Resampling.LANCZOS)
    return bg, fit


def _render(bg: Image.Image, fit: Image.Image, t: float, zoom: float) -> Image.Image:
    z = 1.0 + zoom * t
    cw, ch = int(fit.width * z), int(fit.height * z)
    card = fit.resize((cw, ch), Image.Resampling.BILINEAR)
    # 화면 폭을 넘는 부분은 잘라서 가운데 정렬
    if cw > W:
        off = (cw - W) // 2
        card = card.crop((off, 0, off + W, ch))
    frame = bg.copy()
    # 4:5 카드를 세이프존 위치(y=230)에 → 위 상태바·릴스 탭, 아래 계정명·캡션에 안 가린다
    top = 230 if ch <= 1350 else (H - ch) // 2
    frame.paste(card, ((W - card.width) // 2, top))
    return frame


def _ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def make_reel(cards: list[Path], out: Path, *, cover_sec: float = 3.0, slide_sec: float = 4.0,
              fade_sec: float = 0.2, zoom: float = 0.0, single_sec: float = 6.0,
              durs: list[float] | None = None, cover_zoom: float = 0.06) -> Path:
    import imageio_ffmpeg

    if not cards:
        raise ValueError("카드가 없습니다.")
    bases = [_frame_base(Image.open(c)) for c in cards]
    # 카드 1장짜리 게시물(문장 릴스 등)은 한 장을 single_sec 동안 보여준다
    if not durs or len(durs) != len(cards):
        durs = [single_sec] if len(cards) == 1 else [cover_sec] + [slide_sec] * (len(cards) - 1)
    # 표지(첫 카드)만 첫 프레임부터 천천히 확대 → 피드에서 '움직이는 화면'으로 보인다
    zooms = [cover_zoom if (i == 0 and len(cards) > 1) else zoom for i in range(len(cards))]
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", quality=8,
                                         pix_fmt_out="yuv420p", macro_block_size=8,
                                         output_params=["-movflags", "+faststart"])
    writer.send(None)
    try:
        first = [_render(bg, fit, 0, 0) for bg, fit in bases]   # 각 카드의 시작 화면 (확대 전)
        for i, ((bg, fit), dur) in enumerate(zip(bases, durs)):
            n = max(1, int(dur * FPS))
            z = zooms[i]
            nxt = i + 1 < len(bases)
            fade_n = int(fade_sec * FPS) if nxt else 0
            static = None if z else np.asarray(first[i], dtype=np.uint8).tobytes()
            for k in range(n):
                fading = nxt and k >= n - fade_n
                if static is not None and not fading:
                    writer.send(static)
                    continue
                frame = _render(bg, fit, _ease_out(k / n), z) if z else first[i]
                if fading:
                    a = (k - (n - fade_n) + 1) / (fade_n + 1)
                    frame = Image.blend(frame, first[i + 1], a)
                writer.send(np.asarray(frame, dtype=np.uint8).tobytes())
    finally:
        writer.close()
    return out
