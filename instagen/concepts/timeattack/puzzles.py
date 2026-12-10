"""TIME ATTACK 새 문제 유형: 그리기 + 정답 자동 계산·검산.

kind 목록 (기존 sequence / equations / grid / text 외)
- cubes      큐브 세기: 쌓은 정육면체를 타이머 동안 왼쪽→오른쪽으로 360° 천천히 돌린다. heights(평면도 높이표)로 정답 자동 계산
- matrix     멘사 행렬: 3×3 도형 칸 중 마지막 칸을 보기(A~F)에서 고른다
- spot       다른 하나 찾기: 같은 글자/숫자 사이에 하나만 다른 것 (예: 웃 사이 옷)
- count      도형 세기: 격자 속 정사각형·직사각형, 부채꼴 속 삼각형 개수 (공식으로 자동 계산)
- flash      플래시 암산: 시작 수에 연산이 하나씩 화면에 지나간다
- calc       암산식: 한 줄 식 (곱셈·나눗셈 먼저)
- rule       연산 규칙: 3 ◆ 2 = 11 같은 새 연산의 규칙 찾기 (formula로 모든 줄 검산)
- matchstick 성냥개비: 하나만 옮겨 식을 맞춘다 (가능한 답이 딱 하나인지 코드가 확인)

normalize(spec)이 정답·풀이를 채우고, 문제가 틀렸으면 PuzzleError를 낸다 → 그 문제는 버린다.
"""
from __future__ import annotations

import ast
import math
import random
from fractions import Fraction
from itertools import combinations
from math import comb

from PIL import Image, ImageDraw, ImageFilter

from instagen.core import draw as D

FONT = "pretendard"
WHITE = "#F5F0FF"
DIM = "#9C8CB9"
NEON = "#A855F7"
CELL_BG = "#1A1030"
CELL_LINE = "#5B3F8C"

NEW_KINDS = {"cubes": "큐브 세기", "matrix": "멘사 행렬", "spot": "다른 하나 찾기", "count": "도형 세기",
             "flash": "플래시 암산", "calc": "암산", "rule": "연산 규칙", "matchstick": "성냥개비"}
QUESTIONS = {"cubes": "정육면체는 모두 몇 개", "matrix": "?에 들어갈 그림은", "spot": "다른 하나는 어디에",
             "count": "", "flash": "최종 결과는", "calc": "암산으로 답은", "rule": "?에 들어갈 수는",
             "matchstick": "성냥개비 1개만 옮겨 식을 맞춰라"}


class PuzzleError(ValueError):
    pass


# =====================================================================
# 정답 계산 · 검산
# =====================================================================
def _num(v) -> str:
    v = Fraction(v)
    if v.denominator != 1:
        raise PuzzleError(f"정수가 아닌 값 {v}")
    return str(v.numerator)


_OPS = {"+": "+", "-": "-", "−": "-", "–": "-", "×": "*", "x": "*", "X": "*", "*": "*", "÷": "/", "/": "/"}


def _eval(expr: str, env: dict | None = None) -> Fraction:
    """안전한 사칙연산 (Fraction). ×÷−, ^·² 지원."""
    s = str(expr)
    for a, b in _OPS.items():
        if a not in "+-*/":
            s = s.replace(a, b)
    s = s.replace("^", "**").replace("²", "**2").replace("³", "**3")
    env = {k: Fraction(v) for k, v in (env or {}).items()}

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return Fraction(n.value)
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div):
                if b == 0:
                    raise PuzzleError("0으로 나눔")
                return a / b
            if isinstance(n.op, ast.Mod):
                return a % b
            if isinstance(n.op, ast.Pow) and b.denominator == 1 and 0 <= b <= 4:
                return a ** int(b)
        raise PuzzleError(f"계산할 수 없는 식: {expr}")

    try:
        return ev(ast.parse(s, mode="eval"))
    except SyntaxError as e:
        raise PuzzleError(f"식 오류: {expr}") from e


def _flash_values(spec) -> list[Fraction]:
    v = Fraction(int(spec["start"]))
    out = [v]
    for st in spec.get("steps") or []:
        st = str(st).strip()
        op, n = st[0], st[1:].strip()
        if op not in _OPS:
            raise PuzzleError(f"연산 오류 {st}")
        v = _eval(f"({v}){_OPS[op]}({n})")
        if v.denominator != 1:
            raise PuzzleError(f"{st}에서 나누어떨어지지 않음")
        out.append(v)
    return out


