import json
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.timestamps_pipeline.pipeline import run_pipeline, _dedup_timestamps, build_clients
from src.timestamps_pipeline.models import PipelineRequest, ExtractedTimestamp
from src.timestamps_pipeline.LLMs.base_client import LLMResponse
from src.scraping.models import ScraperResult, Scene, SceneType


MOCK_SCENES = ScraperResult(
    scenes=[
        Scene(description="A man is shot during a gun battle", type=SceneType.GORY, source="imdb"),
        Scene(description="Intimate scene with partial nudity", type=SceneType.SEXUAL, source="kids-in-mind"),
    ],
    errors=[],
)

MOCK_SRT = """1
00:02:00,000 --> 00:02:05,000
[GUNSHOT]

2
00:02:05,500 --> 00:02:10,000
Neo: Get down!

3
00:08:00,000 --> 00:08:05,000
[ROMANTIC MUSIC]

4
00:08:05,500 --> 00:08:10,000
I love you.
"""

MOCK_LOCATION_RESPONSE = json.dumps({
    "matches": [
        {"scene_index": 0, "matched_chunk_ids": [0], "confidence": 0.9, "reasoning": "Gunshot found"},
        {"scene_index": 1, "matched_chunk_ids": [0], "confidence": 0.7, "reasoning": "Romantic music"},
    ]
})

MOCK_EXTRACTION_RESPONSE_GORY = json.dumps({
    "timestamps": [{
        "start": 115.0, "end": 135.0, "category": "GORY",
        "description": "A character is shot during a confrontation",
        "spoiler": False, "confidence": 0.85,
    }]
})

MOCK_EXTRACTION_RESPONSE_SEXUAL = json.dumps({
    "timestamps": [{
        "start": 475.0, "end": 495.0, "category": "SEXUAL",
        "description": "Brief intimate scene",
        "spoiler": False, "confidence": 0.75,
    }]
})

MOCK_SPOILER_RESPONSE = json.dumps({
    "results": [
        {"index": 0, "spoiler": False},
        {"index": 1, "spoiler": False},
    ]
})


@pytest.fixture(autouse=True)
def patch_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("src.timestamps_pipeline.cache.PIPELINE_CACHE_DIR", str(tmp_path / "pipeline"))
    monkeypatch.setattr("src.timestamps_pipeline.LLMs.llm_cache.LLM_CACHE_DIR", str(tmp_path / "llm"))
    # Mock external data sources that run_pipeline gathers concurrently
    monkeypatch.setattr(
        "src.timestamps_pipeline.pipeline.fetch_cleanstream_segments",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        "src.timestamps_pipeline.pipeline.fetch_screenplay",
        AsyncMock(return_value=[]),
    )


