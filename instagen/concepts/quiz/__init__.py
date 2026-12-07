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


@lru_cache(maxsize=1)
def _paper() -> Image.Image:
    rnd = random.Random(7)
    base = Image.new("RGB", (D.W // 4, D.H // 4), PAPER)
    px = base.load()
    for y in range(base.height):
        for x in range(base.width):
            n = rnd.randint(-7, 7)
            r, g, b = px[x, y]
            px[x, y] = (r + n, g + n, b + n - 1)
    img = base.resize((D.W, D.H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.6))
    d = ImageDraw.Draw(img)
    d.rectangle((36, 36, D.W - 37, D.H - 37), outline=NAVY, width=9)
    d.rectangle((56, 56, D.W - 57, D.H - 57), outline=NAVY, width=3)
    return img


def _f(weight: str, size: int):
    return D.font(SERIF, weight, size)


def _header(img, d, spec: dict, handle: str, logo: str, right: str = "") -> int:
    lg = D.logo_circle(logo, 92)
    x = M
    if lg:
        img.paste(lg, (M, 96), lg)
        x = M + 112
    d.text((x, 104), "상식평가원", font=_f("black", 40), fill=NAVY)
    d.text((x, 154), f"제 {spec.get('round', 1)}회 상식 능력 평가", font=_f("regular", 26), fill=INK2)
    if right:
        f = _f("bold", 30)
        d.text((D.W - M - f.getlength(right), 128), right, font=f, fill=NAVY)
    d.line((M, 222, D.W - M, 222), fill=NAVY, width=4)
    d.line((M, 232, D.W - M, 232), fill=NAVY, width=1)
    return 232


def _footer(d, handle: str) -> None:
    f = _f("bold", 28)
    d.line((M, D.H - 170, D.W - M, D.H - 170), fill=NAVY, width=1)
    D.center_text(d, D.W / 2, D.H - 146, handle, f, NAVY)


def cover(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _paper().copy()
    d = ImageDraw.Draw(img)
    cx = D.W / 2
    lg = D.logo_circle(logo, 300)
    if lg:
        img.paste(lg, (int(cx - 150), 170), lg)
    D.center_text(d, cx, 520, "상식평가원", _f("black", 44), INK2)
    D.center_text(d, cx, 600, f"제 {spec.get('round', 1)}회", _f("bold", 60), NAVY)
    D.center_text(d, cx, 690, "상식 능력 평가", _f("black", 120), NAVY)
    sub = str(spec.get("title") or "기초부터 심화까지")
    D.center_text(d, cx, 860, sub, _f("regular", 42), INK2)
    # 문항 정보표
    qs = spec.get("questions") or []
    top, rh = 990, int(min(84, 640 / (len(spec.get("questions") or []) + 1)))
    x0, x1 = M + 30, D.W - M - 30
    d.rectangle((x0, top, x1, top + rh * (len(qs) + 1)), outline=NAVY, width=3)
    hf, cf = _f("bold", min(32, rh // 2 - 8)), _f("regular", min(34, rh // 2 - 6))
    cols = [x0, x0 + 170, x0 + 520, x1]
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
    y = top + rh * (len(qs) + 1) + 60
    D.center_text(d, cx, y, f"총 {len(qs)}문항  ·  문항당 {int(Q_SEC)}초", _f("bold", 38), NAVY)
    _footer(d, handle)
    return img


def _choice_boxes(n: int, top: int):
    gap, h = 26, 120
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
    # 문항 번호 + 과목 태그
    nf = _f("black", 88)
    d.text((M, 300), f"{i + 1}.", font=nf, fill=NAVY)
    kind = "객관식" if q.get("choices") else "주관식"
    tag = f"{q.get('field', '')} · {q.get('level', '')} · {kind}"
    # 태그를 번호 글자 높이에 맞춰 세로 가운데 정렬
    nb = d.textbbox((M, 300), f"{i + 1}.", font=nf)
    cy, nh = (nb[1] + nb[3]) / 2, nb[3] - nb[1]
    tf = _f("bold", 42)
    tb = d.textbbox((0, 0), tag, font=tf)
    bh = max(nh, tb[3] - tb[1] + 36)
    tx = nb[2] + 28
    d.rounded_rectangle((tx, cy - bh / 2, tx + tb[2] - tb[0] + 56, cy + bh / 2), radius=14, outline=NAVY, width=3)
    d.text((tx + 28 - tb[0], cy - (tb[1] + tb[3]) / 2), tag, font=tf, fill=NAVY)
    f, lines = D.fit(str(q.get("q", "")), SERIF, "black", 70, D.W - 2 * M, 4, 44)
    y = D.text_block(d, (M, 450), lines, f, NAVY, spacing=1.36)
    choices = q.get("choices") or []
    ans = str(q.get("answer", ""))
    y = max(y + 60, 760)
    if choices:
        cf, nf2 = _f("bold", 48), _f("black", 36)
        for k, (box, c) in enumerate(zip(_choice_boxes(len(choices), y), choices)):
            d.rectangle(box, outline=NAVY, width=2, fill="#F6F1E6")
            r = 30
            cx, cy = box[0] + 70, (box[1] + box[3]) / 2
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=NAVY, width=3)
            D.center_text(d, cx, cy - 22, str(k + 1), nf2, NAVY)
            d.text((box[0] + 136, cy - 30), str(c), font=cf, fill=NAVY)
            if reveal and str(c).strip() == ans.strip():
                _stamp_circle(img, (box[0] + 20, box[1] - 18, box[0] + 136 + cf.getlength(str(c)) + 60, box[3] + 18))
                d = ImageDraw.Draw(img)
        y = _choice_boxes(len(choices), y)[-1][3]
    else:
        lf = _f("bold", 44)
        d.text((M + 10, y + 40), "정답", font=lf, fill=NAVY)
        d.line((M + 150, y + 100, D.W - M - 10, y + 100), fill=NAVY, width=3)
        if reveal:
            af = D.font("nanumpen", "regular", 110)
            d.text((M + 200, y - 4), ans, font=af, fill=RED)
            _stamp_circle(img, (M + 160, y - 10, M + 240 + af.getlength(ans) + 40, y + 130))
            d = ImageDraw.Draw(img)
        y += 140
    if reveal:
        # 채점 표시 + 해설
        sf = _f("black", 44)
        mark = f"정답  {ans}"
        d.text((M, y + 60), mark, font=sf, fill=RED)
        ex = str(q.get("explain", ""))
        if ex:
            eb = (M, y + 140, D.W - M, min(D.H - 200, y + 140 + 260))
            d.rectangle(eb, fill="#E6DECD")
            d.line((eb[0], eb[1], eb[0], eb[3]), fill=RED, width=6)
            d.text((eb[0] + 36, eb[1] + 28), "해설", font=_f("black", 32), fill=RED)
            ef, el = D.fit(ex, SERIF, "bold", 38, eb[2] - eb[0] - 72, 3, 28)
            D.text_block(d, (eb[0] + 36, eb[1] + 80), el, ef, NAVY, spacing=1.4)
    _footer(d, handle)
    return img


def with_timer(base: Image.Image, frac: float, secs: float) -> Image.Image:
    """남은 시간 막대 (frac 1 → 0)."""
    img = base.copy()
    d = ImageDraw.Draw(img)
    y = D.H - 270
    x0, x1 = M, D.W - M - 120
    d.rectangle((x0, y, x1, y + 34), outline=NAVY, width=3)
    w = (x1 - x0 - 10) * max(0.0, frac)
    col = NAVY if frac > 0.3 else RED
    if w > 0:
        d.rectangle((x0 + 5, y + 5, x0 + 5 + w, y + 29), fill=col)
    left = max(0, int(secs * frac + 0.999))
    f = _f("black", 64)
    d.text((x1 + 24, y - 20), str(left), font=f, fill=col)
    return img


def result(spec: dict, handle: str, logo: str) -> Image.Image:
    img = _paper().copy()
    d = ImageDraw.Draw(img)
    _header(img, d, spec, handle, logo, right="채점")
    cx = D.W / 2
    D.center_text(d, cx, 330, "채점 기준표", _f("black", 96), NAVY)
    qs = spec.get("questions") or []
    n = len(qs)
    rows = [(f"{n}문항", "상식 박사"), (f"{n - 1}문항", "우등생"), (f"{n - 2}문항", "합격"), (f"{max(0, n - 3)}문항 이하", "재응시")]
    top, rh = 520, 120
    x0, x1 = M + 30, D.W - M - 30
    d.rectangle((x0, top, x1, top + rh * len(rows)), outline=NAVY, width=3)
    f = _f("black", 50)
    for i, (a, b) in enumerate(rows):
        y = top + rh * i
        if i:
            d.line((x0, y, x1, y), fill=NAVY, width=1)
        D.center_text(d, (x0 + cx) / 2, y + 32, a, f, NAVY)
        D.center_text(d, (cx + x1) / 2, y + 32, b, f, RED if i == 0 else NAVY)
    d.line((cx, top, cx, top + rh * len(rows)), fill=NAVY, width=1)
    # 정답 한눈에
    y = top + rh * len(rows) + 90
    D.center_text(d, cx, y, "정답", _f("black", 46), NAVY)
    gap = min(66, (D.H - 330 - (y + 80)) / max(1, len(qs)))
    af = _f("bold", int(min(40, gap - 8)))
    for i, q in enumerate(qs):
        D.center_text(d, cx, y + 80 + i * gap, f"{i + 1}.  {q.get('answer', '')}", af, INK2)
    D.center_text(d, cx, D.H - 290, "자세한 해설은 본문에 정리", _f("bold", 36), NAVY)
    _footer(d, handle)
    return img


class QuizConcept(SpecConcept):
    name = "quiz"
    description = "상식 퀴즈 릴스 (5문항, 객관식·주관식)"
    sample_file = "quiz.json"
    REEL_VER = "2"
    light = True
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
        sc = [(3.0, cover(spec, h, lg))]
        for i in range(len(spec.get("questions") or [])):
            base = question(spec, i, h, lg)
            sc.append((Q_SEC, lambda t, b=base: with_timer(b, 1 - t, Q_SEC)))
            sc.append((A_SEC, question(spec, i, h, lg, reveal=True)))
        sc.append((4.0, result(spec, h, lg)))
        return sc