def count_figure(spec) -> int:
    fig, n, m = spec.get("figure", "squares"), int(spec.get("n", 3)), int(spec.get("m", spec.get("n", 3)))
    if fig == "squares":
        return sum((n - k + 1) * (m - k + 1) for k in range(1, min(n, m) + 1))
    if fig == "rectangles":
        return comb(n + 1, 2) * comb(m + 1, 2)
    if fig == "triangles":  # 꼭짓점에서 내려온 안쪽 선 n개, 가로선 m개(밑변 포함)
        return comb(n + 2, 2) * m
    raise PuzzleError(f"모르는 figure {fig}")


def _cube_heights(spec) -> list[list[int]]:
    hs = [[max(0, int(h)) for h in row] for row in spec.get("heights") or []]
    if not hs or not any(any(r) for r in hs):
        raise PuzzleError("heights 없음")
    w = max(len(r) for r in hs)
    hs = [r + [0] * (w - len(r)) for r in hs]
    if len(hs) > 6 or w > 6 or max(max(r) for r in hs) > 6:
        raise PuzzleError("큐브 구조가 너무 큼 (최대 6×6, 높이 6)")
    return hs


# ---------- 성냥개비 ----------
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc",
       "7": "abc", "8": "abcdefg", "9": "abcdfg", "+": "hv", "-": "h", "=": "tu"}
_BY_SET: dict[frozenset, str] = {}
for _c, _s in SEG.items():
    _BY_SET.setdefault(frozenset(_s), _c)
_DIGIT_SEGS = set("abcdefg")
_OP_SEGS = set("hv")


def _ms_clean(eq: str) -> str:
    s = str(eq).replace(" ", "").replace("−", "-").replace("–", "-")
    if any(c not in SEG for c in s) or s.count("=") != 1:
        raise PuzzleError(f"성냥개비 식 오류: {eq}")
    return s


def _ms_true(s: str) -> bool:
    if s.count("=") != 1:
        return False
    left, right = s.split("=")
    if not left or not right or left[0] in "+-" or right[0] in "+-" or left[-1] in "+-" or right[-1] in "+-":
        return False
    for part in (left, right):
        for tok in part.replace("+", " ").replace("-", " ").split():
            if len(tok) > 1 and tok[0] == "0":
                return False
    try:
        return _eval(left) == _eval(right)
    except PuzzleError:
        return False


def matchstick_moves(eq: str) -> list[tuple[str, tuple[int, str], tuple[int, str]]]:
    """성냥개비 1개를 옮겨 참이 되는 모든 식: (새 식, (뺀 자리, 칸), (놓은 자리, 칸))."""
    s = _ms_clean(eq)
    sets = [set(SEG[c]) for c in s]
    out = []
    for i, si in enumerate(sets):
        if s[i] == "=":
            continue
        for seg in si:
            removed = [set(x) for x in sets]
            removed[i].discard(seg)
            for j, sj in enumerate(removed):
                if s[j] == "=":
                    continue
                pool = _DIGIT_SEGS if s[j].isdigit() else _OP_SEGS
                for add in pool - sj:
                    if (i, seg) == (j, add):
                        continue
                    new = [set(x) for x in removed]
                    new[j].add(add)
                    chars = []
                    for k, ns in enumerate(new):
                        c = _BY_SET.get(frozenset(ns))
                        if c is None or (s[k].isdigit() != c.isdigit()):
                            break
                        chars.append(c)
                    else:
                        t = "".join(chars)
                        if _ms_true(t):
                            out.append((t, (i, seg), (j, add)))
    seen, uniq = set(), []
    for t, a, b in out:
        if t not in seen:
            seen.add(t)
            uniq.append((t, a, b))
    return uniq


# ---------- 멘사 행렬 ----------
def _cell_key(c) -> tuple:
    if c in (None, "?"):
        return ("?",)
    c = dict(c)
    inner = c.get("inner")
    rot = int(c.get("rot", 0)) % 360
    shape = str(c.get("shape", "circle"))
    if shape == "circle":
        rot = 0 if c.get("fill", "solid") != "half" else rot
    return (shape, int(c.get("n", 1)), str(c.get("fill", "solid")), rot,
            _cell_key(inner) if inner else None)


