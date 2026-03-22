"""Align screenplay dialogue with subtitle timestamps to estimate action block timing.

Core algorithm:
1. Extract dialogue blocks from parsed screenplay (with position indices)
2. Extract dialogue from subtitle entries (with timestamps)
3. Fuzzy-match screenplay dialogue to subtitle dialogue using word overlap
4. Build a mapping: script_position -> approximate_seconds via interpolation
5. Estimate timestamps for ACTION blocks between matched anchors
"""

import logging
from typing import List, Optional

from pydantic import BaseModel

from ..scraping.screenplay_parser import ScreenplayBlock, BlockType
from .models import SubtitleEntry

logger = logging.getLogger(__name__)

# Minimum word overlap ratio to consider a dialogue match
MATCH_THRESHOLD = 0.45
# Minimum words in a dialogue line to attempt matching (skip very short lines)
MIN_WORDS_FOR_MATCH = 3


class AlignedAction(BaseModel):
    """An action block from the screenplay with estimated timestamp."""
    text: str
    estimated_start_seconds: float
    estimated_end_seconds: float
    confidence: float  # Higher when between two strong anchors


class DialogueAnchor(BaseModel):
    """A confirmed match between screenplay dialogue and subtitle timestamp."""
    script_position: int
    subtitle_seconds: float
    match_quality: float  # 0-1, how well the text matched


def _normalize_text(text: str) -> set[str]:
    """Normalize text to a set of lowercase words for comparison."""
    return set(text.lower().split())


def _word_overlap(text_a: str, text_b: str) -> float:
    """Calculate normalized word overlap between two text strings."""
    words_a = _normalize_text(text_a)
    words_b = _normalize_text(text_b)
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    max_len = max(len(words_a), len(words_b))
    return len(intersection) / max_len if max_len > 0 else 0.0


def _build_anchors(
    dialogue_blocks: List[ScreenplayBlock],
    subtitle_entries: List[SubtitleEntry],
) -> List[DialogueAnchor]:
    """Match screenplay dialogue to subtitle entries to create time anchors.

    Uses a greedy forward-matching approach:
    - For each screenplay dialogue block, scan subtitle entries for best match
    - Only scan forward from the last matched subtitle position (preserves order)
    - This maintains the sequential ordering constraint of both sources
    """
    anchors: List[DialogueAnchor] = []
    sub_start_idx = 0  # Track position to ensure forward progress

    for block in dialogue_blocks:
        if len(block.text.split()) < MIN_WORDS_FOR_MATCH:
            continue

        best_match: Optional[tuple[int, float]] = None  # (sub_idx, overlap)

        # Search forward from last match, with a lookahead window
        # The window prevents getting stuck if subtitles skip some dialogue
        search_end = min(sub_start_idx + 100, len(subtitle_entries))

        for j in range(sub_start_idx, search_end):
            entry = subtitle_entries[j]
            overlap = _word_overlap(block.text, entry.text)

            if overlap >= MATCH_THRESHOLD:
                if best_match is None or overlap > best_match[1]:
                    best_match = (j, overlap)
                    # If very good match, stop searching further
                    if overlap > 0.7:
                        break

        if best_match is not None:
            sub_idx, quality = best_match
            entry = subtitle_entries[sub_idx]
            anchors.append(DialogueAnchor(
                script_position=block.position_index,
                subtitle_seconds=entry.start_seconds,
                match_quality=quality,
            ))
            # Move forward past this match to maintain ordering
            sub_start_idx = sub_idx + 1

    return anchors


