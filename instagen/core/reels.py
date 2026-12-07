"""카드뉴스 세트 → 릴스용 세로 영상 (1080x1920, 30fps, H.264 mp4, 무음).

각 카드를 9:16 화면 가운데에 고정해 놓고(위아래는 같은 카드를 흐리게 채움), 확대 없이
표지 2초 → 나머지 카드 4초씩 보여준다. 카드가 1장이면 그 한 장을 6초. 카드 사이는 짧은 크로스페이드. 음악은 인스타그램 앱에서 릴스 올릴 때 추가하면 된다.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30
VERSION = "4"  # 타이밍/효과를 바꾸면 올린다 → 예전 릴스는 다시 만든다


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


def make_reel(cards: list[Path], out: Path, *, cover_sec: float = 2.0, slide_sec: float = 4.0,
              fade_sec: float = 0.2, zoom: float = 0.0, single_sec: float = 6.0) -> Path:
    import imageio_ffmpeg

    if not cards:
        raise ValueError("카드가 없습니다.")
    bases = [_frame_base(Image.open(c)) for c in cards]
    # 카드 1장짜리 게시물(문장 릴스 등)은 한 장을 single_sec 동안 보여준다
    durs = [single_sec] if len(cards) == 1 else [cover_sec] + [slide_sec] * (len(cards) - 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    writer = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", quality=8,
                                         pix_fmt_out="yuv420p", macro_block_size=8,
                                         output_params=["-movflags", "+faststart"])
    writer.send(None)
    try:
        still = [_render(bg, fit, 0, 0) for bg, fit in bases] if not zoom else None
        for i, ((bg, fit), dur) in enumerate(zip(bases, durs)):
            n = int(dur * FPS)
            nxt = i + 1 < len(bases)
            fade_n = int(fade_sec * FPS) if nxt else 0
            static = np.asarray(still[i], dtype=np.uint8).tobytes() if still else None
            for k in range(n):
                fading = nxt and k >= n - fade_n
                if static is not None and not fading:
                    writer.send(static)
                    continue
                frame = still[i] if still else _render(bg, fit, k / n, zoom)
                if fading:
                    a = (k - (n - fade_n) + 1) / (fade_n + 1)
                    target = still[i + 1] if still else _render(*bases[i + 1], 0, zoom)
                    frame = Image.blend(frame, target, a)
                writer.send(np.asarray(frame, dtype=np.uint8).tobytes())
    finally:
        writer.close()
    return out