def normalize(spec: dict) -> dict:
    """새 kind의 정답·풀이를 계산해 채운다. 잘못된 문제면 PuzzleError."""
    kind = spec.get("kind")
    if kind not in NEW_KINDS:
        return spec
    spec.setdefault("category", NEW_KINDS[kind])
    if not spec.get("question") and QUESTIONS.get(kind):
        spec["question"] = QUESTIONS[kind]
    if kind == "cubes":
        hs = _cube_heights(spec)
        spec["heights"] = hs
        spec["answer"] = f"{sum(map(sum, hs))}개"
        spec.setdefault("explain", "위에서 본 칸마다 높이를 더한다: " + " + ".join(str(h) for r in hs for h in r if h))
    elif kind == "count":
        spec["answer"] = f"{count_figure(spec)}개"
        if not spec.get("question"):
            spec["question"] = {"squares": "정사각형은 모두 몇 개", "rectangles": "직사각형은 모두 몇 개",
                                "triangles": "삼각형은 모두 몇 개"}.get(spec.get("figure", "squares"), "몇 개")
    elif kind == "flash":
        vals = _flash_values(spec)
        if not spec.get("steps") or len(spec["steps"]) < 3:
            raise PuzzleError("플래시 암산은 연산 3개 이상")
        spec["answer"] = _num(vals[-1])
        spec.setdefault("explain", " → ".join(_num(v) for v in vals))
    elif kind == "calc":
        expr = str(spec.get("expr", "")).split("=")[0].strip()
        if not expr:
            raise PuzzleError("calc expr 없음")
        spec["expr"] = expr
        spec["answer"] = _num(_eval(expr))
    elif kind == "rule":
        f = str(spec.get("formula", "")).strip()
        lines = [str(x) for x in spec.get("lines") or []]
        if not f or len(lines) < 3:
            raise PuzzleError("rule은 formula와 3줄 이상 필요")
        ans = None
        for ln in lines:
            toks = ln.replace("=", " = ").split()
            if "=" not in toks:
                raise PuzzleError(f"rule 줄 오류 {ln}")
            k = toks.index("=")
            left, right = toks[:k], toks[k + 1:]
            nums = [t for t in left if t not in ("◆", "→", "⊕")]
            env = dict(zip("abc", (int(t) for t in nums)))
            got = _eval(f, env)
            if right == ["?"]:
                ans = got
            elif _eval(right[0]) != got:
                raise PuzzleError(f"규칙이 '{ln}'에 안 맞음")
        if ans is None:
            raise PuzzleError("rule에 ? 줄 없음")
        spec["answer"] = _num(ans)
    elif kind == "spot":
        base, odd = str(spec.get("base", "")), str(spec.get("odd", ""))
        if not base or not odd or base == odd:
            raise PuzzleError("spot base/odd 오류")
        r, c = int(spec.get("rows", 8)), int(spec.get("cols", 7))
        r, c = max(3, min(r, 10)), max(3, min(c, 9))
        spec["rows"], spec["cols"] = r, c
        pos = spec.get("pos")
        if not pos:
            rnd = random.Random(base + odd + str(r * c))
            pos = [rnd.randrange(r), rnd.randrange(c)]
        pos = [max(0, min(int(pos[0]), r - 1)), max(0, min(int(pos[1]), c - 1))]
        spec["pos"] = pos
        spec["answer"] = f"{pos[0] + 1}행 {pos[1] + 1}열"
        spec.setdefault("explain", f"'{base}' 사이에 '{odd}' 하나")
    elif kind == "matchstick":
        eq = _ms_clean(spec.get("equation", ""))
        if _ms_true(eq):
            raise PuzzleError("처음 식이 이미 참")
        sols = matchstick_moves(eq)
        if len(sols) != 1:
            raise PuzzleError(f"답이 {len(sols)}개: {[s[0] for s in sols]}")
        t, frm, to = sols[0]
        spec["equation"], spec["answer"], spec["move"] = eq, t, [list(frm), list(to)]
        spec.setdefault("explain", f"{eq.replace('=', ' = ')}  →  {t.replace('=', ' = ')}")
    elif kind == "matrix":
        cells = list(spec.get("cells") or [])
        opts = list(spec.get("options") or [])
        if len(cells) != 9 or not 3 <= len(opts) <= 6:
            raise PuzzleError("matrix는 칸 9개, 보기 3~6개")
        truth = _cell_key(cells[8])
        hits = [i for i, o in enumerate(opts) if _cell_key(o) == truth]
        if len(hits) != 1:
            raise PuzzleError(f"정답 보기가 {len(hits)}개")
        if len({_cell_key(o) for o in opts}) != len(opts):
            raise PuzzleError("같은 보기가 두 개")
        spec["answer"] = "ABCDEF"[hits[0]]
    return spec