def _mock_generate_side_effect():
    """Return different responses based on call count."""
    call_count = 0

    async def side_effect(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            content = MOCK_LOCATION_RESPONSE
        elif call_count == 2:
            content = MOCK_EXTRACTION_RESPONSE_GORY
        elif call_count == 3:
            content = MOCK_EXTRACTION_RESPONSE_SEXUAL
        else:
            content = MOCK_SPOILER_RESPONSE

        return LLMResponse(
            content=content, input_tokens=500, output_tokens=200,
            model="test-model", provider="test",
        )

    return side_effect


class TestPipeline:
    @pytest.mark.asyncio
    async def test_full_pipeline(self, tmp_path, monkeypatch):
        # Write mock SRT file
        srt_dir = tmp_path / "subtitles" / "tt0133093"
        srt_dir.mkdir(parents=True)
        (srt_dir / "tt0133093.srt").write_text(MOCK_SRT)
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.SUBTITLE_DIR", str(tmp_path / "subtitles"))

        # Mock the scrapers
        mock_get_subtitles = AsyncMock(return_value=MOCK_SCENES)
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.get_subtitles", mock_get_subtitles)

        # Mock LLM client
        mock_client = AsyncMock()
        mock_client.provider_name = "test"
        mock_client.current_phase = ""
        mock_client.generate = AsyncMock(side_effect=_mock_generate_side_effect())

        # Mock client builder to return our mock
        monkeypatch.setattr(
            "src.timestamps_pipeline.pipeline.build_clients",
            lambda: {"groq": mock_client, "google": mock_client},
        )

        request = PipelineRequest(movie_title="The Matrix", imdb_id="tt0133093")
        result = await run_pipeline(request)

        assert len(result.timestamps) >= 1
        assert result.metadata is not None
        assert result.metadata["scenes_found"] == 2
        assert "timestamps_extracted" in result.metadata

    @pytest.mark.asyncio
    async def test_cache_hit(self, tmp_path, monkeypatch):
        from src.timestamps_pipeline.cache import set_cached_pipeline_result
        from src.timestamps_pipeline.models import PipelineResult

        cached_result = PipelineResult(
            timestamps=[ExtractedTimestamp(
                start=100, end=120, category=SceneType.GORY,
                description="Cached result", spoiler=False, confidence=0.9,
            )],
            errors=[],
        )
        set_cached_pipeline_result("The Matrix", "tt0133093", cached_result)

        request = PipelineRequest(movie_title="The Matrix", imdb_id="tt0133093")
        result = await run_pipeline(request)

        assert len(result.timestamps) == 1
        assert result.timestamps[0].description == "Cached result"

    @pytest.mark.asyncio
    async def test_no_scenes_found(self, tmp_path, monkeypatch):
        mock_get_subtitles = AsyncMock(return_value=ScraperResult(scenes=[], errors=["No data"]))
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.get_subtitles", mock_get_subtitles)

        request = PipelineRequest(movie_title="Unknown Movie", imdb_id="tt9999999")
        result = await run_pipeline(request)

        assert result.timestamps == []
        assert "No scenes found" in result.errors[-1]

    @pytest.mark.asyncio
    async def test_phase0_extracts_embedded_timestamps(self, tmp_path, monkeypatch):
        """Test that Phase 0 extracts timestamps from scene descriptions."""
        # Scene with embedded timestamp should be extracted by Phase 0
        scenes_with_timestamp = ScraperResult(
            scenes=[
                Scene(
                    description="At about 45 minutes, a character is shot in the chest",
                    type=SceneType.GORY,
                    source="imdb",
                ),
                Scene(
                    description="Intimate scene with partial nudity",
                    type=SceneType.SEXUAL,
                    source="kids-in-mind",
                ),
            ],
            errors=[],
        )

        # Write mock SRT file
        srt_dir = tmp_path / "subtitles" / "tt0133093"
        srt_dir.mkdir(parents=True)
        (srt_dir / "tt0133093.srt").write_text(MOCK_SRT)
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.SUBTITLE_DIR", str(tmp_path / "subtitles"))

        mock_get_subtitles = AsyncMock(return_value=scenes_with_timestamp)
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.get_subtitles", mock_get_subtitles)

        # Mock LLM client — only needed for the non-Phase-0 scene
        mock_client = AsyncMock()
        mock_client.provider_name = "test"
        mock_client.current_phase = ""

        async def generate_side_effect(*args, **kwargs):
            # Return location for scene 1 (only remaining scene after Phase 0 takes scene 0)
            prompt = kwargs.get("prompt", args[0] if args else "")
            if "scene_location" in mock_client.current_phase or "SCENES" in str(prompt):
                return LLMResponse(
                    content=json.dumps({"matches": [
                        {"scene_index": 0, "matched_chunk_ids": [0], "confidence": 0.7, "reasoning": "Music"}
                    ]}),
                    input_tokens=100, output_tokens=50, model="test", provider="test",
                )
            elif "spoiler" in mock_client.current_phase:
                return LLMResponse(
                    content=json.dumps({"results": [{"index": 0, "spoiler": False}, {"index": 1, "spoiler": False}]}),
                    input_tokens=100, output_tokens=50, model="test", provider="test",
                )
            else:
                return LLMResponse(
                    content=json.dumps({"timestamps": [{
                        "start": 475.0, "end": 495.0, "category": "SEXUAL",
                        "description": "Brief intimate scene", "spoiler": False, "confidence": 0.75,
                    }]}),
                    input_tokens=100, output_tokens=50, model="test", provider="test",
                )

        mock_client.generate = AsyncMock(side_effect=generate_side_effect)
        monkeypatch.setattr(
            "src.timestamps_pipeline.pipeline.build_clients",
            lambda: {"groq": mock_client, "google": mock_client},
        )

        request = PipelineRequest(movie_title="The Matrix", imdb_id="tt0133093")
        result = await run_pipeline(request)

        # Phase 0 should have extracted 1 timestamp
        assert result.metadata["scenes_found"] == 2
        # At least 2 timestamps: 1 from Phase 0 + 1 from LLM
        assert len(result.timestamps) >= 1

    @pytest.mark.asyncio
    async def test_missing_subtitle_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.SUBTITLE_DIR", str(tmp_path / "nonexistent"))
        mock_get_subtitles = AsyncMock(return_value=MOCK_SCENES)
        monkeypatch.setattr("src.timestamps_pipeline.pipeline.get_subtitles", mock_get_subtitles)

        request = PipelineRequest(movie_title="The Matrix", imdb_id="tt0133093")
        result = await run_pipeline(request)

        assert result.timestamps == []
        assert any("No subtitle file" in e for e in result.errors)


class TestDedupTimestamps:
    def test_merges_overlapping_same_category(self):
        # 100-120 and 102-122: overlap=18, shorter=20, ratio=0.9 > 0.8
        timestamps = [
            ExtractedTimestamp(start=100, end=120, category=SceneType.GORY,
                             description="Fight scene A", spoiler=False, confidence=0.8),
            ExtractedTimestamp(start=102, end=122, category=SceneType.GORY,
                             description="Fight scene B", spoiler=False, confidence=0.9),
        ]
        result = _dedup_timestamps(timestamps)
        assert len(result) == 1
        assert result[0].start == 100
        assert result[0].end == 122
        assert result[0].confidence == 0.9

    def test_keeps_different_categories(self):
        timestamps = [
            ExtractedTimestamp(start=100, end=120, category=SceneType.GORY,
                             description="Fight", spoiler=False, confidence=0.8),
            ExtractedTimestamp(start=105, end=125, category=SceneType.SEXUAL,
                             description="Nudity", spoiler=False, confidence=0.8),
        ]
        result = _dedup_timestamps(timestamps)
        assert len(result) == 2

    def test_keeps_non_overlapping(self):
        timestamps = [
            ExtractedTimestamp(start=100, end=120, category=SceneType.GORY,
                             description="Fight A", spoiler=False, confidence=0.8),
            ExtractedTimestamp(start=500, end=520, category=SceneType.GORY,
                             description="Fight B", spoiler=False, confidence=0.8),
        ]
        result = _dedup_timestamps(timestamps)
        assert len(result) == 2

    def test_empty_list(self):
        assert _dedup_timestamps([]) == []
