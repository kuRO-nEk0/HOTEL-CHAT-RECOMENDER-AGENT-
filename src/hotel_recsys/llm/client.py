"""Gemini wrapper used by the router and the reply composer.

Caching and backoff are day-one requirements, not optimisations. Tuning a
prompt means re-running the same handful of turns dozens of times; uncached,
that exhausts a daily free-tier quota by mid-afternoon.

No function here raises. Every caller has a deterministic fallback, so a
missing key, an exhausted quota or a network failure degrades the output
rather than ending the session.
"""

from __future__ import annotations

import hashlib
import json
import time

from .. import config

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:                                # dotenv is convenience only
    pass

_CACHE: dict[str, object] = {}
_daily_quota_exhausted = False


def is_available() -> bool:
    """True if a key is set and the SDK imports. Never raises."""
    if not config.api_key():
        return False
    try:
        import google.genai  # noqa: F401
        return True
    except ImportError:
        return False


def _cache_key(*parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()


def _is_daily_limit(exc: Exception) -> bool:
    """Per-minute limits clear after a short wait; daily limits do not.

    Retrying against a daily wall burns the demo window for nothing, so the
    two cases must be told apart rather than both treated as 'retry'.
    """
    text = str(exc).lower()
    return "429" in text and any(w in text for w in ("day", "daily", "per_day"))


def _call(model: str, system: str, user: str, *, as_json: bool,
          schema: dict | None, max_tokens: int, temperature: float):
    global _daily_quota_exhausted
    if _daily_quota_exhausted or not is_available():
        return None

    key = _cache_key(model, system, user, str(as_json))
    if key in _CACHE:
        return _CACHE[key]

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=config.api_key())
    cfg: dict = {
        "system_instruction": system,
        "temperature": temperature,
        "max_output_tokens": max_tokens,
    }
    if as_json:
        cfg["response_mime_type"] = "application/json"
        if schema:
            cfg["response_schema"] = schema

    for attempt, delay in enumerate((*config.RETRY_BACKOFF_SECONDS, None)):
        try:
            response = client.models.generate_content(
                model=model, contents=user,
                config=types.GenerateContentConfig(**cfg),
            )
            result = json.loads(response.text) if as_json else response.text
            _CACHE[key] = result
            return result
        except Exception as exc:                   # noqa: BLE001
            if _is_daily_limit(exc):
                _daily_quota_exhausted = True
                print("[llm] daily quota exhausted; running deterministic fallbacks")
                return None
            if delay is None:
                print(f"[llm] call failed after retries ({type(exc).__name__})")
                return None
            time.sleep(delay)
    return None


def generate_json(model: str, system: str, user: str,
                  schema: dict | None = None, max_tokens: int = 900) -> dict | None:
    """Structured call. Returns parsed JSON, or None on any failure."""
    return _call(model, system, user, as_json=True, schema=schema,
                 max_tokens=max_tokens, temperature=config.ROUTER_TEMPERATURE)


def generate_text(model: str, system: str, user: str,
                  max_tokens: int = 500) -> str | None:
    """Prose call. Returns text, or None on any failure."""
    return _call(model, system, user, as_json=False, schema=None,
                 max_tokens=max_tokens, temperature=config.REPLY_TEMPERATURE)
