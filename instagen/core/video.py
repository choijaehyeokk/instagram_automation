"""장면(scene) 목록 → 세로 릴스 mp4 (1080x1920, 30fps, 무음).

scene = (초, 그리기) — 그리기는 PIL 이미지(정지 화면)이거나 t(0~1) → 이미지 함수(타이머 같은 움직이는 화면).
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Union

import numpy as np
from PIL import Image

W, H, FPS = 1080, 1920, 30
Frame = Union[Image.Image, Callable[[float], Image.Image]]


def write(scenes: list[tuple[float, Frame]], out: Path, fade_sec: float = 0.15) -> Path:
    import imageio_ffmpeg

    out.parent.mkdir(parents=True, exist_ok=True)
    writer = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", quality=8,
                                         pix_fmt_out="yuv420p", macro_block_size=8,
                                         output_params=["-movflags", "+faststart"])
    writer.send(None)

    def frame(fr: Frame, t: float) -> Image.Image:
        img = fr(t) if callable(fr) else fr
        img = img.convert("RGB")
        return img if img.size == (W, H) else img.resize((W, H))

    try:
        for i, (sec, fr) in enumerate(scenes):
            n = max(1, int(sec * FPS))
            nxt = scenes[i + 1][1] if i + 1 < len(scenes) else None
            fade_n = int(fade_sec * FPS) if nxt is not None else 0
            static = None if callable(fr) else np.asarray(frame(fr, 0), dtype=np.uint8).tobytes()
            for k in range(n):
                t = k / max(1, n - 1)
                if nxt is not None and k >= n - fade_n:
                    a = (k - (n - fade_n) + 1) / (fade_n + 1)
                    img = Image.blend(frame(fr, t), frame(nxt, 0), a)
                    writer.send(np.asarray(img, dtype=np.uint8).tobytes())
                elif static is not None:
                    writer.send(static)
                else:
                    writer.send(np.asarray(frame(fr, t), dtype=np.uint8).tobytes())
    finally:
        writer.close()
    return out
