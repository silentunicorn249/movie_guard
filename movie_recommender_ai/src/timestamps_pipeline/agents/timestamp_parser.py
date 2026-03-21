"""Phase 0: Extract timestamps already embedded in scene descriptions.

Some scraped scene descriptions contain explicit timestamps like:
  "At 1:23:45, a violent fight occurs"
  "Around the 45 minute mark, there is nudity"
  "1:05:30 - Brief gore scene"

This module extracts those timestamps via regex, producing ExtractedTimestamp
objects directly — bypassing the LLM pipeline for these scenes.
"""

import re
import logging
from typing import List, Optional, Tuple

from ..models import ExtractedTimestamp
from ...scraping.models import Scene

logger = logging.getLogger(__name__)

# Buffer around extracted timestamps (seconds)
_LEAD_BUFFER = 5.0
_TRAILING_BUFFER = 30.0  # Generous buffer since we only have a point-in-time

# --- Regex patterns for embedded timestamps ---

# HH:MM:SS or H:MM:SS
_HHMMSS_RE = re.compile(r'\b(\d{1,2}):(\d{2}):(\d{2})\b')

# MM:SS or M:SS (but not part of HH:MM:SS — use negative lookbehind)
_MMSS_RE = re.compile(r'(?<!\d:)\b(\d{1,3}):(\d{2})\b(?!:\d)')

# "at X minutes" / "around X minutes" / "the X minute mark" / "X minutes in"
_MINUTES_TEXT_RE = re.compile(
    r'(?:at|around|about|near|approximately|the)\s+'
    r'(?:the\s+)?'
    r'(\d{1,3})\s*(?:-?\s*(\d{1,3}))?\s*'
    r'minute(?:s)?\s*(?:mark|in|into)?',
    re.IGNORECASE,
)

# "X:XX into the film" / "X:XX mark"
_TIMECODE_CONTEXT_RE = re.compile(
    r'(\d{1,2}:\d{2}(?::\d{2})?)\s*(?:into|mark|in|of)',
    re.IGNORECASE,
)


def _parse_hhmmss(h: str, m: str, s: str) -> float:
    """Convert hours, minutes, seconds to total seconds."""
    return int(h) * 3600 + int(m) * 60 + int(s)


def _parse_mmss(m: str, s: str) -> float:
    """Convert minutes, seconds to total seconds."""
    return int(m) * 60 + int(s)


def extract_timestamp_from_description(text: str) -> Optional[Tuple[float, Optional[float]]]:
    """Try to extract a timestamp (start, optional end) from a scene description.

    Returns (start_seconds, end_seconds_or_None) or None if no timestamp found.
    """
    # Try HH:MM:SS first (most precise)
    match = _HHMMSS_RE.search(text)
    if match:
        seconds = _parse_hhmmss(match.group(1), match.group(2), match.group(3))
        if 0 < seconds < 14400:  # Sanity: 0 to 4 hours
            return (seconds, None)

    # Try "at X minutes" / "around X-Y minutes" patterns
    match = _MINUTES_TEXT_RE.search(text)
    if match:
        start_min = int(match.group(1))
        end_min = int(match.group(2)) if match.group(2) else None
        if 0 < start_min < 240:  # Sanity: 0 to 4 hours
            start_sec = start_min * 60
            end_sec = end_min * 60 if end_min and end_min > start_min else None
            return (start_sec, end_sec)

    # Try timecode with context ("1:23 into the film")
    match = _TIMECODE_CONTEXT_RE.search(text)
    if match:
        tc = match.group(1)
        parts = tc.split(":")
        if len(parts) == 3:
            seconds = _parse_hhmmss(parts[0], parts[1], parts[2])
        elif len(parts) == 2:
            seconds = _parse_mmss(parts[0], parts[1])
        else:
            return None
        if 0 < seconds < 14400:
            return (seconds, None)

    # Try MM:SS (less reliable — could be a score, time of day, etc.)
    # Only accept if the description has time-related context words
    time_context_words = re.compile(
        r'(?:at|around|about|approximately|near|timestamp|time|mark|scene|moment|minute)',
        re.IGNORECASE,
    )
    if time_context_words.search(text):
        match = _MMSS_RE.search(text)
        if match:
            seconds = _parse_mmss(match.group(1), match.group(2))
            if 60 < seconds < 14400:  # At least 1 minute, at most 4 hours
                return (seconds, None)

    return None


def extract_embedded_timestamps(scenes: List[Scene]) -> Tuple[List[ExtractedTimestamp], List[int]]:
    """Extract timestamps from scene descriptions that contain explicit time references.

    Returns:
        - List of ExtractedTimestamp objects for scenes with embedded timestamps
        - List of scene indices that were successfully extracted (to skip in LLM pipeline)
    """
    timestamps: List[ExtractedTimestamp] = []
    extracted_indices: List[int] = []

    for i, scene in enumerate(scenes):
        result = extract_timestamp_from_description(scene.description)
        if result is None:
            continue

        start_sec, end_sec = result

        # Apply buffers
        ts_start = max(0, start_sec - _LEAD_BUFFER)
        if end_sec is not None:
            ts_end = end_sec + _TRAILING_BUFFER
        else:
            ts_end = start_sec + _TRAILING_BUFFER

        timestamps.append(ExtractedTimestamp(
            start=ts_start,
            end=ts_end,
            category=scene.type,
            description=scene.description,
            spoiler=False,  # Will be refined in spoiler detection phase
            confidence=0.95,  # High confidence — timestamp was explicitly stated
        ))
        extracted_indices.append(i)

        logger.info(
            f"Phase 0: Extracted timestamp from scene {i} description: "
            f"{ts_start:.0f}s - {ts_end:.0f}s ({scene.type.value})"
        )

    if extracted_indices:
        logger.info(
            f"Phase 0: Extracted {len(extracted_indices)} timestamps from scene descriptions "
            f"(indices: {extracted_indices})"
        )

    return timestamps, extracted_indices
