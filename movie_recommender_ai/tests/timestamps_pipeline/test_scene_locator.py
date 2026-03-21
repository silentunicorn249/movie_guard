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
