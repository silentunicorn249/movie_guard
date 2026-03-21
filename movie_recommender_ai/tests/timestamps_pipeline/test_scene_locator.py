import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from src.timestamps_pipeline.agents.scene_locator import locate_scenes
from src.timestamps_pipeline.models import SubtitleChunk, SubtitleEntry
from src.timestamps_pipeline.LLMs.base_client import LLMResponse
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter, RateLimitConfig
from src.timestamps_pipeline.LLMs.provider_router import ProviderRouter
from src.scraping.models import Scene, SceneType


def _make_chunks(n: int) -> list[SubtitleChunk]:
    chunks = []
    for i in range(n):
        start = i * 300.0
        chunks.append(SubtitleChunk(
            chunk_id=i,
            start_seconds=start,
            end_seconds=start + 300.0,
            entries=[SubtitleEntry(
                index=1, start_seconds=start, end_seconds=start + 5,
                start_timecode="00:00:00,000", end_timecode="00:00:05,000",
                text=f"Dialogue in chunk {i}",
            )],
            text_block=f"[chunk {i}] Dialogue in chunk {i}",
        ))
    return chunks


def _make_mock_client(response_json: dict):
    client = AsyncMock()
    client.provider_name = "groq"
    client.current_phase = ""
    client.generate = AsyncMock(return_value=LLMResponse(
        content=json.dumps(response_json),
        input_tokens=500,
        output_tokens=200,
        model="test-model",
        provider="groq",
    ))
    return client


@pytest.fixture
def rate_limiter():
    rl = RateLimiter()
    # Register provider/model pairs used in TASK_MODEL_CHAINS for BULK_LOCATION
    rl.register("google", "gemini-2.5-flash-lite", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("groq", "meta-llama/llama-4-scout-17b-16e-instruct", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("groq", "llama-3.1-8b-instant", RateLimitConfig(100, 1000, 100000, 1000000))
    return rl


class TestSceneLocator:
    @pytest.mark.asyncio
    async def test_locates_scenes(self, sample_scenes, rate_limiter):
        response = {
            "matches": [
                {"scene_index": 0, "matched_chunk_ids": [1], "confidence": 0.9, "reasoning": "Gunshot found"},
                {"scene_index": 1, "matched_chunk_ids": [3], "confidence": 0.7, "reasoning": "Romantic music"},
                {"scene_index": 2, "matched_chunk_ids": [2], "confidence": 0.6, "reasoning": "Blood reference"},
            ]
        }
        client = _make_mock_client(response)
        router = MagicMock()
        router.clients = {"google": client, "groq": client}

        chunks = _make_chunks(5)
        locations = await locate_scenes(sample_scenes, chunks, router, rate_limiter)

        assert len(locations) == 3
        assert locations[0].matched_chunk_ids == [1]
        assert locations[0].confidence == 0.9

    @pytest.mark.asyncio
    async def test_handles_empty_scenes(self, rate_limiter):
        router = MagicMock()
        router.clients = {}
        result = await locate_scenes([], _make_chunks(3), router, rate_limiter)
        assert result == []

    @pytest.mark.asyncio
    async def test_handles_empty_chunks(self, sample_scenes, rate_limiter):
        router = MagicMock()
        router.clients = {}
        result = await locate_scenes(sample_scenes, [], router, rate_limiter)
        assert result == []

    @pytest.mark.asyncio
    async def test_fills_unmatched_scenes(self, rate_limiter):
        scenes = [
            Scene(description="Scene A", type=SceneType.GORY, source="test"),
            Scene(description="Scene B", type=SceneType.SEXUAL, source="test"),
        ]
        # Only return match for scene 0, not scene 1
        response = {
            "matches": [
                {"scene_index": 0, "matched_chunk_ids": [0], "confidence": 0.8, "reasoning": "Found"},
            ]
        }
        client = _make_mock_client(response)
        router = MagicMock()
        router.clients = {"google": client, "groq": client}

        chunks = _make_chunks(2)
        locations = await locate_scenes(scenes, chunks, router, rate_limiter)

        assert len(locations) == 2
        assert locations[1].matched_chunk_ids == []
        assert locations[1].confidence == 0.0

    @pytest.mark.asyncio
    async def test_handles_llm_error(self, sample_scenes, rate_limiter):
        client = AsyncMock()
        client.provider_name = "groq"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=RuntimeError("API error"))
        router = MagicMock()
        router.clients = {"google": client, "groq": client}

        chunks = _make_chunks(3)
        locations = await locate_scenes(sample_scenes, chunks, router, rate_limiter)

        # All scenes should have empty matches with 0 confidence
        assert len(locations) == 3
        for loc in locations:
            assert loc.confidence == 0.0

    @pytest.mark.asyncio
    async def test_scene_batching(self, rate_limiter):
        """Test that scenes are properly batched (SCENES_PER_BATCH scenes per LLM call)."""
        # Create 12 scenes — should be split into 2 batches (8 + 4) with SCENES_PER_BATCH=8
        scenes = [
            Scene(description=f"Scene {i}", type=SceneType.GORY, source="test")
            for i in range(12)
        ]

        call_count = 0

        async def counting_generate(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            # Return matches for all scenes referenced in this call
            return LLMResponse(
                content=json.dumps({"matches": [
                    {"scene_index": i, "matched_chunk_ids": [0], "confidence": 0.5, "reasoning": "test"}
                    for i in range(12)  # Return all indices; locate_scenes picks what applies
                ]}),
                input_tokens=500, output_tokens=200,
                model="test-model", provider="groq",
            )

        client = AsyncMock()
        client.provider_name = "google"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=counting_generate)

        router = MagicMock()
        router.clients = {"google": client, "groq": client}

        chunks = _make_chunks(3)  # 3 chunks, 1 chunk batch
        locations = await locate_scenes(scenes, chunks, router, rate_limiter)

        # With 12 scenes and SCENES_PER_BATCH=8, we should have 2 scene batches
        # With 3 chunks and CHUNKS_PER_BATCH=5, we should have 1 chunk batch
        # Total calls: 2 scene batches * 1 chunk batch = 2 calls
        assert call_count == 2
        assert len(locations) == 12

    @pytest.mark.asyncio
    async def test_double_loop_batching(self, rate_limiter):
        """Test scene batches × chunk batches double loop."""
        scenes = [
            Scene(description=f"Scene {i}", type=SceneType.GORY, source="test")
            for i in range(3)  # 3 scenes, fits in 1 scene batch
        ]

        call_count = 0

        async def counting_generate(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            return LLMResponse(
                content=json.dumps({"matches": [
                    {"scene_index": i, "matched_chunk_ids": [0], "confidence": 0.5, "reasoning": "test"}
                    for i in range(3)
                ]}),
                input_tokens=500, output_tokens=200,
                model="test-model", provider="groq",
            )

        client = AsyncMock()
        client.provider_name = "google"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=counting_generate)

        router = MagicMock()
        router.clients = {"google": client, "groq": client}

        chunks = _make_chunks(12)  # 12 chunks, 3 chunk batches (5+5+2)
        locations = await locate_scenes(scenes, chunks, router, rate_limiter)

        # 1 scene batch * 3 chunk batches = 3 calls
        assert call_count == 3
        assert len(locations) == 3
