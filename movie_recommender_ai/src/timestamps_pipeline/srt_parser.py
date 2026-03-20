import re
from typing import List
from .models import SubtitleEntry, SubtitleChunk
from .config import CHUNK_WINDOW_MINUTES, CHUNK_OVERLAP_MINUTES

TIMECODE_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)


def timecode_to_seconds(hours: str, minutes: str, seconds: str, millis: str) -> float:
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def seconds_to_timecode(total: float) -> str:
    hours = int(total // 3600)
    minutes = int((total % 3600) // 60)
    secs = int(total % 60)
    millis = int((total % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def parse_srt(text: str) -> List[SubtitleEntry]:
    """Parse an SRT string into a list of SubtitleEntry objects."""
    entries: List[SubtitleEntry] = []

    # Normalize line endings and strip BOM
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")

    blocks = re.split(r"\n\n+", text.strip())

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 2:
            continue

        # Find the timecode line (may not always be the second line)
        timecode_match = None
        timecode_idx = -1
        for i, line in enumerate(lines):
            m = TIMECODE_RE.search(line)
            if m:
                timecode_match = m
                timecode_idx = i
                break

        if not timecode_match:
            continue

        # Parse index from lines before the timecode
        index = 0
        if timecode_idx > 0:
            try:
                index = int(lines[timecode_idx - 1].strip())
            except ValueError:
                pass

        start_seconds = timecode_to_seconds(
            timecode_match.group(1), timecode_match.group(2),
            timecode_match.group(3), timecode_match.group(4),
        )
        end_seconds = timecode_to_seconds(
            timecode_match.group(5), timecode_match.group(6),
            timecode_match.group(7), timecode_match.group(8),
        )

        start_timecode = (
            f"{timecode_match.group(1)}:{timecode_match.group(2)}:"
            f"{timecode_match.group(3)},{timecode_match.group(4)}"
        )
        end_timecode = (
            f"{timecode_match.group(5)}:{timecode_match.group(6)}:"
            f"{timecode_match.group(7)},{timecode_match.group(8)}"
        )

        # Text is everything after the timecode line
        text_lines = lines[timecode_idx + 1:]
        subtitle_text = " ".join(line.strip() for line in text_lines if line.strip())

        if not subtitle_text:
            continue

        entries.append(SubtitleEntry(
            index=index,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            start_timecode=start_timecode,
            end_timecode=end_timecode,
            text=subtitle_text,
        ))

    return entries


def parse_srt_file(path: str) -> List[SubtitleEntry]:
    """Parse an SRT file, trying UTF-8 then Latin-1."""
    for encoding in ("utf-8", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as f:
                return parse_srt(f.read())
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Cannot decode SRT file: {path}")


def _format_chunk_text(entries: List[SubtitleEntry], chunk_start: float, chunk_end: float) -> str:
    """Format subtitle entries into a compact text block for LLM prompts."""
    header = f"[{seconds_to_timecode(chunk_start)} - {seconds_to_timecode(chunk_end)}]\n\n"
    lines = []
    for e in entries:
        # Only include start timecode (saves tokens)
        tc = e.start_timecode[:8]  # HH:MM:SS (drop millis)
        lines.append(f"{tc} {e.text}")
    return header + "\n".join(lines)


def chunk_subtitles(
    entries: List[SubtitleEntry],
    window_minutes: float = CHUNK_WINDOW_MINUTES,
    overlap_minutes: float = CHUNK_OVERLAP_MINUTES,
) -> List[SubtitleChunk]:
    """Split subtitle entries into overlapping time-windowed chunks."""
    if not entries:
        return []

    window_sec = window_minutes * 60
    overlap_sec = overlap_minutes * 60
    step_sec = window_sec - overlap_sec

    total_start = entries[0].start_seconds
    total_end = entries[-1].end_seconds

    chunks: List[SubtitleChunk] = []
    chunk_id = 0
    window_start = total_start

    while window_start < total_end:
        window_end = window_start + window_sec

        chunk_entries = [
            e for e in entries
            if e.start_seconds < window_end and e.end_seconds > window_start
        ]

        if chunk_entries:
            text_block = _format_chunk_text(chunk_entries, window_start, window_end)
            chunks.append(SubtitleChunk(
                chunk_id=chunk_id,
                start_seconds=window_start,
                end_seconds=window_end,
                entries=chunk_entries,
                text_block=text_block,
            ))
            chunk_id += 1

        window_start += step_sec

    return chunks