# =====================================================================
# 그리기 (4:5 캔버스, 문제 패널 box 안)
# =====================================================================
def _poly_shape(shape: str, cx, cy, r, rot) -> list[tuple[float, float]]:
    def P(pts):
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]

    if shape == "circle":
        return P([(r * math.cos(k * math.pi / 24), r * math.sin(k * math.pi / 24)) for k in range(48)])
    if shape == "square":
        q = r * 0.86
        return P([(-q, -q), (q, -q), (q, q), (-q, q)])
    if shape == "triangle":
        return P([(0, -r), (r * 0.95, r * 0.72), (-r * 0.95, r * 0.72)])
    if shape == "diamond":
        return P([(0, -r), (r * 0.72, 0), (0, r), (-r * 0.72, 0)])
    if shape == "hexagon":
        return P([(r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3)) for k in range(6)])
    if shape == "star":
        return P([((r if k % 2 == 0 else r * 0.45) * math.cos(-math.pi / 2 + k * math.pi / 5),
                   (r if k % 2 == 0 else r * 0.45) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)])
    if shape == "cross":
        t = r * 0.32
        return P([(-t, -r), (t, -r), (t, -t), (r, -t), (r, t), (t, t), (t, r), (-t, r), (-t, t), (-r, t), (-r, -t), (-t, -t)])
    if shape == "arrow":  # rot 0 = 위쪽
        return P([(0, -r), (r * 0.8, -r * 0.05), (r * 0.32, -r * 0.05), (r * 0.32, r), (-r * 0.32, r),
                  (-r * 0.32, -r * 0.05), (-r * 0.8, -r * 0.05)])
    if shape == "half_moon":
        pts = [(r * math.cos(k * math.pi / 24), r * math.sin(k * math.pi / 24)) for k in range(25)]
        return P([(y, -x) for x, y in pts])
    raise PuzzleError(f"모르는 도형 {shape}")


_ARR = {1: [(0, 0)], 2: [(-0.5, 0), (0.5, 0)], 3: [(0, -0.48), (-0.5, 0.42), (0.5, 0.42)],
        4: [(-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)],
        5: [(-0.55, -0.55), (0.55, -0.55), (0, 0), (-0.55, 0.55), (0.55, 0.55)],
        6: [(-0.6, -0.5), (0, -0.5), (0.6, -0.5), (-0.6, 0.5), (0, 0.5), (0.6, 0.5)]}


