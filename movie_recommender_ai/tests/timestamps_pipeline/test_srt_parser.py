import os
import pytest
from src.timestamps_pipeline.srt_parser import (
    parse_srt,
    parse_srt_file,
    chunk_subtitles,
    timecode_to_seconds,
    seconds_to_timecode,
)


class TestTimecodeConversion:
    def test_timecode_to_seconds_basic(self):
        assert timecode_to_seconds("00", "00", "46", "813") == pytest.approx(46.813)

    def test_timecode_to_seconds_hours(self):
        assert timecode_to_seconds("01", "30", "15", "500") == pytest.approx(5415.5)

    def test_timecode_to_seconds_zero(self):
        assert timecode_to_seconds("00", "00", "00", "000") == 0.0

    def test_seconds_to_timecode(self):
        assert seconds_to_timecode(46.813) == "00:00:46,813"

    def test_seconds_to_timecode_hours(self):
        assert seconds_to_timecode(5415.5) == "01:30:15,500"

    def test_seconds_to_timecode_zero(self):
        assert seconds_to_timecode(0.0) == "00:00:00,000"


class TestParseSrt:
    def test_parse_basic(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        assert len(entries) == 10
        assert entries[0].index == 1
        assert entries[0].text == "[TELEPHONE RINGS]"
        assert entries[0].start_seconds == pytest.approx(41.341)

    def test_parse_preserves_speaker(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        assert entries[1].text == "Cypher: YEAH."

    def test_parse_timecodes(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        assert entries[1].start_timecode == "00:00:46,813"
        assert entries[1].end_timecode == "00:00:47,947"

    def test_parse_empty_string(self):
        assert parse_srt("") == []

    def test_parse_with_bom(self, sample_srt_text):
        entries = parse_srt("\ufeff" + sample_srt_text)
        assert len(entries) == 10

    def test_parse_windows_line_endings(self, sample_srt_text):
        windows_text = sample_srt_text.replace("\n", "\r\n")
        entries = parse_srt(windows_text)
        assert len(entries) == 10

    def test_parse_dot_separator(self):
        srt = """1
00:00:01.000 --> 00:00:02.000
Hello world.
"""
        entries = parse_srt(srt)
        assert len(entries) == 1
        assert entries[0].start_seconds == pytest.approx(1.0)


class TestParseSrtFile:
    def test_parse_file(self, tmp_path, sample_srt_text):
        srt_file = tmp_path / "test.srt"
        srt_file.write_text(sample_srt_text, encoding="utf-8")
        entries = parse_srt_file(str(srt_file))
        assert len(entries) == 10

    def test_parse_latin1_file(self, tmp_path):
        srt_content = "1\n00:00:01,000 --> 00:00:02,000\nCaf\xe9\n"
        srt_file = tmp_path / "test.srt"
        srt_file.write_bytes(srt_content.encode("latin-1"))
        entries = parse_srt_file(str(srt_file))
        assert len(entries) == 1
        assert "Caf" in entries[0].text

    def test_nonexistent_file(self):
        with pytest.raises(Exception):
            parse_srt_file("/nonexistent/file.srt")


class TestChunkSubtitles:
    def test_chunk_basic(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        chunks = chunk_subtitles(entries, window_minutes=5, overlap_minutes=1)
        assert len(chunks) > 0
        assert chunks[0].chunk_id == 0

    def test_chunk_overlap(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        chunks = chunk_subtitles(entries, window_minutes=5, overlap_minutes=1)
        if len(chunks) >= 2:
            # Overlap: entries near the boundary appear in both chunks
            c0_end = chunks[0].end_seconds
            c1_start = chunks[1].start_seconds
            assert c1_start < c0_end  # overlap exists

    def test_chunk_text_block_has_header(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        chunks = chunk_subtitles(entries, window_minutes=5, overlap_minutes=1)
        assert chunks[0].text_block.startswith("[")

    def test_chunk_empty_entries(self):
        chunks = chunk_subtitles([])
        assert chunks == []

    def test_chunk_single_entry(self):
        from src.timestamps_pipeline.models import SubtitleEntry
        entry = SubtitleEntry(
            index=1,
            start_seconds=0.0,
            end_seconds=2.0,
            start_timecode="00:00:00,000",
            end_timecode="00:00:02,000",
            text="Hello",
        )
        chunks = chunk_subtitles([entry], window_minutes=5, overlap_minutes=1)
        assert len(chunks) == 1
        assert len(chunks[0].entries) == 1

    def test_chunk_ids_sequential(self, sample_srt_text):
        entries = parse_srt(sample_srt_text)
        chunks = chunk_subtitles(entries, window_minutes=5, overlap_minutes=1)
        for i, chunk in enumerate(chunks):
            assert chunk.chunk_id == i
