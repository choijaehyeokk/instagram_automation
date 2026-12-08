"""Claude API 래퍼. 모든 컨셉이 JSON 결과를 받는 공통 진입점."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from instagen.config import settings


class LLMError(RuntimeError):
    pass


# ---------- 응답 캐시 ----------
# 돈을 내고 받은 응답은 바로 지금 작업 중인 배치 폴더(.llm_cache)에 남긴다.
# 작업이 중간에 끊겨 같은 배치를 '이어서 만들기'로 다시 돌리면, 같은 요청은 API를 다시 부르지 않는다.
# (새로 생성하면 새 배치라 캐시가 비어 있음 → 새 결과가 나온다.)
CACHE_TTL = 3 * 24 * 3600
_CACHE_ROOT: list[Path | None] = [None]


def set_cache_dir(path: Path | None) -> None:
    _CACHE_ROOT[0] = Path(path) if path else None


def _cache_dir() -> Path:
    root = _CACHE_ROOT[0] or Path(os.getenv("WORKSPACE_DIR") or Path(__file__).resolve().parents[2] / "workspace")
    d = root / ".llm_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _cache_key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:32]


def _cache_get(key: str) -> Any:
    f = _cache_dir() / f"{key}.json"
    if f.exists() and time.time() - f.stat().st_mtime < CACHE_TTL:
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
    return None


def _cache_put(key: str, value: Any) -> None:
    try:
        (_cache_dir() / f"{key}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class LLM:
    def __init__(self, model: str | None = None, effort: str | None = None):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise LLMError("anthropic 패키지가 필요합니다: pip install -r requirements.txt") from e
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model or settings.claude_model
        self.effort = effort or settings.claude_effort

    def json(
        self,
        system: str,
        user: str | list[dict[str, Any]],
        *,
        web_search: bool = False,
        max_web_searches: int = 4,
        max_tokens: int = 32000,
    ) -> Any:
        """프롬프트를 보내고 응답 마지막 텍스트의 JSON을 파싱해 돌려준다. 같은 요청은 캐시에서 (과금 없음)."""
        key = _cache_key(self.model, self.effort, system, user, web_search, max_web_searches)
        hit = _cache_get(key) if _CACHE_ROOT[0] else None
        if hit is not None:
            return hit
        tools = []
        if web_search:
            tools.append({"type": "web_search_20260318", "name": "web_search", "max_uses": max_web_searches})

        messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if tools:
            kwargs["tools"] = tools

        for _ in range(6):  # pause_turn(서버 도구 장기 실행) 재개용
            try:
                with self.client.beta.messages.stream(messages=messages, **kwargs) as stream:
                    resp = stream.get_final_message()
            except self._anthropic.AuthenticationError as e:
                raise LLMError("Claude API 인증 실패: .env의 ANTHROPIC_API_KEY를 확인하세요.") from e
            except self._anthropic.RateLimitError as e:
                raise LLMError("Claude API 사용량 한도에 걸렸습니다. 잠시 후 다시 실행하세요.") from e
            except self._anthropic.APIStatusError as e:
                raise LLMError(f"Claude API 오류 ({e.status_code}): {e.message}") from e
            except self._anthropic.APIConnectionError as e:
                raise LLMError("Claude API에 연결할 수 없습니다. 네트워크를 확인하세요.") from e
            except self._anthropic.APIError as e:
                raise LLMError(f"Claude API 오류: {e}") from e

            if resp.stop_reason == "pause_turn":
                messages = [*messages, {"role": "assistant", "content": resp.content}]
                continue
            if resp.stop_reason == "refusal":
                raise LLMError("모델이 요청을 거절했습니다. 해당 이슈는 건너뛰거나 내용을 조정하세요.")
            texts = [b.text for b in resp.content if getattr(b, "type", "") == "text"]
            if not texts:
                raise LLMError(f"응답에 텍스트가 없습니다 (stop_reason={resp.stop_reason}).")
            raw = texts[-1] if _has_json(texts[-1]) else "\n".join(texts)
            if _CACHE_ROOT[0]:
                try:
                    (_cache_dir() / f"{key}.raw.txt").write_text(raw, encoding="utf-8")  # 파싱 실패해도 응답은 남김
                except OSError:
                    pass
            data = extract_json(raw)
            if _CACHE_ROOT[0]:
                _cache_put(key, data)
            return data
        raise LLMError("응답이 계속 중단되었습니다 (pause_turn 반복).")


def _has_json(s: str) -> bool:
    return "{" in s or "[" in s


def extract_json(text: str) -> Any:
    """```json 블록 또는 본문에서 첫 JSON 객체/배열을 찾아 파싱."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = m.group(1) if m else text
    for opener, closer in (("{", "}"), ("[", "]")):
        start = candidate.find(opener)
        end = candidate.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(candidate[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError("모델 응답에서 JSON을 찾지 못했습니다:\n" + text[:500])