def draw_figure(img: Image.Image, cell, box, color=WHITE, bg=CELL_BG) -> None:
    """멘사 행렬 한 칸의 그림 (shape × n, fill solid/empty/half, rot, inner)."""
    if cell in (None, "?"):
        return
    x0, y0, x1, y1 = box
    w = min(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    n = max(1, min(int(cell.get("n", 1)), 6))
    spread = w * 0.42
    r = w * (0.34 if n == 1 else 0.17 if n <= 4 else 0.13)
    shape, fill, rot = cell.get("shape", "circle"), cell.get("fill", "solid"), float(cell.get("rot", 0))
    lw = max(3, int(w * 0.03))
    for ox, oy in _ARR[n]:
        px, py = cx + ox * spread, cy + oy * spread
        pts = _poly_shape(shape, px, py, r, rot)
        d = ImageDraw.Draw(img)
        if fill == "solid":
            d.polygon(pts, fill=color)
        elif fill == "half":
            m = Image.new("L", img.size, 0)
            ImageDraw.Draw(m).polygon(pts, fill=255)
            hm = Image.new("L", img.size, 0)
            a = math.radians(rot)
            # 회전 기준 왼쪽 절반
            half = [(px + x * math.cos(a) - y * math.sin(a), py + x * math.sin(a) + y * math.cos(a))
                    for x, y in [(-r * 2, -r * 2), (0, -r * 2), (0, r * 2), (-r * 2, r * 2)]]
            ImageDraw.Draw(hm).polygon(half, fill=255)
            from PIL import ImageChops

            layer = Image.new("RGBA", img.size, (*D.rgb(color), 255))
            img.paste(layer, (0, 0), ImageChops.multiply(m, hm))
            d = ImageDraw.Draw(img)
            d.polygon(pts, outline=color, width=lw)
        else:
            d.polygon(pts, outline=color, width=lw)
        inner = cell.get("inner")
        if inner:
            ib = (px - r * 0.55, py - r * 0.55, px + r * 0.55, py + r * 0.55)
            icol = bg if fill == "solid" else color
            draw_figure(img, {**inner, "n": 1}, ib, icol, bg)


def render_matrix(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    cells, opts = list(spec.get("cells") or []), list(spec.get("options") or [])
    ans = str(spec.get("answer", ""))
    gap = 14
    mh = y1 - y0
    cs = (mh - 2 * gap) / 3
    mx = x0 + 10
    for k in range(9):
        r, c = divmod(k, 3)
        bx, by = mx + c * (cs + gap), y0 + r * (cs + gap)
        q = k == 8
        d.rounded_rectangle((bx, by, bx + cs, by + cs), radius=18, fill="#2A1450" if q else CELL_BG,
                            outline=col if q else CELL_LINE, width=5 if q else 3)
        if q and not reveal:
            f = D.font(FONT, "black", int(cs * 0.5))
            D.center_text(d, bx + cs / 2, by + cs / 2 - f.size * 0.62, "?", f, col)
        else:
            draw_figure(img, cells[k] if k < len(cells) else None, (bx + 10, by + 10, bx + cs - 10, by + cs - 10),
                        col if q else WHITE)
            d = ImageDraw.Draw(img)
    # 보기 (오른쪽 2열)
    ox0 = mx + 3 * cs + 2 * gap + 34
    d.line((ox0 - 18, y0 + 10, ox0 - 18, y1 - 10), fill=CELL_LINE, width=2)
    rows = math.ceil(len(opts) / 2)
    og = 12
    os_ = min((x1 - ox0 - og) / 2, (mh - (rows - 1) * og - rows * 34) / rows)
    lf = D.font(FONT, "black", 28)
    for i, o in enumerate(opts):
        r, c = divmod(i, 2)
        bx = ox0 + c * (os_ + og)
        by = y0 + r * (os_ + og + 34) + 34
        letter = "ABCDEF"[i]
        hit = reveal and letter == ans
        d.text((bx + 4, by - 34), letter, font=lf, fill=col if hit else DIM)
        d.rounded_rectangle((bx, by, bx + os_, by + os_), radius=14, fill="#2A1450" if hit else CELL_BG,
                            outline=col if hit else CELL_LINE, width=5 if hit else 2)
        draw_figure(img, o, (bx + 8, by + 8, bx + os_ - 8, by + os_ - 8), col if hit else WHITE)
        d = ImageDraw.Draw(img)


def render_spot(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    r, c = int(spec["rows"]), int(spec["cols"])
    pr, pc = spec["pos"]
    cw, ch = (x1 - x0) / c, (y1 - y0) / r
    f = D.font(FONT, "black", int(min(cw, ch) * 0.72))
    for i in range(r):
        for j in range(c):
            t = spec["odd"] if (i, j) == (pr, pc) else spec["base"]
            cx, cy = x0 + (j + 0.5) * cw, y0 + (i + 0.5) * ch
            hit = reveal and (i, j) == (pr, pc)
            if hit:
                rr = min(cw, ch) * 0.56
                D.glow(img, lambda dd: dd.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=col, width=6), col, blur=12)
                d = ImageDraw.Draw(img)
            bb = f.getbbox(t)
            d.text((cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2), t, font=f,
                   fill=col if hit else (WHITE if not reveal else "#8E7FAE"))


def render_count(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    fig, n, m = spec.get("figure", "squares"), int(spec.get("n", 3)), int(spec.get("m", spec.get("n", 3)))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lw = 7
    color = col if reveal else WHITE
    if fig in ("squares", "rectangles"):
        if fig == "squares":
            s = min((x1 - x0) / m, (y1 - y0) / n)
            gw, gh = s * m, s * n
        else:
            gw, gh = min(x1 - x0, (y1 - y0) * 1.5), y1 - y0
        gx, gy = (x0 + x1 - gw) / 2, (y0 + y1 - gh) / 2
        for i in range(n + 1):
            d.line((gx, gy + gh * i / n, gx + gw, gy + gh * i / n), fill=color, width=lw)
        for j in range(m + 1):
            d.line((gx + gw * j / m, gy, gx + gw * j / m, gy + gh), fill=color, width=lw)
    else:  # triangles: 꼭짓점에서 내려온 선 n개 + 가로선 m개
        h = y1 - y0
        half = min((x1 - x0) / 2, h * 0.72)
        ax, ay = (x0 + x1) / 2, y0
        bl, br = (ax - half, y1), (ax + half, y1)
        k = n + 1
        feet = [(bl[0] + (br[0] - bl[0]) * i / k, y1) for i in range(k + 1)]
        for fx, fy in feet:
            d.line((ax, ay, fx, fy), fill=color, width=lw)
        for i in range(1, m + 1):
            t = i / m
            yy = ay + (y1 - ay) * t
            d.line((ax - half * t, yy, ax + half * t, yy), fill=color, width=lw)
    img.alpha_composite(layer)


def _token_draw(d, img, tok, x, cy, s, col, f):
    """rule 줄의 토큰 하나를 그리고 너비를 돌려준다."""
    if tok in ("◆", "⊕"):
        r = s * 0.42
        d.polygon([(x + r, cy - r), (x + 2 * r, cy), (x + r, cy + r), (x, cy)], fill="#F472B6")
        return 2 * r
    if tok == "→":
        w = s * 1.0
        d.line((x, cy, x + w - s * 0.2, cy), fill=WHITE, width=max(6, int(s * 0.1)))
        d.polygon([(x + w, cy), (x + w - s * 0.34, cy - s * 0.26), (x + w - s * 0.34, cy + s * 0.26)], fill=WHITE)
        return w
    d.text((x, cy - f.size * 0.64), tok, font=f, fill=col if tok == "?" else WHITE)
    return f.getlength(tok)


def _tok_w(tok, s, f):
    return 2 * s * 0.42 if tok in ("◆", "⊕") else s if tok == "→" else f.getlength(tok)


def render_rule(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    lines = [str(x).replace("=", " = ").split() for x in spec.get("lines") or []]
    gap = (y1 - y0) / max(1, len(lines))
    s = min(100, gap * 0.6)
    f = D.font(FONT, "black", int(s))
    ans = str(spec.get("answer", ""))
    for i, toks in enumerate(lines):
        if reveal:
            toks = [ans if t == "?" else t for t in toks]
        hl = "?" in (str(spec["lines"][i]))
        widths = [_tok_w(t, s, f) for t in toks]
        tw = sum(widths) + 28 * (len(toks) - 1)
        x = (x0 + x1 - tw) / 2
        cy = y0 + gap * (i + 0.5)
        for t, w in zip(toks, widths):
            if reveal and hl and t == ans and t == toks[-1]:
                d.text((x, cy - f.size * 0.64), t, font=f, fill=col)
            else:
                _token_draw(d, img, t, x, cy, s, col, f)
            x += w + 28


def render_calc(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    e = str(spec["expr"]).replace("*", "×").replace("/", "÷").replace("-", "−")
    txt = f"{e} = {spec['answer'] if reveal else '?'}"
    f = D.font(FONT, "black", 110)
    while f.getlength(txt) > x1 - x0 - 20 and f.size > 44:
        f = D.font(FONT, "black", f.size - 4)
    tw = f.getlength(txt)
    x = (x0 + x1 - tw) / 2
    cy = (y0 + y1) / 2
    head = txt.rsplit("=", 1)[0] + "= "
    d.text((x, cy - f.size * 0.64), head, font=f, fill=WHITE)
    d.text((x + f.getlength(head), cy - f.size * 0.64), txt[len(head):], font=f, fill=col)


def flash_chain(spec) -> list[str]:
    return [str(spec["start"])] + [str(s).replace("*", "×").replace("/", "÷").replace("-", "−") for s in spec["steps"]]


def render_flash(img, spec, box, col, reveal, step: int | None = None) -> None:
    """step=None: 전체 흐름(피드 이미지·정답 화면). step=k: k번째 숫자/연산만 크게 (릴스)."""
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    chain = flash_chain(spec)
    if step is not None:
        if step >= len(chain):
            t, c = "= ?", col
        else:
            t, c = chain[step], WHITE if step == 0 else "#FDE68A"
        f = D.font(FONT, "black", 230)
        while f.getlength(t) > x1 - x0 - 40:
            f = D.font(FONT, "black", f.size - 10)
        D.glow(img, lambda dd: D.center_text(dd, (x0 + x1) / 2, (y0 + y1) / 2 - f.size * 0.66, t, f, c), c, blur=20, strength=1)
        sf = D.font(FONT, "bold", 32)
        prog = f"{min(step, len(chain) - 1) + 1} / {len(chain)}" if step < len(chain) else "답은"
        D.center_text(ImageDraw.Draw(img), (x0 + x1) / 2, y1 - 40, prog, sf, DIM)
        return
    vals = _flash_values(spec)
    n = len(chain)
    cols = 4 if n > 6 else 3 if n > 4 else n
    rows = math.ceil((n + 1) / cols)
    cw, chh = (x1 - x0) / cols, (y1 - y0) / rows
    f = D.font(FONT, "black", int(min(cw * 0.42, chh * 0.42, 84)))
    sf = D.font(FONT, "bold", int(f.size * 0.42))
    items = chain + ["= ?"]
    for k, t in enumerate(items):
        r, c = divmod(k, cols)
        cx, cy = x0 + (c + 0.5) * cw, y0 + (r + 0.5) * chh
        last = k == len(items) - 1
        if last and reveal:
            t = f"= {spec['answer']}"
        bw, bh = cw - 18, chh - 18
        d.rounded_rectangle((cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2), radius=20,
                            fill="#2A1450" if last else CELL_BG, outline=col if last else CELL_LINE, width=4 if last else 2)
        D.center_text(d, cx, cy - f.size * 0.7, t, f, col if last else WHITE)
        if reveal and not last and k > 0:
            D.center_text(d, cx, cy + f.size * 0.42, f"= {_num(vals[k])}", sf, DIM)


# ---------- 성냥개비 그리기 ----------
def _seg_lines(ch: str, x, y, w, h):
    """칸(x,y,w,h) 안 각 성냥 자리 → (x0,y0,x1,y1)."""
    m = w * 0.08
    L, R, T, M, B = x + m, x + w - m, y + m, y + h / 2, y + h - m
    if ch in "+-hv":
        cx = x + w / 2
        return {"h": (L, M, R, M), "v": (cx, M - (R - L) / 2, cx, M + (R - L) / 2)}
    if ch == "=":
        return {"t": (L, M - h * 0.12, R, M - h * 0.12), "u": (L, M + h * 0.12, R, M + h * 0.12)}
    return {"a": (L, T, R, T), "b": (R, T, R, M), "c": (R, M, R, B), "d": (L, B, R, B),
            "e": (L, M, L, B), "f": (L, T, L, M), "g": (L, M, R, M)}


def _stick(d, seg, wood="#F5DEB3", head="#EF4444", th=14, ghost=False):
    x0, y0, x1, y1 = seg
    if ghost:
        d.line((x0, y0, x1, y1), fill="#4C3A70", width=th)
        return
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1
    ux, uy = dx / ln, dy / ln
    pad = th * 1.3
    a = (x0 + ux * pad, y0 + uy * pad)
    b = (x1 - ux * pad, y1 - uy * pad)
    d.line((*a, *b), fill=wood, width=th)
    r = th * 0.72
    d.ellipse((b[0] - r, b[1] - r, b[0] + r, b[1] + r), fill=head)


def render_matchstick(img, spec, box, col, reveal) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    eq = spec["equation"]
    shown = spec["answer"] if reveal else eq
    n = len(eq)
    cw = min((x1 - x0) / (n * 1.12), (y1 - y0) * 0.6)
    ch = cw * 1.7
    gap = cw * 0.12
    tw = n * cw + (n - 1) * gap
    sx, sy = (x0 + x1 - tw) / 2, (y0 + y1 - ch) / 2
    frm, to = (spec.get("move") or [[None, None], [None, None]])
    th = max(10, int(cw * 0.12))
    for i, chh in enumerate(shown):
        x = sx + i * (cw + gap)
        segs = _seg_lines(eq[i] if eq[i] in "+-=" else "0", x, sy, cw, ch)
        on = SEG[chh]
        if reveal and frm[0] == i:
            _stick(d, segs[frm[1]], th=th, ghost=True)
        for s in on:
            hit = reveal and to[0] == i and s == to[1]
            _stick(d, segs[s], wood=col if hit else "#F5DEB3", head="#EF4444", th=th)


# ---------- 큐브 ----------
ELEV = math.radians(30)


def render_cubes(img, spec, box, col, reveal, angle: float = 30.0) -> None:
    """정육면체 쌓기 (투영: 위에서 30° 내려다봄, angle은 수직축 회전). 크기는 회전해도 일정."""
    hs = spec["heights"]
    ny, nx = len(hs), len(hs[0])
    hmax = max(max(r) for r in hs)
    M = 40  # 빛번짐 여백: 패널 크기 레이어에만 그려서 릴스 프레임을 빠르게
    ox, oy = int(box[0]) - M, int(box[1]) - M
    x0, y0, x1, y1 = box[0] - ox, box[1] - oy, box[2] - ox, box[3] - oy
    size = (int(x1 + M), int(y1 + M))
    diag = math.hypot(nx, ny)
    s = min((x1 - x0) * 0.96 / diag, (y1 - y0) * 0.96 / (diag * math.sin(ELEV) + hmax * math.cos(ELEV)))
    cx = (x0 + x1) / 2
    base_y = y1 - (y1 - y0 - (diag * math.sin(ELEV) + hmax * math.cos(ELEV)) * s) / 2 - diag / 2 * math.sin(ELEV) * s
    th = math.radians(angle)
    ca, sa = math.cos(th), math.sin(th)
    ce, se = math.cos(ELEV), math.sin(ELEV)
    ny_, nx_ = ny, nx
    occ = {(x, y, z) for y in range(ny_) for x in range(nx_) for z in range(hs[y][x])}

    def proj(px, py, pz):
        rx = px * ca - py * sa
        ry = px * sa + py * ca
        return cx + rx * s, base_y - (ry * se + pz * ce) * s, ry * ce - pz * se

    nb = {"top": (0, 0, 1), "+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0)}
    cubes = []
    for (gx, gy, gz) in occ:
        px, py = gx - (nx_ - 1) / 2, gy - (ny_ - 1) / 2  # 행 0이 화면 앞줄
        faces = []
        for name, (nx3, ny3, nz3) in nb.items():
            if (gx + nx3, gy + ny3, gz + nz3) in occ:   # 붙어 있는 면은 안 보임
                continue
            rnx = nx3 * ca - ny3 * sa
            rny = nx3 * sa + ny3 * ca
            if rny * ce - nz3 * se >= 0:                 # 카메라 반대쪽 면
                continue
            if name == "top":
                corners = [(-.5, -.5, 1), (.5, -.5, 1), (.5, .5, 1), (-.5, .5, 1)]
            elif name in ("+x", "-x"):
                sx_ = .5 if name == "+x" else -.5
                corners = [(sx_, -.5, 0), (sx_, .5, 0), (sx_, .5, 1), (sx_, -.5, 1)]
            else:
                sy_ = .5 if name == "+y" else -.5
                corners = [(-.5, sy_, 0), (.5, sy_, 0), (.5, sy_, 1), (-.5, sy_, 1)]
            pts = [proj(px + a, py + b, gz + c)[:2] for a, b, c in corners]
            faces.append((name == "top", pts, rnx))
        depth = proj(px, py, gz + 0.5)[2]
        cubes.append((depth, gz, faces))
    cubes.sort(key=lambda c: (-c[0], c[1]))   # 같은 크기 정육면체: 중심이 먼 것부터
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    top = D.rgb("#E9D5FF")
    lit, dark = D.rgb("#A855F7"), D.rgb("#5B21B6")
    edge = (24, 10, 48, 255)
    lw = max(2, int(s * 0.04))
    for _, _, faces in cubes:
        for is_top, pts, rnx in faces:
            c = top if is_top else D.mix(dark, lit, (rnx + 1) / 2)
            d.polygon(pts, fill=(*c, 255), outline=edge, width=lw)
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    sx0, sx1 = cx - diag * s * 0.55, cx + diag * s * 0.55
    sy = base_y + diag * s * 0.5 * se
    ImageDraw.Draw(shadow).ellipse((sx0, sy - diag * s * 0.18, sx1, sy + diag * s * 0.18), fill=(120, 60, 220, 60))
    out = shadow.filter(ImageFilter.GaussianBlur(30))
    halo = layer.resize((size[0] // 4, size[1] // 4)).filter(ImageFilter.GaussianBlur(7)).resize(size)
    halo.putalpha(halo.getchannel("A").point(lambda v: v // 3))
    out.alpha_composite(halo)
    out.alpha_composite(layer)
    img.alpha_composite(out, (ox, oy))


def render_cube_map(img, spec, box, col) -> None:
    """정답 화면: 위에서 본 평면도에 칸마다 높이."""
    hs = spec["heights"]
    ny, nx = len(hs), len(hs[0])
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(img)
    s = min((x1 - x0) / nx, (y1 - y0 - 40) / ny, 120)
    gx, gy = (x0 + x1 - s * nx) / 2, y0 + 40 + (y1 - y0 - 40 - s * ny) / 2
    D.center_text(d, (x0 + x1) / 2, y0, "위에서 본 칸별 높이", D.font(FONT, "bold", 30), DIM)
    f = D.font(FONT, "black", int(s * 0.5))
    for y in range(ny):
        for x in range(nx):
            h = hs[ny - 1 - y][x]  # 뒷줄이 위
            bx, by = gx + x * s, gy + y * s
            d.rounded_rectangle((bx + 4, by + 4, bx + s - 4, by + s - 4), radius=12,
                                fill="#2A1450" if h else "#120A22", outline=col if h else "#2A1F40", width=3)
            if h:
                D.center_text(d, bx + s / 2, by + s / 2 - f.size * 0.62, str(h), f, WHITE)


def render(img, spec, box, col, reveal, **kw) -> bool:
    """새 kind면 그리고 True."""
    k = spec.get("kind")
    if k == "cubes":
        if reveal:
            render_cube_map(img, spec, box, col)
        elif kw.get("angle", 30.0) is None:
            pass  # 릴스: 큐브는 프레임마다 따로 그림
        else:
            render_cubes(img, spec, box, col, reveal, kw.get("angle", 30.0))
    elif k == "matrix":
        render_matrix(img, spec, box, col, reveal)
    elif k == "spot":
        render_spot(img, spec, box, col, reveal)
    elif k == "count":
        render_count(img, spec, box, col, reveal)
    elif k == "flash":
        render_flash(img, spec, box, col, reveal, kw.get("step"))
    elif k == "calc":
        render_calc(img, spec, box, col, reveal)
    elif k == "rule":
        render_rule(img, spec, box, col, reveal)
    elif k == "matchstick":
        render_matchstick(img, spec, box, col, reveal)
    else:
        return False
    return True


FLASH_STEP = {"EASY": 1.6, "NORMAL": 1.2, "HARD": 0.9, "EXTREME": 0.7}


def flash_timing(spec, level_key: str) -> tuple[float, float]:
    """(연산 하나당 초, 마지막 '= ?' 뒤 답 생각할 초)."""
    step = float(spec.get("step_sec") or FLASH_STEP.get(level_key, 1.2))
    return step, 3.0


__all__ = ["NEW_KINDS", "normalize", "render", "PuzzleError", "matchstick_moves", "count_figure", "flash_timing",
           "render_flash", "render_cubes", "combinations"]
