import logging
import os
from typing import List

from .models import PipelineRequest, PipelineResult, ExtractedTimestamp
from .cache import get_cached_pipeline_result, set_cached_pipeline_result
from .srt_parser import parse_srt_file, chunk_subtitles
from .agents.scene_locator import locate_scenes
from .agents.timestamp_extractor import extract_timestamps, refine_spoilers
from .agents.timestamp_parser import extract_embedded_timestamps
from .config import (
    SUBTITLE_DIR,
    TIMESTAMP_CONFIDENCE_THRESHOLD,
    DEDUP_OVERLAP_THRESHOLD,
    GROQ_API_KEY,
    GOOGLE_API_KEY,
    OPENROUTER_API_KEY,
)
from .LLMs.rate_limiter import RateLimiter, RateLimitConfig
from .LLMs.provider_router import ProviderRouter
from .LLMs.groq_client import GroqClient
from .LLMs.google_client import GoogleClient
from .LLMs.openrouter_client import OpenRouterClient
from ..scraping.models import ScraperOptions, CleanStreamSegment
from ..scraping.subtitle_scraper.subtitle_getter import get_subtitles
from ..scraping.scene_scraper.cleanstream import fetch_cleanstream_segments
from ..scraping.scene_scraper.screenplay import fetch_screenplay
from .script_aligner import align_screenplay

logger = logging.getLogger(__name__)


def _build_rate_limiter() -> RateLimiter:
    rl = RateLimiter()
    # Groq models
    rl.register("groq", "llama-3.3-70b-versatile", RateLimitConfig(30, 1000, 12000, 100000))
    rl.register("groq", "llama-3.1-8b-instant", RateLimitConfig(30, 14400, 6000, 500000))
    rl.register("groq", "meta-llama/llama-4-scout-17b-16e-instruct", RateLimitConfig(30, 1000, 30000, 500000))
    rl.register("groq", "qwen/qwen3-32b", RateLimitConfig(60, 1000, 6000, 500000))
    # Google models
    rl.register("google", "gemini-2.5-flash-lite", RateLimitConfig(10, 20, 250000, 0))
    rl.register("google", "gemini-2.5-flash", RateLimitConfig(5, 20, 250000, 0))
    rl.register("google", "gemini-2.0-flash-lite", RateLimitConfig(15, 500, 250000, 0))
    rl.register("google", "gemini-2.0-flash", RateLimitConfig(15, 500, 250000, 0))
    # OpenRouter models
    rl.register("openrouter", "meta-llama/llama-3.3-70b-instruct:free", RateLimitConfig(20, 50, 0, 0))
    rl.register("openrouter", "qwen/qwen3-coder-480b-a35b:free", RateLimitConfig(20, 50, 0, 0))
    return rl


def _build_clients() -> dict:
    clients = {}
    if GROQ_API_KEY:
        clients["groq"] = GroqClient(api_key=GROQ_API_KEY)
    if GOOGLE_API_KEY:
        clients["google"] = GoogleClient(api_key=GOOGLE_API_KEY)
    if OPENROUTER_API_KEY:
        clients["openrouter"] = OpenRouterClient(api_key=OPENROUTER_API_KEY)
    return clients


def _dedup_timestamps(timestamps: List[ExtractedTimestamp]) -> List[ExtractedTimestamp]:
    """Merge overlapping timestamps with the same category."""
    if not timestamps:
        return []

    sorted_ts = sorted(timestamps, key=lambda t: (t.category.value, t.start))
    result: List[ExtractedTimestamp] = []

    for ts in sorted_ts:
        merged = False
        for i, existing in enumerate(result):
            if existing.category != ts.category:
                continue
            # Calculate overlap
            overlap_start = max(existing.start, ts.start)
            overlap_end = min(existing.end, ts.end)
            if overlap_start >= overlap_end:
                continue
            overlap_duration = overlap_end - overlap_start
            shorter_duration = min(existing.end - existing.start, ts.end - ts.start)
            if shorter_duration > 0 and overlap_duration / shorter_duration >= DEDUP_OVERLAP_THRESHOLD:
                # Merge: keep wider range, higher confidence description
                result[i] = existing.model_copy(update={
                    "start": min(existing.start, ts.start),
                    "end": max(existing.end, ts.end),
                    "confidence": max(existing.confidence, ts.confidence),
                    "description": ts.description if ts.confidence > existing.confidence else existing.description,
                })
                merged = True
                break
        if not merged:
            result.append(ts)

    return result


