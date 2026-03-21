import pytest
from src.timestamps_pipeline.LLMs.llm_cache import (
    get_cached_llm_response,
    set_cached_llm_response,
    clear_phase_cache,
    clear_all_llm_cache,
)


@pytest.fixture(autouse=True)
def patch_llm_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.timestamps_pipeline.LLMs.llm_cache.LLM_CACHE_DIR",
        str(tmp_path / "llm_cache"),
    )


SAMPLE_RESPONSE = {
    "content": '{"matches": []}',
    "input_tokens": 1000,
    "output_tokens": 200,
    "model": "llama-3.3-70b-versatile",
    "provider": "groq",
}

MOVIE_TITLE = "The Matrix"
IMDB_ID = "tt0133093"


class TestLLMCache:
    def test_cache_miss(self):
        result = get_cached_llm_response(
            "groq", "model", "sys", "prompt",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="scene_location",
        )
        assert result is None

    def test_cache_roundtrip(self):
        set_cached_llm_response(
            "groq", "llama-3.3-70b", "system prompt", "user prompt",
            SAMPLE_RESPONSE, phase="scene_location",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        cached = get_cached_llm_response(
            "groq", "llama-3.3-70b", "system prompt", "user prompt",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="scene_location",
        )
        assert cached is not None
        assert cached["content"] == '{"matches": []}'
        assert cached["input_tokens"] == 1000

    def test_different_prompt_misses(self):
        set_cached_llm_response(
            "groq", "model", "sys", "prompt A", SAMPLE_RESPONSE,
            phase="test", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        cached = get_cached_llm_response(
            "groq", "model", "sys", "prompt B",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="test",
        )
        assert cached is None

    def test_different_model_misses(self):
        set_cached_llm_response(
            "groq", "model-a", "sys", "prompt", SAMPLE_RESPONSE,
            phase="test", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        cached = get_cached_llm_response(
            "groq", "model-b", "sys", "prompt",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="test",
        )
        assert cached is None

    def test_clear_phase_cache(self):
        set_cached_llm_response(
            "groq", "model", "sys", "p1", SAMPLE_RESPONSE,
            phase="scene_location", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        set_cached_llm_response(
            "groq", "model", "sys", "p2", SAMPLE_RESPONSE,
            phase="timestamp_extraction", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        deleted = clear_phase_cache("scene_location")
        assert deleted == 1
        # scene_location cleared
        assert get_cached_llm_response(
            "groq", "model", "sys", "p1",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="scene_location",
        ) is None
        # timestamp_extraction still present
        assert get_cached_llm_response(
            "groq", "model", "sys", "p2",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="timestamp_extraction",
        ) is not None

    def test_clear_all_llm_cache(self):
        set_cached_llm_response(
            "groq", "model", "sys", "p1", SAMPLE_RESPONSE,
            phase="a", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        set_cached_llm_response(
            "google", "gemini", "sys", "p2", SAMPLE_RESPONSE,
            phase="b", movie_title=MOVIE_TITLE, imdb_id=IMDB_ID,
        )
        deleted = clear_all_llm_cache()
        assert deleted == 2
        assert get_cached_llm_response(
            "groq", "model", "sys", "p1",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="a",
        ) is None
        assert get_cached_llm_response(
            "google", "gemini", "sys", "p2",
            movie_title=MOVIE_TITLE, imdb_id=IMDB_ID, phase="b",
        ) is None

    def test_clear_phase_cache_empty_dir(self):
        deleted = clear_phase_cache("nonexistent")
        assert deleted == 0

    def test_clear_all_empty_dir(self):
        deleted = clear_all_llm_cache()
        assert deleted == 0
