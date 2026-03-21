import pytest
from src.timestamps_pipeline.agents.timestamp_parser import (
    extract_timestamp_from_description,
    extract_embedded_timestamps,
)
from src.scraping.models import Scene, SceneType


class TestExtractTimestampFromDescription:
    def test_hhmmss_format(self):
        result = extract_timestamp_from_description(
            "At 1:23:45, a violent fight breaks out"
        )
        assert result is not None
        assert result[0] == 1 * 3600 + 23 * 60 + 45  # 5025 seconds
        assert result[1] is None

    def test_mmss_with_context(self):
        result = extract_timestamp_from_description(
            "Around the 45:30 mark, there is a graphic scene"
        )
        assert result is not None
        assert result[0] == 45 * 60 + 30  # 2730 seconds
        assert result[1] is None

    def test_minutes_text_single(self):
        result = extract_timestamp_from_description(
            "At about 45 minutes, a character is shot"
        )
        assert result is not None
        assert result[0] == 45 * 60  # 2700 seconds
        assert result[1] is None

    def test_minutes_text_range(self):
        result = extract_timestamp_from_description(
            "Around the 30-35 minute mark, there is nudity"
        )
        assert result is not None
        assert result[0] == 30 * 60  # 1800 seconds
        assert result[1] == 35 * 60  # 2100 seconds

    def test_timecode_with_context_word(self):
        result = extract_timestamp_from_description(
            "1:05:30 into the film, a brutal fight occurs"
        )
        assert result is not None
        assert result[0] == 1 * 3600 + 5 * 60 + 30  # 3930 seconds

    def test_no_timestamp(self):
        result = extract_timestamp_from_description(
            "There is a violent fight scene with lots of blood"
        )
        assert result is None

    def test_ignores_out_of_range(self):
        # 0 seconds is invalid (too early)
        result = extract_timestamp_from_description("At 0:00:00, something happens")
        assert result is None

    def test_mmss_without_context_ignored(self):
        # MM:SS without time-related context words should be ignored
        result = extract_timestamp_from_description(
            "The score is 3:45 and the team wins"
        )
        assert result is None

    def test_mmss_with_time_context(self):
        result = extract_timestamp_from_description(
            "At approximately 3:45 a fight scene occurs"
        )
        assert result is not None
        assert result[0] == 3 * 60 + 45  # 225 seconds

    def test_approximate_minutes(self):
        result = extract_timestamp_from_description(
            "approximately 90 minutes in, a character is stabbed"
        )
        assert result is not None
        assert result[0] == 90 * 60  # 5400 seconds


class TestExtractEmbeddedTimestamps:
    def test_extracts_from_matching_scenes(self):
        scenes = [
            Scene(
                description="At 1:23:45, a violent fight breaks out",
                type=SceneType.GORY,
                source="test",
            ),
            Scene(
                description="There is a nude scene",
                type=SceneType.SEXUAL,
                source="test",
            ),
            Scene(
                description="At about 45 minutes, a character is shot",
                type=SceneType.GORY,
                source="test",
            ),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)

        assert len(timestamps) == 2
        assert indices == [0, 2]

        # First timestamp: 1:23:45 = 5025s
        assert timestamps[0].start == 5025 - 5  # lead buffer
        assert timestamps[0].end == 5025 + 30  # trailing buffer
        assert timestamps[0].category == SceneType.GORY
        assert timestamps[0].confidence == 0.95

        # Second timestamp: 45 min = 2700s
        assert timestamps[1].start == 2700 - 5
        assert timestamps[1].end == 2700 + 30

    def test_empty_scenes(self):
        timestamps, indices = extract_embedded_timestamps([])
        assert timestamps == []
        assert indices == []

    def test_no_timestamps_found(self):
        scenes = [
            Scene(description="A brutal fight scene", type=SceneType.GORY, source="test"),
            Scene(description="Brief nudity", type=SceneType.SEXUAL, source="test"),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)
        assert timestamps == []
        assert indices == []

    def test_range_timestamps(self):
        scenes = [
            Scene(
                description="Around the 30-35 minute mark, there is extended nudity",
                type=SceneType.SEXUAL,
                source="test",
            ),
        ]
        timestamps, indices = extract_embedded_timestamps(scenes)

        assert len(timestamps) == 1
        assert indices == [0]
        # Range: start=30min, end=35min
        assert timestamps[0].start == 30 * 60 - 5  # 1795
        assert timestamps[0].end == 35 * 60 + 30  # 2130
