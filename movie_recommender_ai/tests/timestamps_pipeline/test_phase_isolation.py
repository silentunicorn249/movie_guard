"""Phase-isolation tests for the timestamp pipeline.

Testing strategy:
─────────────────
Each pipeline phase (Phase 0, Phase 1, Phase 2, Spoiler) is tested in isolation
by **injecting the outputs of previous phases** rather than mocking cache functions.

Why NOT mock `get_cached_llm_response` to force LLM calls?
───────────────────────────────────────────────────────────
1. Coupling: Mocking cache internals binds tests to storage format (key layout,
   JSON structure). If cache key generation changes, tests break for wrong reasons.
2. Fragility: The current tests already use `tmp_path` for isolated cache dirs,
   so cache is naturally empty. Mocking `get_cache → None` adds noise without
   testing real behavior.
3. Wrong abstraction: When you want to test "does Phase 2 produce correct
   timestamps given these located scenes?", you don't care about cache at all —
   you care about inputs and outputs.

Correct approach:
─────────────────
- **Unit test per phase**: Call each function directly with crafted inputs.
  Mock only the LLM client (at `client.generate` level), not cache functions.
- **Cache behavior tests**: Dedicated tests in `test_llm_cache.py` that
  verify roundtrip, eviction, and per-phase clearing.
- **Integration test**: `test_pipeline.py::test_full_pipeline` already tests
  all phases end-to-end with mocked LLM and isolated tmp caches.

To force a specific phase to call the LLM (not hit cache):
- Use `monkeypatch.setattr("src.timestamps_pipeline.config.LLM_CACHE_ENABLED", False)`
- OR test with the agent function directly (bypasses BaseLLMClient caching)
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from src.timestamps_pipeline.agents.scene_locator import locate_scenes
from src.timestamps_pipeline.agents.timestamp_extractor import extract_timestamps, refine_spoilers
from src.timestamps_pipeline.agents.timestamp_parser import extract_embedded_timestamps
from src.timestamps_pipeline.models import SubtitleChunk, SubtitleEntry, SceneLocation, ExtractedTimestamp
from src.timestamps_pipeline.LLMs.base_client import LLMResponse
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter, RateLimitConfig
from src.scraping.models import Scene, SceneType


# ── Shared fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def rate_limiter():
    """Rate limiter with generous limits for all models used in TASK_MODEL_CHAINS."""
    rl = RateLimiter()
    for provider, model in [
        ("google", "gemini-2.5-flash-lite"),
        ("google", "gemini-2.5-flash"),
        ("groq", "llama-3.3-70b-versatile"),
        ("groq", "llama-3.1-8b-instant"),
        ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"),
        ("groq", "qwen/qwen3-32b"),
        ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
    ]:
        rl.register(provider, model, RateLimitConfig(100, 10000, 1000000, 10000000))
    return rl


@pytest.fixture
def chunks():
    """5 subtitle chunks spanning 0-25 min (like a real movie excerpt)."""
    result = []
    for i in range(5):
        start = i * 300.0
        result.append(SubtitleChunk(
            chunk_id=i,
            start_seconds=start,
            end_seconds=start + 300.0,
            entries=[SubtitleEntry(
                index=i + 1,
                start_seconds=start + 10,
                end_seconds=start + 15,
                start_timecode=f"00:{i * 5:02d}:10,000",
                end_timecode=f"00:{i * 5:02d}:15,000",
                text=f"Dialogue line {i}",
            )],
            text_block=f"[00:{i * 5:02d}:00 - 00:{(i + 1) * 5:02d}:00]\n00:{i * 5:02d}:10 Dialogue line {i}",
        ))
    return result


def _make_router(response_json: dict):
    """Create a mock router with a client that returns a fixed response."""
    client = AsyncMock()
    client.provider_name = "google"
    client.current_phase = ""
    client.generate = AsyncMock(return_value=LLMResponse(
        content=json.dumps(response_json),
        input_tokens=500,
        output_tokens=200,
        model="test-model",
        provider="google",
    ))
    router = MagicMock()
    router.clients = {"google": client, "groq": client}
    return router, client


# ── Phase 0: Embedded Timestamp Extraction ───────────────────────────────────

class TestPhase0Isolation:
    """Phase 0 is pure regex — no LLM, no cache, no network. Fastest phase to test."""

    def test_extracts_hhmmss_from_description(self):
        scenes = [
            Scene(description="At 1:23:45, graphic violence occurs", type=SceneType.GORY, source="imdb"),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)

        assert len(timestamps) == 1
        assert indices == [0]
        assert timestamps[0].start == pytest.approx(5025 - 5, abs=1)  # HH:MM:SS - buffer
        assert timestamps[0].confidence == 0.95

    def test_does_not_extract_when_no_timestamp(self):
        scenes = [
            Scene(description="Brutal fight scene with blood", type=SceneType.GORY, source="test"),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)

        assert timestamps == []
        assert indices == []

    def test_returns_correct_indices_for_mixed_scenes(self):
        scenes = [
            Scene(description="Just a fight scene", type=SceneType.GORY, source="test"),
            Scene(description="At about 30 minutes there is nudity", type=SceneType.SEXUAL, source="test"),
            Scene(description="A car crash happens", type=SceneType.GORY, source="test"),
            Scene(description="Around the 90 minute mark a character dies", type=SceneType.GORY, source="test"),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)

        assert indices == [1, 3]
        assert len(timestamps) == 2
        assert timestamps[0].category == SceneType.SEXUAL
        assert timestamps[1].category == SceneType.GORY


# ── Phase 1: Scene Location (isolated from Phase 0) ─────────────────────────

class TestPhase1Isolation:
    """Phase 1 takes scenes + chunks, returns SceneLocation[].

    We mock only the LLM client — the function itself handles batching,
    result merging, and error recovery.
    """

    @pytest.mark.asyncio
    async def test_locates_single_scene(self, chunks, rate_limiter):
        scenes = [Scene(description="A gunshot", type=SceneType.GORY, source="test")]
        response = {
            "matches": [
                {"scene_index": 0, "matched_chunk_ids": [2], "confidence": 0.85, "reasoning": "Gunshot sound"}
            ]
        }
        router, client = _make_router(response)

        locations = await locate_scenes(scenes, chunks, router, rate_limiter)

        assert len(locations) == 1
        assert locations[0].matched_chunk_ids == [2]
        assert locations[0].confidence == 0.85
        # Verify the LLM was actually called
        assert client.generate.call_count >= 1

    @pytest.mark.asyncio
    async def test_merges_across_chunk_batches(self, rate_limiter):
        """When a scene matches in multiple chunk batches, best confidence wins."""
        scenes = [Scene(description="A long fight", type=SceneType.GORY, source="test")]

        # Create 12 chunks (3 batches of 5+5+2)
        all_chunks = []
        for i in range(12):
            start = i * 300.0
            all_chunks.append(SubtitleChunk(
                chunk_id=i, start_seconds=start, end_seconds=start + 300.0,
                entries=[SubtitleEntry(
                    index=1, start_seconds=start, end_seconds=start + 5,
                    start_timecode="00:00:00,000", end_timecode="00:00:05,000",
                    text=f"Chunk {i} dialogue",
                )],
                text_block=f"[chunk {i}] text",
            ))

        call_idx = 0

        async def varying_response(*args, **kwargs):
            nonlocal call_idx
            call_idx += 1
            if call_idx == 1:
                conf = 0.5  # Weak match in first batch
            elif call_idx == 2:
                conf = 0.9  # Strong match in second batch
            else:
                conf = 0.3  # Weak in third
            return LLMResponse(
                content=json.dumps({"matches": [
                    {"scene_index": 0, "matched_chunk_ids": [call_idx], "confidence": conf, "reasoning": "test"}
                ]}),
                input_tokens=100, output_tokens=50, model="test", provider="google",
            )

        client = AsyncMock()
        client.provider_name = "google"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=varying_response)
        router = MagicMock()
        router.clients = {"google": client}

        locations = await locate_scenes(scenes, all_chunks, router, rate_limiter)

        assert len(locations) == 1
        assert locations[0].confidence == 0.9  # Best confidence wins
        assert client.generate.call_count == 3  # 3 chunk batches

    @pytest.mark.asyncio
    async def test_provider_fallback_on_error(self, chunks, rate_limiter):
        """If first provider fails, falls back to next in chain."""
        scenes = [Scene(description="Violence", type=SceneType.GORY, source="test")]

        failing_client = AsyncMock()
        failing_client.provider_name = "google"
        failing_client.current_phase = ""
        failing_client.generate = AsyncMock(side_effect=RuntimeError("Rate limited"))

        working_client = AsyncMock()
        working_client.provider_name = "groq"
        working_client.current_phase = ""
        working_client.generate = AsyncMock(return_value=LLMResponse(
            content=json.dumps({"matches": [
                {"scene_index": 0, "matched_chunk_ids": [0], "confidence": 0.7, "reasoning": "Found"}
            ]}),
            input_tokens=100, output_tokens=50, model="test", provider="groq",
        ))

        router = MagicMock()
        router.clients = {"google": failing_client, "groq": working_client}

        locations = await locate_scenes(scenes, chunks, router, rate_limiter)

        assert len(locations) == 1
        assert locations[0].confidence == 0.7
        # Google should have been called and failed
        assert failing_client.generate.call_count >= 1
        # Groq should have succeeded
        assert working_client.generate.call_count >= 1


# ── Phase 2: Timestamp Extraction (isolated — takes Phase 1 outputs) ────────

class TestPhase2Isolation:
    """Phase 2 takes scenes + locations + chunks, returns ExtractedTimestamp[].

    We inject pre-built SceneLocation objects (Phase 1 output) directly.
    """

    @pytest.mark.asyncio
    async def test_extracts_from_located_scenes(self, chunks, rate_limiter):
        scenes = [
            Scene(description="A shooting", type=SceneType.GORY, source="test"),
            Scene(description="Nudity", type=SceneType.SEXUAL, source="test"),
        ]
        locations = [
            SceneLocation(scene_index=0, matched_chunk_ids=[1], confidence=0.9, reasoning="Found"),
            SceneLocation(scene_index=1, matched_chunk_ids=[3], confidence=0.7, reasoning="Found"),
        ]

        extraction_response = {
            "timestamps": [{
                "start": 310.0, "end": 350.0, "category": "GORY",
                "description": "A character is shot", "spoiler": False, "confidence": 0.85,
            }]
        }
        router, client = _make_router(extraction_response)

        timestamps = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)

        # Should have attempted extraction for both scenes
        assert client.generate.call_count == 2
        assert len(timestamps) >= 1

    @pytest.mark.asyncio
    async def test_skips_unlocated_scenes(self, chunks, rate_limiter):
        """Scenes with confidence=0.0 and no matched chunks are skipped."""
        scenes = [
            Scene(description="A fight", type=SceneType.GORY, source="test"),
        ]
        locations = [
            SceneLocation(scene_index=0, matched_chunk_ids=[], confidence=0.0, reasoning="Not found"),
        ]

        router, client = _make_router({"timestamps": []})

        timestamps = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)

        assert timestamps == []
        # LLM should NOT have been called since scene was not located
        assert client.generate.call_count == 0

    @pytest.mark.asyncio
    async def test_handles_partial_failures_with_fallback(self, chunks, rate_limiter):
        """If first provider fails on scene A, fallback provider handles both scenes.

        PRECISE_EXTRACTION chain: groq → google → ...
        So: groq fails on scene A → blacklisted → google picks up both scenes.
        """
        scenes = [
            Scene(description="Fight A", type=SceneType.GORY, source="test"),
            Scene(description="Fight B", type=SceneType.GORY, source="test"),
        ]
        locations = [
            SceneLocation(scene_index=0, matched_chunk_ids=[0], confidence=0.8, reasoning="Found"),
            SceneLocation(scene_index=1, matched_chunk_ids=[2], confidence=0.8, reasoning="Found"),
        ]

        # Groq fails immediately (first in PRECISE_EXTRACTION chain)
        groq_client = AsyncMock()
        groq_client.provider_name = "groq"
        groq_client.current_phase = ""
        groq_client.generate = AsyncMock(side_effect=RuntimeError("Groq API error"))

        # Google succeeds (second in chain)
        google_client = AsyncMock()
        google_client.provider_name = "google"
        google_client.current_phase = ""
        google_client.generate = AsyncMock(return_value=LLMResponse(
            content=json.dumps({"timestamps": [{
                "start": 610.0, "end": 650.0, "category": "GORY",
                "description": "Fight scene", "spoiler": False, "confidence": 0.8,
            }]}),
            input_tokens=100, output_tokens=50, model="test", provider="google",
        ))

        router = MagicMock()
        router.clients = {"groq": groq_client, "google": google_client}

        timestamps = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)

        # Groq called once (fails), then blacklisted
        assert groq_client.generate.call_count == 1
        # Google handles Scene A (fallback) + Scene B (groq blacklisted)
        assert google_client.generate.call_count == 2
        # Both scenes produce timestamps
        assert len(timestamps) == 2


# ── Spoiler Refinement (isolated — takes Phase 2 outputs) ───────────────────

class TestSpoilerPhaseIsolation:
    """Spoiler refinement takes ExtractedTimestamp[] and returns updated copies."""

    @pytest.mark.asyncio
    async def test_marks_spoilers(self, rate_limiter):
        timestamps = [
            ExtractedTimestamp(
                start=100, end=120, category=SceneType.GORY,
                description="A main character dies", spoiler=False, confidence=0.9,
            ),
            ExtractedTimestamp(
                start=500, end=520, category=SceneType.GORY,
                description="A bar fight", spoiler=False, confidence=0.8,
            ),
        ]

        spoiler_response = {
            "results": [
                {"index": 0, "spoiler": True},
                {"index": 1, "spoiler": False},
            ]
        }
        router, client = _make_router(spoiler_response)

        result = await refine_spoilers(timestamps, "Test Movie", router, rate_limiter)

        assert result[0].spoiler is True   # Death = spoiler
        assert result[1].spoiler is False  # Bar fight = not spoiler
        assert client.generate.call_count == 1

    @pytest.mark.asyncio
    async def test_preserves_timestamps_on_failure(self, rate_limiter):
        """If spoiler API fails, original timestamps returned unchanged."""
        timestamps = [
            ExtractedTimestamp(
                start=100, end=120, category=SceneType.GORY,
                description="A fight", spoiler=False, confidence=0.9,
            ),
        ]

        client = AsyncMock()
        client.provider_name = "groq"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=RuntimeError("All providers down"))
        router = MagicMock()
        router.clients = {"groq": client}

        result = await refine_spoilers(timestamps, "Test Movie", router, rate_limiter)

        assert len(result) == 1
        assert result[0].spoiler is False  # Unchanged from input


# ── Cache interaction tests ──────────────────────────────────────────────────

class TestCacheBypass:
    """Tests that verify cache can be disabled per-test via LLM_CACHE_ENABLED."""

    @pytest.fixture(autouse=True)
    def isolated_cache(self, tmp_path, monkeypatch):
        monkeypatch.setattr("src.timestamps_pipeline.LLMs.llm_cache.LLM_CACHE_DIR", str(tmp_path / "llm"))

    def test_cache_disabled_forces_api_call(self, monkeypatch):
        """When LLM_CACHE_ENABLED=False, generate() skips cache entirely."""
        from src.timestamps_pipeline.LLMs.base_client import BaseLLMClient, LLMResponse

        monkeypatch.setattr("src.timestamps_pipeline.LLMs.base_client.LLM_CACHE_ENABLED", False)

        class TestClient(BaseLLMClient):
            def __init__(self):
                super().__init__("test")
                self.api_calls = 0

            async def _call_api(self, prompt, system_prompt, model, temperature, max_tokens, json_mode):
                self.api_calls += 1
                return LLMResponse(
                    content='{"result": "ok"}',
                    input_tokens=10, output_tokens=5,
                    model=model, provider="test",
                )

            def get_available_models(self):
                return ["test-model"]

        import asyncio
        client = TestClient()

        # Call twice — without cache, both should hit the API
        asyncio.get_event_loop().run_until_complete(
            client.generate("prompt", "sys", "test-model")
        )
        asyncio.get_event_loop().run_until_complete(
            client.generate("prompt", "sys", "test-model")
        )

        assert client.api_calls == 2  # Both calls hit API, no caching

    def test_cache_enabled_returns_cached_on_second_call(self, monkeypatch):
        """When LLM_CACHE_ENABLED=True, second call returns cached response."""
        from src.timestamps_pipeline.LLMs.base_client import BaseLLMClient, LLMResponse

        monkeypatch.setattr("src.timestamps_pipeline.LLMs.base_client.LLM_CACHE_ENABLED", True)

        class TestClient(BaseLLMClient):
            def __init__(self):
                super().__init__("test", cache_enabled=True)
                self.api_calls = 0

            async def _call_api(self, prompt, system_prompt, model, temperature, max_tokens, json_mode):
                self.api_calls += 1
                return LLMResponse(
                    content='{"result": "ok"}',
                    input_tokens=10, output_tokens=5,
                    model=model, provider="test",
                )

            def get_available_models(self):
                return ["test-model"]

        import asyncio
        client = TestClient()

        asyncio.get_event_loop().run_until_complete(
            client.generate("prompt", "sys", "test-model")
        )
        asyncio.get_event_loop().run_until_complete(
            client.generate("prompt", "sys", "test-model")
        )

        assert client.api_calls == 1  # Second call hit cache
