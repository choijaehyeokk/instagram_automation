"""상식평가원 — 릴스 한 편 = 상식 능력 평가 1회차 (5문항, 객관식·주관식 섞음).

무드(프로필): 크림색 종이 + 네이비 잉크, 이중 테두리, 월계수·기둥 엠블럼 → 시험지 느낌. 정답은 빨간 채점 동그라미.
영상: 표지 → (문제 + 타이머 → 정답·해설) × 5 → 채점 기준표.
"""
from __future__ import annotations

import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from instagen.concepts.quiz import prompts
from instagen.concepts.spec_base import SpecConcept
from instagen.core import draw as D
from instagen.core.models import Post, load_json

PAPER = "#EFE8DA"
NAVY = "#1B2740"
INK2 = "#4A5470"
RED = "#C8102E"
SERIF = "nanummyeongjo"
Q_SEC, A_SEC = 5.0, 3.5
M = 96  # 본문 여백
H = D.CANVAS_H  # 4:5 캔버스 높이


@lru_cache(maxsize=1)
def _paper_full() -> Image.Image:
    """9:16 크림 종이 (테두리 없음). 릴스 배경으로 깔린다."""
    rnd = random.Random(7)
    base = Image.new("RGB", (D.W // 4, D.H // 4), PAPER)
    px = base.load()
    for y in range(base.height):
        for x in range(base.width):
            n = rnd.randint(-7, 7)
            r, g, b = px[x, y]
            px[x, y] = (r + n, g + n, b + n - 1)
    return base.resize((D.W, D.H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.6))


@lru_cache(maxsize=1)
def _paper() -> Image.Image:
    """4:5 시험지 캔버스(1080x1350) — 이중 테두리. 피드 게시물 그대로, 릴스에선 y=230에 붙는다."""
    img = D.canvas_from(_paper_full()).copy()
    d = ImageDraw.Draw(img)
    d.rectangle((26, 26, D.W - 27, H - 27), outline=NAVY, width=8)
    d.rectangle((44, 44, D.W - 45, H - 45), outline=NAVY, width=3)
    return img


def reel(canvas: Image.Image) -> Image.Image:
    return D.to_reel(canvas, _paper_full())


def _f(weight: str, size: int):
    return D.font(SERIF, weight, size)


def _header(img, d, spec: dict, handle: str, logo: str, right: str = "") -> int:
    lg = D.logo_circle(logo, 80)
    x = M
    if lg:
        img.paste(lg, (M, 76), lg)
        x = M + 98
    d.text((x, 80), "상식평가원", font=_f("black", 36), fill=NAVY)
    d.text((x, 126), f"제 {spec.get('round', 1)}회 상식 능력 평가", font=_f("regular", 24), fill=INK2)
    if right:
        f = _f("bold", 30)
        d.text((D.W - M - f.getlength(right), 100), right, font=f, fill=NAVY)
    d.line((M, 180, D.W - M, 180), fill=NAVY, width=4)
    d.line((M, 189, D.W - M, 189), fill=NAVY, width=1)
    return 189


def _footer(d, handle: str) -> None:
    f = _f("bold", 26)
    d.line((M, H - 112, D.W - M, H - 112), fill=NAVY, width=1)
    D.center_text(d, D.W / 2, H - 96, handle, f, NAVY)


def cover(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _paper().copy()
    d = ImageDraw.Draw(img)
    cx = D.W / 2
    lg = D.logo_circle(logo, 210)
    if lg:
        img.paste(lg, (int(cx - 105), 80), lg)
    D.center_text(d, cx, 310, "상식평가원", _f("black", 40), INK2)
    D.center_text(d, cx, 372, f"제 {spec.get('round', 1)}회", _f("bold", 54), NAVY)
    D.center_text(d, cx, 448, "상식 능력 평가", _f("black", 108), NAVY)
    sub = str(spec.get("title") or "기초부터 심화까지")
    D.center_text(d, cx, 590, sub, _f("regular", 38), INK2)
    # 문항 정보표
    qs = spec.get("questions") or []
    top = 670
    rh = int(min(70, 420 / (len(qs) + 1)))
    x0, x1 = M + 30, D.W - M - 30
    d.rectangle((x0, top, x1, top + rh * (len(qs) + 1)), outline=NAVY, width=3)
    hf, cf = _f("bold", min(30, rh // 2 - 6)), _f("regular", min(32, rh // 2 - 4))
    cols = [x0, x0 + 150, x0 + 480, x1]
    for k, head in enumerate(["문항", "과목", "난이도"]):
        D.center_text(d, (cols[k] + cols[k + 1]) / 2, top + (rh - hf.size) / 2 - 4, head, hf, NAVY)
    d.line((x0, top + rh, x1, top + rh), fill=NAVY, width=3)
    for i, q in enumerate(qs):
        y = top + rh * (i + 1)
        if i:
            d.line((x0, y, x1, y), fill=NAVY, width=1)
        kind = "객관식" if q.get("choices") else "주관식"
        for k, val in enumerate([f"{i + 1}", f"{q.get('field', '')} · {kind}", str(q.get("level", ""))]):
            D.center_text(d, (cols[k] + cols[k + 1]) / 2, y + (rh - cf.size) / 2 - 4, val, cf, NAVY)
    for c in cols[1:-1]:
        d.line((c, top, c, top + rh * (len(qs) + 1)), fill=NAVY, width=1)
    y = top + rh * (len(qs) + 1) + 36
    D.center_text(d, cx, y, f"총 {len(qs)}문항  ·  문항당 {int(Q_SEC)}초", _f("bold", 36), NAVY)
    _footer(d, handle)
    return img


def _choice_boxes(n: int, top: float, compact: bool = False):
    gap, h = (12, 74) if compact else (18, 100)
    return [(M + 10, top + i * (h + gap), D.W - M - 10, top + i * (h + gap) + h) for i in range(n)]


def _stamp_circle(img, box, width=9) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(box, outline=(*D.rgb(RED), 225), width=width)
    img.paste(layer, (0, 0), layer)


def question(spec: dict, i: int, handle: str, logo: str, reveal: bool = False) -> Image.Image:
    qs = spec.get("questions") or []
    q = qs[i]
    img = _paper().copy()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, handle, logo, right=f"{i + 1} / {len(qs)}")
    # 문항 번호 + 과목 태그 (태그는 번호 글자 높이에 맞춰 세로 가운데)
    nf = _f("black", 80)
    d.text((M, 214), f"{i + 1}.", font=nf, fill=NAVY)
    kind = "객관식" if q.get("choices") else "주관식"
    tag = f"{q.get('field', '')} · {q.get('level', '')} · {kind}"
    nb = d.textbbox((M, 214), f"{i + 1}.", font=nf)
    cy, nh = (nb[1] + nb[3]) / 2, nb[3] - nb[1]
    tf = _f("bold", 38)
    tb = d.textbbox((0, 0), tag, font=tf)
    bh = max(nh, tb[3] - tb[1] + 32)
    tx = nb[2] + 26
    d.rounded_rectangle((tx, cy - bh / 2, tx + tb[2] - tb[0] + 52, cy + bh / 2), radius=14, outline=NAVY, width=3)
    d.text((tx + 26 - tb[0], cy - (tb[1] + tb[3]) / 2), tag, font=tf, fill=NAVY)
    f, lines = D.fit(str(q.get("q", "")), SERIF, "black", 62, D.W - 2 * M, 3, 40)
    y = D.text_block(d, (M, 346), lines, f, NAVY, spacing=1.34)
    choices = q.get("choices") or []
    ans = str(q.get("answer", ""))
    y = max(y + 44, 600)
    if choices:
        boxes = _choice_boxes(len(choices), y, compact=reveal)
        cf, nf2 = _f("bold", 38 if reveal else 46), _f("black", 30 if reveal else 34)
        for k, (box, c) in enumerate(zip(boxes, choices)):
            right = str(c).strip() == ans.strip()
            d.rectangle(box, outline=NAVY, width=2, fill="#F6F1E6")
            r = 24 if reveal else 28
            cx, cy = box[0] + 60, (box[1] + box[3]) / 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=NAVY, width=3)
            D.center_text(d, cx, cy - nf2.size * 0.6, str(k + 1), nf2, NAVY)
            d.text((box[0] + 118, cy - cf.size * 0.62), str(c), font=cf, fill=NAVY if not reveal or right else INK2)
            if reveal and right:
                _stamp_circle(img, (box[0] + 14, box[1] - 14, box[0] + 118 + cf.getlength(str(c)) + 50, box[3] + 14))
                d = ImageDraw.Draw(img)
        y = boxes[-1][3]
    else:
        lf = _f("bold", 42)
        d.text((M + 10, y + 34), "정답", font=lf, fill=NAVY)
        d.line((M + 140, y + 92, D.W - M - 10, y + 92), fill=NAVY, width=3)
        if reveal:
            af = D.font("nanumpen", "regular", 100)
            d.text((M + 190, y - 6), ans, font=af, fill=RED)
            _stamp_circle(img, (M + 150, y - 10, M + 230 + af.getlength(ans) + 40, y + 120))
            d = ImageDraw.Draw(img)
        y += 120
    if reveal:
        # 채점 표시 + 해설 (아래 계정명 자리를 침범하지 않게 H-130 위에서 끝)
        sf = _f("black", 40)
        d.text((M, y + 26), f"정답  {ans}", font=sf, fill=RED)
        ex = str(q.get("explain", ""))
        if ex:
            eb = (M, y + 90, D.W - 130, min(H - 130, y + 90 + 220))  # 오른쪽 아래 릴스 버튼 자리 비움
            d.rectangle(eb, fill="#E6DECD")
            d.line((eb[0], eb[1], eb[0], eb[3]), fill=RED, width=6)
            d.text((eb[0] + 32, eb[1] + 20), "해설", font=_f("black", 30), fill=RED)
            ef, el = D.fit(ex, SERIF, "bold", 34, eb[2] - eb[0] - 64, 3, 24)
            while len(el) * ef.size * 1.38 > eb[3] - eb[1] - 80 and ef.size > 22:
                ef, el = D.fit(ex, SERIF, "bold", ef.size - 2, eb[2] - eb[0] - 64, 3, 22)
            D.text_block(d, (eb[0] + 32, eb[1] + 68), el, ef, NAVY, spacing=1.38)
    _footer(d, handle)
    return img


def with_timer(base: Image.Image, frac: float, secs: float) -> Image.Image:
    """남은 시간 막대 (frac 1 → 0). 오른쪽 아래 좋아요 버튼 자리를 피해 숫자를 왼쪽에 둔다."""
    img = base.copy()
    d = ImageDraw.Draw(img)
    y = H - 190
    left = max(0, int(secs * frac + 0.999))
    col = NAVY if frac > 0.3 else RED
    f = _f("black", 56)
    d.text((M, y - 18), str(left), font=f, fill=col)
    x0, x1 = M + 70, D.W - M
    d.rectangle((x0, y, x1, y + 30), outline=NAVY, width=3)
    w = (x1 - x0 - 10) * max(0.0, frac)
    if w > 0:
        d.rectangle((x0 + 5, y + 5, x0 + 5 + w, y + 25), fill=col)
    return img


def result(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _paper().copy()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, handle, logo, right="채점")
    cx = D.W / 2
    D.center_text(d, cx, 230, "채점 기준표", _f("black", 84), NAVY)
    qs = spec.get("questions") or []
    n = len(qs)
    rows = [(f"{n}문항", "상식 박사"), (f"{n - 1}문항", "우등생"), (f"{n - 2}문항", "합격"), (f"{max(0, n - 3)}문항 이하", "재응시")]
    top, rh = 370, 92
    x0, x1 = M + 30, D.W - M - 30
    d.rectangle((x0, top, x1, top + rh * len(rows)), outline=NAVY, width=3)
    f = _f("black", 44)
    for i, (a, b) in enumerate(rows):
        y = top + rh * i
        if i:
            d.line((x0, y, x1, y), fill=NAVY, width=1)
        D.center_text(d, (x0 + cx) / 2, y + 22, a, f, NAVY)
        D.center_text(d, (cx + x1) / 2, y + 22, b, f, RED if i == 0 else NAVY)
    d.line((cx, top, cx, top + rh * len(rows)), fill=NAVY, width=1)
    # 정답 한눈에
    y = top + rh * len(rows) + 44
    D.center_text(d, cx, y, "정답", _f("black", 42), NAVY)
    end = H - 190
    gap = min(58, (end - (y + 66)) / max(1, n))
    af = _f("bold", int(min(38, gap - 8)))
    for i, q in enumerate(qs):
        D.center_text(d, cx, y + 66 + i * gap, f"{i + 1}.  {q.get('answer', '')}", af, INK2)
    D.center_text(d, cx, H - 168, "자세한 해설은 본문에 정리", _f("bold", 32), NAVY)
    _footer(d, handle)
    return img


class QuizConcept(SpecConcept):
    name = "quiz"
    description = "상식 퀴즈 릴스 (5문항, 객관식·주관식)"
    sample_file = "quiz.json"
    REEL_VER = "3"
    light = True
    chunk = 3  # 편마다 여러 문항이라 API 1회에 3편씩
    SYSTEM, USER, MANUAL_USER = prompts.SYSTEM, prompts.USER, prompts.MANUAL_USER

    def dedupe_keys(self, post: dict) -> list[str]:
        spec = post.get("extra", {}).get("spec", {}) if "extra" in post else post.get("spec", {})
        return [str(q.get("q", "")) for q in spec.get("questions") or []]

    def filter_items(self, items: list[dict], recent: list[str]) -> list[dict]:
        """이미 낸 문제와 같거나 비슷한 문항은 빼고, (문항 수 - 1)개 이상 남은 회차만 쓴다."""
        out = []
        for d in items:
            qs = (d.get("spec") or {}).get("questions") or []
            texts = self.drop_similar_text([str(q.get("q", "")) for q in qs], recent, threshold=0.8)
            keep = [q for q in qs if str(q.get("q", "")) in texts]
            if len(keep) >= max(2, self._q - 1):
                d["spec"]["questions"] = keep[:self._q]
                out.append(d)
                recent = recent + texts
        return out

    def post_from(self, pid: str, d: dict) -> Post:
        p = super().post_from(pid, d)
        spec = p.extra["spec"]
        if "round" not in spec:
            nxt = getattr(self, "_next_round", None) or int(self.account.options.get("round_start", 1))
            spec["round"], self._next_round = nxt, nxt + 1
        p.headline = f"제 {spec['round']}회 상식 능력 평가"
        p.category = "퀴즈"
        return p

    _q = 5

    def prompt_vars(self, count: int, topic: str) -> dict:
        return {"q": self._q}

    def auto(self, count: int | None = None, topic: str = "", questions: int | None = None, **_) -> list[Post]:
        """게시물(릴스) count개, 각 questions문항. 회차 번호는 설정의 '회차 시작 번호'부터 매기고, 끝나면 다음 번호로 넘긴다."""
        self._q = int(questions or self.account.options.get("questions", 5))
        self._next_round = int(self.account.options.get("round_start", 1))
        before = len(self.load())
        posts = super().auto(count=count, topic=topic)
        new = posts[before:]
        if new and not self.sample:
            self._advance_round(max(int(p.extra["spec"].get("round", 0)) for p in new) + 1)
        return posts

    def manual(self, uploads, use_upload_as_background=False, note="", **opts) -> list[Post]:
        self._q = int(self.account.options.get("questions", 5))
        self._next_round = int(self.account.options.get("round_start", 1))
        before = len(self.load())
        posts = super().manual(uploads, use_upload_as_background, note, **opts)
        if posts[before:]:
            self._advance_round(max(int(p.extra["spec"].get("round", 0)) for p in posts[before:]) + 1)
        return posts

    def _advance_round(self, nxt: int) -> None:
        from instagen import accounts as A

        acc = A.load(self.account.id)
        acc.options["round_start"] = nxt
        acc.save()
        self.account.options["round_start"] = nxt

    def card_paths(self, post: Post) -> list[Path]:
        n = len(post.extra.get("spec", {}).get("questions") or [])
        return [self.card_path(post, k) for k in range(1, 2 * n + 3)]

    def frames(self, post: Post):
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        n = len(spec.get("questions") or [])
        out = [cover(spec, h, lg)]
        for i in range(n):
            out.append(with_timer(question(spec, i, h, lg), 1.0, Q_SEC))
            out.append(question(spec, i, h, lg, reveal=True))
        out.append(result(spec, h, lg))
        return out

    def scenes(self, post: Post):
        spec, h, lg = post.extra.get("spec", {}), self.account.handle, self.account.spec.logo_path
        sc = [(3.0, reel(cover(spec, h, lg)))]
        for i in range(len(spec.get("questions") or [])):
            base = question(spec, i, h, lg)
            sc.append((Q_SEC, lambda t, b=base: reel(with_timer(b, 1 - t, Q_SEC))))
            sc.append((A_SEC, reel(question(spec, i, h, lg, reveal=True))))
        sc.append((4.0, reel(result(spec, h, lg))))
        return sc
