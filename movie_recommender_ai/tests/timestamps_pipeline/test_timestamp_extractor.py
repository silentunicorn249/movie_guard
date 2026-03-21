import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.timestamps_pipeline.agents.timestamp_extractor import (
    extract_timestamps,
    refine_spoilers,
)
from src.timestamps_pipeline.models import (
    SubtitleChunk,
    SubtitleEntry,
    SceneLocation,
    ExtractedTimestamp,
)
from src.timestamps_pipeline.LLMs.base_client import LLMResponse
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter, RateLimitConfig
from src.scraping.models import Scene, SceneType


def _make_chunks() -> list[SubtitleChunk]:
    return [
        SubtitleChunk(
            chunk_id=0, start_seconds=0, end_seconds=300,
            entries=[SubtitleEntry(
                index=1, start_seconds=120, end_seconds=125,
                start_timecode="00:02:00,000", end_timecode="00:02:05,000",
                text="[GUNSHOT]",
            )],
            text_block="[00:00:00 - 00:05:00]\n00:02:00 [GUNSHOT]",
        ),
        SubtitleChunk(
            chunk_id=1, start_seconds=300, end_seconds=600,
            entries=[SubtitleEntry(
                index=2, start_seconds=350, end_seconds=360,
                start_timecode="00:05:50,000", end_timecode="00:06:00,000",
                text="[ROMANTIC MUSIC]",
            )],
            text_block="[00:05:00 - 00:10:00]\n00:05:50 [ROMANTIC MUSIC]",
        ),
    ]


def _make_mock_client(response_json: dict):
    client = AsyncMock()
    client.provider_name = "groq"
    client.current_phase = ""
    client.generate = AsyncMock(return_value=LLMResponse(
        content=json.dumps(response_json),
        input_tokens=500, output_tokens=200, model="test-model", provider="groq",
    ))
    return client


@pytest.fixture
def rate_limiter():
    rl = RateLimiter()
    # Register provider/model pairs used in TASK_MODEL_CHAINS
    rl.register("groq", "llama-3.3-70b-versatile", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("groq", "llama-3.1-8b-instant", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("groq", "qwen/qwen3-32b", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("google", "gemini-2.5-flash", RateLimitConfig(100, 1000, 100000, 1000000))
    rl.register("google", "gemini-2.5-flash-lite", RateLimitConfig(100, 1000, 100000, 1000000))
    return rl


class TestTimestampExtractor:
    @pytest.mark.asyncio
    async def test_extracts_timestamps(self, rate_limiter):
        scenes = [Scene(description="A man is shot", type=SceneType.GORY, source="test")]
        locations = [SceneLocation(scene_index=0, matched_chunk_ids=[0], confidence=0.9, reasoning="Found")]
        chunks = _make_chunks()

        extraction_response = {
            "timestamps": [{
                "start": 115.0, "end": 145.0, "category": "GORY",
                "description": "A character is shot during a confrontation",
                "spoiler": False, "confidence": 0.85,
            }]
        }
        client = _make_mock_client(extraction_response)
        router = MagicMock()
        router.clients = {"groq": client}

        result = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)

        assert len(result) == 1
        assert result[0].start == 115.0
        assert result[0].end == 145.0
        assert result[0].category == SceneType.GORY

    @pytest.mark.asyncio
    async def test_skips_low_confidence(self, rate_limiter):
        scenes = [Scene(description="Unknown scene", type=SceneType.GORY, source="test")]
        locations = [SceneLocation(scene_index=0, matched_chunk_ids=[], confidence=0.0, reasoning="No match")]
        chunks = _make_chunks()

        router = MagicMock()
        router.clients = {}
        result = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)
        assert result == []

    @pytest.mark.asyncio
    async def test_handles_llm_error(self, rate_limiter):
        scenes = [Scene(description="A fight", type=SceneType.GORY, source="test")]
        locations = [SceneLocation(scene_index=0, matched_chunk_ids=[0], confidence=0.8, reasoning="Found")]
        chunks = _make_chunks()

        client = AsyncMock()
        client.provider_name = "groq"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=RuntimeError("API error"))
        router = MagicMock()
        router.clients = {"groq": client}

        result = await extract_timestamps(scenes, locations, chunks, router, rate_limiter)
        assert result == []

    @pytest.mark.asyncio
    async def test_handles_empty_input(self, rate_limiter):
        router = MagicMock()
        router.clients = {}
        result = await extract_timestamps([], [], [], router, rate_limiter)
        assert result == []


class TestSpoilerRefinement:
    @pytest.mark.asyncio
    async def test_refines_spoilers(self, rate_limiter):
        timestamps = [
            ExtractedTimestamp(
                start=120, end=145, category=SceneType.GORY,
                description="A character dies in a fight", spoiler=False, confidence=0.9,
            ),
            ExtractedTimestamp(
                start=350, end=380, category=SceneType.SEXUAL,
                description="Brief nudity", spoiler=False, confidence=0.8,
            ),
        ]

        spoiler_response = {
            "results": [
                {"index": 0, "spoiler": True},
                {"index": 1, "spoiler": False},
            ]
        }
        client = _make_mock_client(spoiler_response)
        router = MagicMock()
        router.clients = {"groq": client}

        result = await refine_spoilers(timestamps, "Test Movie", router, rate_limiter)

        assert result[0].spoiler is True
        assert result[1].spoiler is False

    @pytest.mark.asyncio
    async def test_handles_error_gracefully(self, rate_limiter):
        timestamps = [
            ExtractedTimestamp(
                start=120, end=145, category=SceneType.GORY,
                description="A fight", spoiler=False, confidence=0.9,
            ),
        ]
        client = AsyncMock()
        client.provider_name = "groq"
        client.current_phase = ""
        client.generate = AsyncMock(side_effect=RuntimeError("fail"))
        router = MagicMock()
        router.clients = {"groq": client}

        result = await refine_spoilers(timestamps, "Test Movie", router, rate_limiter)
        # Falls back to original timestamps
        assert result[0].spoiler is False
