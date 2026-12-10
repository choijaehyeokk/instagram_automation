"""계정에 이미 올린 게시물 기록 → 새로 만들 때 같은·비슷한 주제의 우선순위를 낮춘다.

기록(workspace/accounts/<계정>/posted.json)은 세 곳에서 모인다.
  1) 💾 저장(export)한 게시물 — 저장 = 올릴 것이므로 자동으로 기록
  2) 인스타그램 공식 API (선택): .env 에 INSTAGRAM_TOKEN_<계정id> (Instagram API with Instagram Login 토큰)이 있으면
     생성 전에 최근 게시물 캡션을 받아 합친다. 비공식 크롤링은 하지 않는다(인스타그램 약관 위반·차단 위험).
  3) 화면에서 붙여넣기 — 이미 올린 게시물의 첫 줄/제목을 한 줄씩

비교는 글자 2-gram 유사도(띄어쓰기·기호 무시) + 핵심어(숫자·고유명사 비슷한 2글자 이상 단어) 겹침으로 본다.
같은 주제를 완전히 막지는 않고 '뒤로 미룬다'. 후보가 모자라면 비슷한 것도 쓰인다.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Iterable, TypeVar

if TYPE_CHECKING:
    from instagen.accounts import Account

T = TypeVar("T")
SIMILAR = 0.42     # 이 이상이면 '비슷함' → 뒤로
MAX_KEEP = 400

_STOP = {"한국", "오늘", "이번", "올해", "지난", "우리", "사람", "이유", "정리", "기준", "단위", "출처", "뉴스", "소식",
         "그리고", "하지만", "때문", "것이다", "있다", "없다", "된다", "한다"}


def _norm(s: str) -> str:
    s = re.sub(r"[*#\[\]()\"'“”‘’·•…,.!?:;~\-—_/\\|]+", " ", s or "")
    return re.sub(r"\s+", " ", s).strip().lower()


def _grams(s: str) -> set[str]:
    t = _norm(s).replace(" ", "")
    return {t[i:i + 2] for i in range(len(t) - 1)} if len(t) > 1 else {t} if t else set()


def _words(s: str) -> set[str]:
    out = set()
    for w in _norm(s).split():
        w = re.sub(r"(은|는|이|가|을|를|의|에|에서|으로|로|와|과|도|만|까지|부터|보다)$", "", w)
        if len(w) >= 2 and w not in _STOP:
            out.add(w)
    return out


def similarity(a: str, b: str) -> float:
    """0~1. 글자 2-gram 겹침(짧은 쪽 기준)과 핵심어 겹침 중 큰 값."""
    ga, gb = _grams(a), _grams(b)
    if not ga or not gb:
        return 0.0
    g = len(ga & gb) / min(len(ga), len(gb))
    wa, wb = _words(a), _words(b)
    common = len(wa & wb)
    # 핵심어가 2개 이상 겹쳐야 '같은 주제'로 본다 (만든다·10년 같은 흔한 한 단어 겹침은 약하게)
    w = (common / min(len(wa), len(wb)) if common >= 2 else common / max(len(wa), len(wb))) if wa and wb else 0.0
    return max(g * 0.85, w)


def closest(text: str, history: Iterable[str]) -> tuple[float, str]:
    best, hit = 0.0, ""
    for h in history:
        s = similarity(text, h)
        if s > best:
            best, hit = s, h
    return best, hit


def rank_by_novelty(items: list[T], key: Callable[[T], str], history: list[str], log=None,
                    threshold: float = SIMILAR) -> list[T]:
    """이미 올린 것과 비슷한 후보를 뒤로 보낸다 (순서는 그 안에서 유지)."""
    if not history or not items:
        return items
    fresh, stale = [], []
    for it in items:
        s, hit = closest(key(it), history)
        if s >= threshold:
            stale.append((s, it))
            if log:
                log(f"↓ 이미 올린 것과 비슷해 뒤로: '{key(it)[:30]}' ≈ '{hit[:30]}' ({s:.2f})")
        else:
            fresh.append(it)
    stale.sort(key=lambda x: x[0])   # 덜 비슷한 것부터
    return fresh + [it for _, it in stale]


# ---------- 기록 ----------
def _path(account: "Account") -> Path:
    return account.dir / "posted.json"


def load(account: "Account") -> list[dict]:
    p = _path(account)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []


def _save(account: "Account", rows: list[dict]) -> None:
    seen, out = set(), []
    for r in rows:
        k = _norm(r.get("text", ""))[:80]
        if k and k not in seen:
            seen.add(k)
            out.append(r)
    account.dir.mkdir(parents=True, exist_ok=True)
    _path(account).write_text(json.dumps(out[-MAX_KEEP:], ensure_ascii=False, indent=1), encoding="utf-8")


def add(account: "Account", texts: Iterable[str], source: str) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    new = [{"text": t.strip(), "source": source, "at": now} for t in texts if t and t.strip()]
    if new:
        _save(account, load(account) + new)
    return len(new)


def first_line(caption: str) -> str:
    for ln in (caption or "").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            return ln[:120]
    return ""


def sync_instagram(account: "Account", log=print) -> int:
    """공식 API 토큰이 있을 때만 최근 게시물 캡션을 받아 기록에 합친다. 실패해도 생성은 계속."""
    key = "INSTAGRAM_TOKEN_" + re.sub(r"[^0-9A-Za-z]", "_", account.id).upper()
    token = os.getenv(key, "").strip()
    if not token:
        return 0
    try:
        import requests

        r = requests.get("https://graph.instagram.com/me/media",
                         params={"fields": "caption,timestamp,media_type,permalink", "limit": 50, "access_token": token},
                         timeout=20)
        r.raise_for_status()
        caps = [first_line(x.get("caption", "")) for x in r.json().get("data", [])]
        n = add(account, caps, "instagram")
        if n:
            log(f"인스타그램에 올린 게시물 {len(caps)}개를 확인했어요.")
        return n
    except Exception as e:  # noqa: BLE001
        log(f"⚠️ 인스타그램 게시물 확인 실패({type(e).__name__}) — 저장 기록만으로 비교합니다.")
        return 0


def history(account: "Account", sync: bool = True, log=print) -> list[str]:
    """비교할 '이미 올린' 문장들 (최근 것이 뒤)."""
    if sync:
        sync_instagram(account, log)
    return [r["text"] for r in load(account) if r.get("text")]


def prompt_block(hist: list[str], n: int = 60) -> str:
    """프롬프트에 붙이는 안내. 비어 있으면 빈 문자열."""
    if not hist:
        return ""
    rows = "\n".join(f"- {h}" for h in hist[-n:])
    return ("\n\n[이 계정에 이미 올린 게시물] — 같은 주제·같은 결론·같은 비교 대상은 우선순위를 낮춘다. "
            "새 소재를 먼저 고르고, 같은 주제를 다시 쓸 때는 완전히 새로운 사실·각도가 있을 때만.\n" + rows)
