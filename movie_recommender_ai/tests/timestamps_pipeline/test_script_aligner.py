"""Tests for the script aligner (dialogue alignment algorithm)."""

import pytest
from src.scraping.screenplay_parser import ScreenplayBlock, BlockType
from src.timestamps_pipeline.models import SubtitleEntry
from src.timestamps_pipeline.script_aligner import (
    align_screenplay,
    get_actions_for_time_range,
    _word_overlap,
    _build_anchors,
)


def _make_dialogue(text, character, position):
    return ScreenplayBlock(
        type=BlockType.DIALOGUE,
        text=text,
        character=character,
        position_index=position,
    )


def _make_action(text, position):
    return ScreenplayBlock(
        type=BlockType.ACTION,
        text=text,
        position_index=position,
    )


def _make_header(text, position):
    return ScreenplayBlock(
        type=BlockType.SCENE_HEADER,
        text=text,
        position_index=position,
    )


def _make_sub(text, start, end, index=0):
    return SubtitleEntry(
        index=index,
        start_seconds=start,
        end_seconds=end,
        start_timecode="00:00:00,000",
        end_timecode="00:00:00,000",
        text=text,
    )


class TestWordOverlap:
    def test_identical_strings(self):
        assert _word_overlap("hello world", "hello world") == 1.0

    def test_no_overlap(self):
        assert _word_overlap("hello world", "foo bar") == 0.0

    def test_partial_overlap(self):
        overlap = _word_overlap("the quick brown fox", "the lazy brown dog")
        assert 0.3 < overlap < 0.6

    def test_empty_string(self):
        assert _word_overlap("", "hello") == 0.0

    def test_case_insensitive(self):
        assert _word_overlap("Hello World", "hello world") == 1.0


class TestBuildAnchors:
    def test_matches_dialogue_to_subtitles(self):
        dialogues = [
            _make_dialogue("Is everything in place?", "TRINITY", 0),
            _make_dialogue("You weren't supposed to relieve me.", "CYPHER", 1),
        ]
        subtitles = [
            _make_sub("Is everything in place?", 10.0, 12.0),
            _make_sub("You weren't supposed to relieve me.", 15.0, 18.0),
        ]
        anchors = _build_anchors(dialogues, subtitles)
        assert len(anchors) == 2
        assert anchors[0].subtitle_seconds == 10.0
        assert anchors[1].subtitle_seconds == 15.0

    def test_preserves_forward_ordering(self):
        dialogues = [
            _make_dialogue("First dialogue line here", "A", 0),
            _make_dialogue("Second dialogue line here", "B", 1),
            _make_dialogue("Third dialogue line here", "C", 2),
        ]
        subtitles = [
            _make_sub("First dialogue line here", 10.0, 12.0),
            _make_sub("Second dialogue line here", 30.0, 32.0),
            _make_sub("Third dialogue line here", 50.0, 52.0),
        ]
        anchors = _build_anchors(dialogues, subtitles)
        # Verify timestamps are in order
        for i in range(1, len(anchors)):
            assert anchors[i].subtitle_seconds > anchors[i - 1].subtitle_seconds

    def test_skips_short_dialogues(self):
        dialogues = [
            _make_dialogue("Yes.", "A", 0),  # Too short
            _make_dialogue("This is a longer dialogue line for matching", "B", 1),
        ]
        subtitles = [
            _make_sub("Yes.", 10.0, 11.0),
            _make_sub("This is a longer dialogue line for matching", 20.0, 23.0),
        ]
        anchors = _build_anchors(dialogues, subtitles)
        assert len(anchors) == 1  # Only the long one matched
        assert anchors[0].subtitle_seconds == 20.0


class TestAlignScreenplay:
    def test_aligns_action_between_dialogue(self):
        blocks = [
            _make_dialogue("Is everything in place?", "TRINITY", 0),
            _make_action("Trinity crouches by the window. She pulls out a gun and blood splatters.", 1),
            _make_dialogue("I need an exit fast now please", "TRINITY", 2),
        ]
        subtitles = [
            _make_sub("Is everything in place?", 10.0, 12.0),
            _make_sub("I need an exit fast now please", 30.0, 32.0),
        ]

        aligned = align_screenplay(blocks, subtitles)
        # Should produce 0 aligned actions with only 2 anchors (below min of 3)
        # Let's add more dialogue to get enough anchors
        blocks = [
            _make_dialogue("Is everything in place?", "TRINITY", 0),
            _make_action("Blood splatters across the wall violently.", 1),
            _make_dialogue("I need an exit fast now please", "TRINITY", 2),
            _make_dialogue("Follow me quickly right now", "MORPHEUS", 3),
        ]
        subtitles = [
            _make_sub("Is everything in place?", 10.0, 12.0),
            _make_sub("I need an exit fast now please", 30.0, 32.0),
            _make_sub("Follow me quickly right now", 50.0, 52.0),
        ]
        aligned = align_screenplay(blocks, subtitles)
        assert len(aligned) == 1
        # Action should be between the first two dialogue timestamps
        assert 10.0 <= aligned[0].estimated_start_seconds <= 30.0

    def test_returns_empty_for_no_dialogue(self):
        blocks = [
            _make_action("Something happens", 0),
            _make_action("More things happen", 1),
        ]
        subtitles = [_make_sub("Hello", 10.0, 12.0)]
        aligned = align_screenplay(blocks, subtitles)
        assert aligned == []

    def test_returns_empty_for_empty_inputs(self):
        assert align_screenplay([], []) == []

    def test_returns_empty_when_too_few_anchors(self):
        blocks = [
            _make_dialogue("Just one short dialogue", "A", 0),
            _make_action("Some action", 1),
        ]
        subtitles = [_make_sub("Just one short dialogue", 10.0, 12.0)]
        aligned = align_screenplay(blocks, subtitles)
        # Only 1 anchor (needs 3 minimum)
        assert aligned == []


class TestGetActionsForTimeRange:
    def test_finds_overlapping_actions(self):
        from src.timestamps_pipeline.script_aligner import AlignedAction

        actions = [
            AlignedAction(text="Action at start", estimated_start_seconds=5.0, estimated_end_seconds=15.0, confidence=0.7),
            AlignedAction(text="Action in middle", estimated_start_seconds=25.0, estimated_end_seconds=35.0, confidence=0.6),
            AlignedAction(text="Action at end", estimated_start_seconds=55.0, estimated_end_seconds=65.0, confidence=0.8),
        ]

        result = get_actions_for_time_range(actions, 20.0, 40.0)
        assert len(result) == 1
        assert result[0].text == "Action in middle"

    def test_respects_min_confidence(self):
        from src.timestamps_pipeline.script_aligner import AlignedAction

        actions = [
            AlignedAction(text="Low conf", estimated_start_seconds=5.0, estimated_end_seconds=15.0, confidence=0.1),
            AlignedAction(text="High conf", estimated_start_seconds=5.0, estimated_end_seconds=15.0, confidence=0.7),
        ]

        result = get_actions_for_time_range(actions, 0.0, 20.0, min_confidence=0.5)
        assert len(result) == 1
        assert result[0].text == "High conf"

    def test_empty_actions(self):
        result = get_actions_for_time_range([], 0.0, 100.0)
        assert result == []
