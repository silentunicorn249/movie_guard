import json
import os
import hashlib
from datetime import datetime, timezone
from typing import Optional
from ..config import LLM_CACHE_DIR


def _make_cache_key(provider: str, model: str, system_prompt: str, prompt: str) -> str:
    key_input = f"{provider}:{model}:{system_prompt}:{prompt}"
    return hashlib.md5(key_input.encode("utf-8")).hexdigest()


def get_cached_llm_response(
    provider: str, model: str, system_prompt: str, prompt: str
) -> Optional[dict]:
    """Retrieve a cached LLM response if it exists.

    Returns the ``response`` dict from the cache entry (with keys
    ``content``, ``input_tokens``, ``output_tokens``, ``model``, ``provider``),
    or None on cache miss.
    """
    key = _make_cache_key(provider, model, system_prompt, prompt)
    cache_path = os.path.join(LLM_CACHE_DIR, f"{key}.json")

    if not os.path.exists(cache_path):
        return None

    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("response")
    except Exception:
        return None


def set_cached_llm_response(
    provider: str,
    model: str,
    system_prompt: str,
    prompt: str,
    response: dict,
    phase: str = "",
) -> None:
    """Cache an LLM response with metadata for debugging."""
    try:
        os.makedirs(LLM_CACHE_DIR, exist_ok=True)
        key = _make_cache_key(provider, model, system_prompt, prompt)
        cache_path = os.path.join(LLM_CACHE_DIR, f"{key}.json")
        parsed_content = None
        if isinstance(response, dict) and "content" in response:
            try:
                parsed_content = json.loads(response["content"])
            except (json.JSONDecodeError, TypeError):
                pass

        data = {
            "cache_key": key,
            "provider": provider,
            "model": model,
            "phase": phase,
            "system_prompt_preview": system_prompt[:200],
            "user_prompt_preview": prompt[:200],
            "response": response,
            "json_response": parsed_content,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def clear_phase_cache(phase: str) -> int:
    """Delete all cache entries tagged with a specific phase. Returns count deleted."""
    deleted = 0
    if not os.path.isdir(LLM_CACHE_DIR):
        return 0

    for filename in os.listdir(LLM_CACHE_DIR):
        filepath = os.path.join(LLM_CACHE_DIR, filename)
        if not (os.path.isfile(filepath) and filename.endswith(".json")):
            continue
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("phase") == phase:
                os.remove(filepath)
                deleted += 1
        except Exception:
            continue
    return deleted


def clear_all_llm_cache() -> int:
    """Delete all LLM cache files. Returns count deleted."""
    deleted = 0
    if not os.path.isdir(LLM_CACHE_DIR):
        return 0

    for filename in os.listdir(LLM_CACHE_DIR):
        filepath = os.path.join(LLM_CACHE_DIR, filename)
        if os.path.isfile(filepath) and filename.endswith(".json"):
            os.remove(filepath)
            deleted += 1
    return deleted
