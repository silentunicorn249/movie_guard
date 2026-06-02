import pytest
from src.timestamps_pipeline.cache import (
    get_cached_pipeline_result,
    set_cached_pipeline_result,
    clear_pipeline_cache,
)
from src.timestamps_pipeline.models import PipelineResult, ExtractedTimestamp
from src.scraping.models import SceneType


@pytest.fixture(autouse=True)
def patch_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "src.timestamps_pipeline.cache.PIPELINE_CACHE_DIR",
        str(tmp_path / "pipeline_cache"),
    )


def _make_result():
    return PipelineResult(
        timestamps=[
            ExtractedTimestamp(
                start=120.0,
                end=145.0,
                category=SceneType.GORE,
                description="A fight scene occurs.",
                spoiler=False,
                confidence=0.85,
            )
        ],
        errors=[],
        metadata={"model": "test"},
    )


class TestPipelineCache:
    def test_cache_miss(self):
        result = get_cached_pipeline_result("Unknown Movie", "tt0000000")
        assert result is None

    def test_cache_roundtrip(self):
        result = _make_result()
        set_cached_pipeline_result("The Matrix", "tt0133093", result)
        cached = get_cached_pipeline_result("The Matrix", "tt0133093")
        assert cached is not None
        assert len(cached.timestamps) == 1
        assert cached.timestamps[0].start == 120.0
        assert cached.timestamps[0].category == SceneType.GORE

    def test_cache_case_insensitive(self):
        result = _make_result()
        set_cached_pipeline_result("The Matrix", "tt0133093", result)
        cached = get_cached_pipeline_result("the matrix", "tt0133093")
        assert cached is not None

    def test_clear_cache(self, tmp_path):
        result = _make_result()
        set_cached_pipeline_result("Movie A", "tt0000001", result)
        set_cached_pipeline_result("Movie B", "tt0000002", result)
        deleted = clear_pipeline_cache()
        assert deleted == 2
        assert get_cached_pipeline_result("Movie A", "tt0000001") is None
