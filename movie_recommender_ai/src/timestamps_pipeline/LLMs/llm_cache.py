import json
import os
import re
import shutil
import hashlib
from datetime import datetime, timezone
from typing import Optional
from ..config import LLM_CACHE_DIR


def _movie_folder_name(movie_title: str = "", imdb_id: str = "") -> str:
    """Create a filesystem-safe folder name from movie identifiers."""
    slug = re.sub(r"[^a-z0-9]+", "-", (movie_title or "").lower().strip()).strip("-")
    if slug and imdb_id:
        return f"{slug}_{imdb_id}"
    if slug:
        return slug
    if imdb_id:
        return imdb_id
    return "unknown"


def _make_cache_key(provider: str, model: str, system_prompt: str, prompt: str) -> str:
    key_input = f"{provider}:{model}:{system_prompt}:{prompt}"
    return hashlib.md5(key_input.encode("utf-8")).hexdigest()


def _build_cache_path(key: str, movie_title: str, imdb_id: str, phase: str) -> str:
    """Build the nested cache path: LLM_CACHE_DIR/{movie_folder}/{phase}/{key}.json"""
    folder = _movie_folder_name(movie_title, imdb_id)
    return os.path.join(LLM_CACHE_DIR, folder, phase or "unknown", f"{key}.json")


def get_cached_llm_response(
    provider: str,
    model: str,
    system_prompt: str,
    prompt: str,
    movie_title: str = "",
    imdb_id: str = "",
    phase: str = "",
) -> Optional[dict]:
    """Retrieve a cached LLM response if it exists.

    Returns the ``response`` dict from the cache entry (with keys
    ``content``, ``input_tokens``, ``output_tokens``, ``model``, ``provider``),
    or None on cache miss.
    """
    key = _make_cache_key(provider, model, system_prompt, prompt)
    cache_path = _build_cache_path(key, movie_title, imdb_id, phase)

    if not os.path.exists(cache_path):
        return None

    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("actual_response")
    except Exception:
        return None


def set_cached_llm_response(
    provider: str,
    model: str,
    system_prompt: str,
    prompt: str,
    response: dict,
    phase: str = "",
    movie_title: str = "",
    imdb_id: str = "",
) -> None:
    """Cache an LLM response with metadata for debugging."""
    try:
        key = _make_cache_key(provider, model, system_prompt, prompt)
        cache_path = _build_cache_path(key, movie_title, imdb_id, phase)
        parsed_content = None
        if isinstance(response, dict) and "content" in response:
            try:
                parsed_content = json.loads(response["content"])
            except (json.JSONDecodeError, TypeError):
                pass
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)

        data = {
            "cache_key": key,
            "provider": provider,
            "model": model,
            "phase": phase,
            "system_prompt_preview": system_prompt[:200],
            "user_prompt_preview": prompt[:200],
            "actual_response": response,
            "json_response": parsed_content,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def clear_phase_cache(phase: str) -> int:
    """Delete all cache entries for a specific phase across all movies."""
    deleted = 0
    if not os.path.isdir(LLM_CACHE_DIR):
        return 0

    for movie_folder in os.listdir(LLM_CACHE_DIR):
        phase_dir = os.path.join(LLM_CACHE_DIR, movie_folder, phase)
        if not os.path.isdir(phase_dir):
            continue
        for filename in os.listdir(phase_dir):
            filepath = os.path.join(phase_dir, filename)
            if os.path.isfile(filepath) and filename.endswith(".json"):
                os.remove(filepath)
                deleted += 1
        # Remove the now-empty phase directory
        try:
            os.rmdir(phase_dir)
        except OSError:
            pass
    return deleted


def clear_all_llm_cache() -> int:
    """Delete all LLM cache files. Returns count deleted."""
    deleted = 0
    if not os.path.isdir(LLM_CACHE_DIR):
        return 0

    for root, dirs, files in os.walk(LLM_CACHE_DIR):
        for filename in files:
            if filename.endswith(".json"):
                os.remove(os.path.join(root, filename))
                deleted += 1

    # Clean up empty directories
    for root, dirs, files in os.walk(LLM_CACHE_DIR, topdown=False):
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except OSError:
                pass
    return deleted