def _interpolate_timestamp(
    position: int,
    anchors: List[DialogueAnchor],
) -> Optional[tuple[float, float]]:
    """Interpolate a timestamp for a given script position using surrounding anchors.

    Returns (estimated_seconds, confidence) or None if can't interpolate.
    """
    if not anchors:
        return None

    # Find surrounding anchors
    prev_anchor: Optional[DialogueAnchor] = None
    next_anchor: Optional[DialogueAnchor] = None

    for anchor in anchors:
        if anchor.script_position <= position:
            prev_anchor = anchor
        elif next_anchor is None:
            next_anchor = anchor
            break

    if prev_anchor and next_anchor:
        # Linear interpolation between two anchors
        pos_range = next_anchor.script_position - prev_anchor.script_position
        if pos_range == 0:
            return prev_anchor.subtitle_seconds, 0.5

        t = (position - prev_anchor.script_position) / pos_range
        estimated = prev_anchor.subtitle_seconds + t * (
            next_anchor.subtitle_seconds - prev_anchor.subtitle_seconds
        )
        # Confidence based on anchor quality and distance
        avg_quality = (prev_anchor.match_quality + next_anchor.match_quality) / 2
        distance_penalty = min(pos_range / 50, 0.3)  # Penalize wide gaps
        confidence = max(0.2, avg_quality - distance_penalty)
        return estimated, confidence

    elif prev_anchor:
        # Extrapolate forward from last anchor
        return prev_anchor.subtitle_seconds + 10.0, 0.3

    elif next_anchor:
        # Extrapolate backward from first anchor
        return max(0, next_anchor.subtitle_seconds - 10.0), 0.3

    return None


def align_screenplay(
    blocks: List[ScreenplayBlock],
    subtitle_entries: List[SubtitleEntry],
) -> List[AlignedAction]:
    """Align a parsed screenplay with subtitle entries to timestamp action blocks.

    Returns a list of action blocks with estimated timestamps, suitable for
    enriching subtitle chunks in the LLM pipeline.
    """
    if not blocks or not subtitle_entries:
        return []

    # Step 1: Get dialogue blocks for matching
    dialogue_blocks = [b for b in blocks if b.type == BlockType.DIALOGUE]
    if not dialogue_blocks:
        logger.warning("No dialogue blocks in screenplay — cannot align")
        return []

    # Step 2: Build time anchors by matching dialogue
    anchors = _build_anchors(dialogue_blocks, subtitle_entries)
    if len(anchors) < 3:
        logger.warning(
            f"Only {len(anchors)} dialogue anchors found — alignment too unreliable"
        )
        return []

    logger.info(
        f"Built {len(anchors)} dialogue anchors "
        f"(avg quality: {sum(a.match_quality for a in anchors) / len(anchors):.2f})"
    )

    # Step 3: Estimate timestamps for action blocks
    action_blocks = [b for b in blocks if b.type == BlockType.ACTION]
    aligned_actions: List[AlignedAction] = []

    for action in action_blocks:
        result = _interpolate_timestamp(action.position_index, anchors)
        if result is None:
            continue

        estimated_seconds, confidence = result

        # Estimate end time: use next block's estimated start, or add 15s
        next_pos = action.position_index + 1
        next_result = _interpolate_timestamp(next_pos, anchors)
        if next_result:
            end_seconds = next_result[0]
        else:
            end_seconds = estimated_seconds + 15.0

        # Ensure minimum duration
        if end_seconds <= estimated_seconds:
            end_seconds = estimated_seconds + 5.0

        aligned_actions.append(AlignedAction(
            text=action.text,
            estimated_start_seconds=estimated_seconds,
            estimated_end_seconds=end_seconds,
            confidence=confidence,
        ))

    logger.info(f"Aligned {len(aligned_actions)} action blocks with timestamps")
    return aligned_actions


def get_actions_for_time_range(
    aligned_actions: List[AlignedAction],
    start_seconds: float,
    end_seconds: float,
    min_confidence: float = 0.2,
) -> List[AlignedAction]:
    """Get aligned action blocks that overlap with a given time range.

    Used to enrich subtitle chunks with screenplay action descriptions.
    """
    return [
        a for a in aligned_actions
        if a.estimated_start_seconds < end_seconds
        and a.estimated_end_seconds > start_seconds
        and a.confidence >= min_confidence
    ]
