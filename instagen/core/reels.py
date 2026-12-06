"""카드뉴스 세트 → 릴스용 세로 영상 (1080x1920, 30fps, H.264 mp4, 무음).

각 카드를 9:16 화면 가운데에 놓고(위아래는 같은 카드를 흐리게 확대해 채움), 천천히 확대(Ken Burns)하며
카드 사이를 크로스페이드로 넘긴다. 음악은 인스타그램 앱에서 릴스 올릴 때 추가하면 된다.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30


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
    frame.paste(card, ((W - card.width) // 2, (H - ch) // 2 - 40))
    return frame


def make_reel(cards: list[Path], out: Path, *, cover_sec: float = 3.5, slide_sec: float = 4.5,
              fade_sec: float = 0.45, zoom: float = 0.05) -> Path:
    import imageio_ffmpeg

    if not cards:
        raise ValueError("카드가 없습니다.")
    bases = [_frame_base(Image.open(c)) for c in cards]
    durs = [cover_sec] + [slide_sec] * (len(cards) - 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", quality=8,
                                         pix_fmt_out="yuv420p", macro_block_size=8,
                                         output_params=["-movflags", "+faststart"])
    writer.send(None)
    try:
        for i, ((bg, fit), dur) in enumerate(zip(bases, durs)):
            n = int(dur * FPS)
            nxt = bases[i + 1] if i + 1 < len(bases) else None
            fade_n = int(fade_sec * FPS) if nxt else 0
            for k in range(n):
                frame = _render(bg, fit, k / n, zoom)
                if nxt and k >= n - fade_n:
                    a = (k - (n - fade_n) + 1) / (fade_n + 1)
                    frame = Image.blend(frame, _render(nxt[0], nxt[1], 0, zoom), a)
                writer.send(np.asarray(frame, dtype=np.uint8).tobytes())
    finally:
        writer.close()
    return out
