"""Tests for the CleanStream scraper."""

import json
import os
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from src.scraping.scene_scraper.cleanstream import (
    fetch_cleanstream_segments,
    _map_category,
    _get_cached,
    _set_cached,
)
from src.scraping.models import CleanStreamSegment, SceneType


class TestCategoryMapping:
    def test_maps_sex_to_sexual(self):
        assert _map_category("sex") == SceneType.SEXUAL

    def test_maps_nudity_to_sexual(self):
        assert _map_category("nudity") == SceneType.SEXUAL

    def test_maps_violence_to_gory(self):
        assert _map_category("violence") == SceneType.GORY

    def test_maps_gore_to_gory(self):
        assert _map_category("gore") == SceneType.GORY

    def test_unknown_returns_none(self):
        assert _map_category("language") is None
        assert _map_category("drugs") is None

    def test_case_insensitive(self):
        assert _map_category("Sex") == SceneType.SEXUAL
        assert _map_category("VIOLENCE") == SceneType.GORY


class TestCleanStreamSegmentModel:
    def test_seconds_conversion(self):
        seg = CleanStreamSegment(
            start_ms=1625030,
            end_ms=1711760,
            category=SceneType.SEXUAL,
        )
        assert seg.start_seconds == pytest.approx(1625.030)
        assert seg.end_seconds == pytest.approx(1711.760)

    def test_defaults(self):
        seg = CleanStreamSegment(
            start_ms=0,
            end_ms=1000,
            category=SceneType.GORY,
        )
        assert seg.severity == ""
        assert seg.channel == ""
        assert seg.description == ""


class TestCleanStreamCache:
    def test_cache_roundtrip(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream.CACHE_DIR",
            str(tmp_path),
        )
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream._movie_folder_name",
            lambda t, i: "test-movie_tt0000001",
        )

        segments = [
            CleanStreamSegment(
                start_ms=1000, end_ms=2000,
                category=SceneType.GORY, severity="high",
            ),
        ]
        _set_cached("Test Movie", "tt0000001", segments)
        cached = _get_cached("Test Movie", "tt0000001")

        assert cached is not None
        assert len(cached) == 1
        assert cached[0].start_ms == 1000
        assert cached[0].category == SceneType.GORY

    def test_cache_miss_returns_none(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream.CACHE_DIR",
            str(tmp_path),
        )
        assert _get_cached("Nonexistent", "tt9999999") is None


class TestFetchCleanStreamSegments:
    @pytest.mark.asyncio
    async def test_parses_api_response(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream.CACHE_DIR",
            str(tmp_path),
        )

        api_response = {
            "imdbId": "tt0133093",
            "title": "The Matrix",
            "segments": [
                {
                    "startMs": 2700000,
                    "endMs": 2760000,
                    "category": "violence",
                    "severity": "high",
                    "channel": "both",
                    "comment": "Lobby shootout scene",
                },
                {
                    "startMs": 100000,
                    "endMs": 110000,
                    "category": "sex",
                    "severity": "low",
                    "channel": "video",
                    "comment": None,
                },
                {
                    "startMs": 50000,
                    "endMs": 60000,
                    "category": "language",
                    "severity": "medium",
                    "channel": "audio",
                    "comment": "Profanity",
                },
            ],
        }

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value=api_response)
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("src.scraping.scene_scraper.cleanstream.aiohttp.ClientSession", return_value=mock_session):
            segments = await fetch_cleanstream_segments("tt0133093", "The Matrix")

        # Should have 2 segments (language is unmapped, skipped)
        assert len(segments) == 2
        assert segments[0].category == SceneType.GORY
        assert segments[0].start_ms == 2700000
        assert segments[0].description == "Lobby shootout scene"
        assert segments[1].category == SceneType.SEXUAL
        assert segments[1].description == ""  # comment was None

    @pytest.mark.asyncio
    async def test_404_returns_empty(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream.CACHE_DIR",
            str(tmp_path),
        )

        mock_response = AsyncMock()
        mock_response.status = 404
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=False)

        with patch("src.scraping.scene_scraper.cleanstream.aiohttp.ClientSession", return_value=mock_session):
            segments = await fetch_cleanstream_segments("tt9999999", "Unknown")

        assert segments == []

    @pytest.mark.asyncio
    async def test_uses_cache(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "src.scraping.scene_scraper.cleanstream.CACHE_DIR",
            str(tmp_path),
        )

        # Pre-populate cache
        cached_data = [
            CleanStreamSegment(
                start_ms=5000, end_ms=10000,
                category=SceneType.GORY,
            ),
        ]
        _set_cached("The Matrix", "tt0133093", cached_data)

        # Should return cached data without making API call
        segments = await fetch_cleanstream_segments("tt0133093", "The Matrix")
        assert len(segments) == 1
        assert segments[0].start_ms == 5000