def _cleanstream_to_timestamps(segments: list[CleanStreamSegment]) -> list[ExtractedTimestamp]:
    """Convert CleanStream segments into ExtractedTimestamp objects."""
    timestamps = []
    for seg in segments:
        desc = seg.description if seg.description else f"{seg.category.value} content"
        timestamps.append(ExtractedTimestamp(
            start=seg.start_seconds,
            end=seg.end_seconds,
            category=seg.category,
            description=desc,
            spoiler=False,
            confidence=0.90,
        ))
    return timestamps


def _find_subtitle_file(imdb_id: str) -> str:
    """Find the SRT subtitle file for a movie."""
    srt_path = os.path.join(SUBTITLE_DIR, imdb_id, f"{imdb_id}.srt")
    if os.path.exists(srt_path):
        return srt_path
    # Check for any .srt file in the directory
    imdb_dir = os.path.join(SUBTITLE_DIR, imdb_id)
    if os.path.isdir(imdb_dir):
        for fname in os.listdir(imdb_dir):
            if fname.endswith(".srt"):
                return os.path.join(imdb_dir, fname)
    raise FileNotFoundError(f"No subtitle file found for {imdb_id} in {SUBTITLE_DIR}")


async def run_pipeline(request: PipelineRequest) -> PipelineResult:
    """Main pipeline entry point.

    Steps:
    1. Check pipeline cache
    2. Load scraped scenes
    3. Load/parse subtitle file
    4. Chunk subtitles
    5. Phase 0: Extract timestamps embedded in scene descriptions (regex)
    6. Phase 1: Scene Location (LLM — only for remaining scenes)
    7. Phase 2: Timestamp Extraction (LLM)
    8. Spoiler refinement
    9. Post-processing
    10. Cache & return
    """
    errors: List[str] = []

    # Step 1 — Cache check
    cached = get_cached_pipeline_result(request.movie_title, request.imdb_id)
    if cached is not None:
        logger.info(f"Pipeline cache hit for {request.movie_title}")
        return cached

    # Step 2 — Load scraped scenes + CleanStream segments concurrently
    import asyncio as _asyncio
    logger.info(f"Loading scraped scenes for {request.movie_title}")

    scraper_task = get_subtitles(ScraperOptions(
        movie_title=request.movie_title,
        imdb_id=request.imdb_id,
    ))
    cleanstream_task = fetch_cleanstream_segments(
        imdb_id=request.imdb_id,
        movie_title=request.movie_title,
    )
    screenplay_task = fetch_screenplay(
        movie_title=request.movie_title,
        imdb_id=request.imdb_id,
    )
    scraper_result, cleanstream_segments, screenplay_blocks = await _asyncio.gather(
        scraper_task, cleanstream_task, screenplay_task, return_exceptions=False,
    )

    scenes = scraper_result.scenes
    errors.extend(scraper_result.errors)

    # Convert CleanStream segments to direct timestamps (skip LLM pipeline)
    cleanstream_timestamps = _cleanstream_to_timestamps(cleanstream_segments)
    if cleanstream_timestamps:
        logger.info(
            f"CleanStream: injecting {len(cleanstream_timestamps)} pre-validated timestamps"
        )

    if not scenes and not cleanstream_timestamps:
        logger.warning(f"No scenes found for {request.movie_title}")
        result = PipelineResult(timestamps=[], errors=errors + ["No scenes found from scrapers"])
        set_cached_pipeline_result(request.movie_title, request.imdb_id, result)
        return result

    # Step 3 — Load subtitle file
    try:
        srt_path = _find_subtitle_file(request.imdb_id)
    except FileNotFoundError as e:
        return PipelineResult(timestamps=[], errors=errors + [str(e)])

    # Step 4 — Parse & chunk subtitles
    entries = parse_srt_file(srt_path)
    if not entries:
        return PipelineResult(timestamps=[], errors=errors + ["Empty subtitle file"])

    chunks = chunk_subtitles(entries)
    logger.info(f"Parsed {len(entries)} subtitle entries into {len(chunks)} chunks")

    # Step 4b — Align screenplay with subtitles (if screenplay available)
    aligned_actions = None
    if screenplay_blocks:
        aligned_actions = align_screenplay(screenplay_blocks, entries)
        if aligned_actions:
            logger.info(f"Screenplay: aligned {len(aligned_actions)} action blocks with timestamps")
        else:
            logger.info("Screenplay found but alignment produced no usable actions")

    # Build LLM infrastructure
    rate_limiter = _build_rate_limiter()
    clients = _build_clients()
    if not clients:
        return PipelineResult(timestamps=[], errors=errors + ["No LLM API keys configured"])

    # Set movie context on all clients for cache folder naming
    for client in clients.values():
        client.current_movie_title = request.movie_title
        client.current_movie_imdb_id = request.imdb_id

    router = ProviderRouter(clients, rate_limiter)

    # Step 5 — Phase 0: Extract embedded timestamps from descriptions
    phase0_timestamps, extracted_indices = extract_embedded_timestamps(scenes)
    if phase0_timestamps:
        logger.info(f"Phase 0: {len(phase0_timestamps)} timestamps extracted from descriptions")

    # Filter out scenes already handled by Phase 0
    remaining_scenes = [s for i, s in enumerate(scenes) if i not in set(extracted_indices)]
    logger.info(
        f"Scenes: {len(scenes)} total, {len(extracted_indices)} from Phase 0, "
        f"{len(remaining_scenes)} for LLM pipeline"
    )

    # Step 6 — Phase 1: Scene Location (only for remaining scenes)
    logger.info(f"Phase 1: Locating {len(remaining_scenes)} scenes across {len(chunks)} chunks")
    locations = await locate_scenes(remaining_scenes, chunks, router, rate_limiter, aligned_actions)

    matched_count = sum(1 for loc in locations if loc.matched_chunk_ids)
    logger.info(f"Phase 1 complete: {matched_count}/{len(remaining_scenes)} scenes located")

    # Step 7 — Phase 2: Timestamp Extraction
    logger.info("Phase 2: Extracting precise timestamps")
    llm_timestamps = await extract_timestamps(remaining_scenes, locations, chunks, router, rate_limiter)
    logger.info(f"Phase 2 complete: {len(llm_timestamps)} timestamps extracted")

    # Combine CleanStream + Phase 0 + LLM timestamps
    timestamps = cleanstream_timestamps + phase0_timestamps + llm_timestamps

    # Step 7 — Spoiler refinement
    if timestamps:
        logger.info("Refining spoiler classifications")
        timestamps = await refine_spoilers(timestamps, request.movie_title, router, rate_limiter)

    # Step 8 — Post-processing
    timestamps = _dedup_timestamps(timestamps)
    timestamps = [
        t for t in timestamps
        if t.confidence >= TIMESTAMP_CONFIDENCE_THRESHOLD
        and t.end >= t.start
        and t.start >= 0
    ]
    timestamps.sort(key=lambda t: t.start)

    # Step 9 — Cache & return
    result = PipelineResult(
        timestamps=timestamps,
        errors=errors,
        metadata={
            "scenes_found": len(scenes),
            "cleanstream_injected": len(cleanstream_timestamps),
            "screenplay_actions_aligned": len(aligned_actions) if aligned_actions else 0,
            "phase0_extracted": len(phase0_timestamps),
            "scenes_for_llm": len(remaining_scenes),
            "scenes_located": matched_count,
            "timestamps_extracted": len(timestamps),
        },
    )
    set_cached_pipeline_result(request.movie_title, request.imdb_id, result)

    logger.info(f"Pipeline complete: {len(timestamps)} final timestamps for {request.movie_title}")
    return result
