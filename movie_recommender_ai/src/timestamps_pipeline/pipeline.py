import asyncio
import logging
import os
from typing import List, Optional

from .models import PipelineRequest, PipelineResult, ExtractedTimestamp, SubtitleChunk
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
    RATE_LIMITS,
)
from .LLMs.rate_limiter import RateLimiter, RateLimitConfig
from .LLMs.provider_router import ProviderRouter
from .LLMs.groq_client import GroqClient
from .LLMs.google_client import GoogleClient
from .LLMs.openrouter_client import OpenRouterClient
from ..scraping.models import ScraperOptions, CleanStreamSegment, Scene
from ..scraping.subtitle_scraper.subtitle_getter import get_subtitles
from ..scraping.scene_scraper.cleanstream import fetch_cleanstream_segments
from ..scraping.scene_scraper.screenplay import fetch_screenplay
from .script_aligner import align_screenplay

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Infrastructure builders
# ---------------------------------------------------------------------------

def build_rate_limiter() -> RateLimiter:
    """Create a RateLimiter pre-configured from RATE_LIMITS in config."""
    rl = RateLimiter()
    for (provider, model), limits in RATE_LIMITS.items():
        rl.register(provider, model, RateLimitConfig(*limits))
    return rl


def build_clients() -> dict:
    """Instantiate LLM provider clients for every configured API key."""
    clients = {}
    if GROQ_API_KEY:
        clients["groq"] = GroqClient(api_key=GROQ_API_KEY)
    if GOOGLE_API_KEY:
        clients["google"] = GoogleClient(api_key=GOOGLE_API_KEY)
    if OPENROUTER_API_KEY:
        clients["openrouter"] = OpenRouterClient(api_key=OPENROUTER_API_KEY)
    return clients


def build_router(
    movie_title: str,
    imdb_id: str,
    clients: Optional[dict] = None,
    rate_limiter: Optional[RateLimiter] = None,
) -> tuple[ProviderRouter, RateLimiter]:
    """Build a ProviderRouter with movie context set on all clients.

    Accepts optional pre-built clients/rate_limiter for dependency injection
    (useful in tests); falls back to building fresh ones.
    """
    if rate_limiter is None:
        rate_limiter = build_rate_limiter()
    if clients is None:
        clients = build_clients()

    for client in clients.values():
        client.current_movie_title = movie_title
        client.current_movie_imdb_id = imdb_id

    return ProviderRouter(clients, rate_limiter), rate_limiter


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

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
            overlap_start = max(existing.start, ts.start)
            overlap_end = min(existing.end, ts.end)
            if overlap_start >= overlap_end:
                continue
            overlap_duration = overlap_end - overlap_start
            shorter_duration = min(existing.end - existing.start, ts.end - ts.start)
            if shorter_duration > 0 and overlap_duration / shorter_duration >= DEDUP_OVERLAP_THRESHOLD:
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
    imdb_dir = os.path.join(SUBTITLE_DIR, imdb_id)
    if os.path.isdir(imdb_dir):
        for fname in os.listdir(imdb_dir):
            if fname.endswith(".srt"):
                return os.path.join(imdb_dir, fname)
    raise FileNotFoundError(f"No subtitle file found for {imdb_id} in {SUBTITLE_DIR}")


def _post_process(timestamps: List[ExtractedTimestamp]) -> List[ExtractedTimestamp]:
    """Dedup, filter by confidence/validity, and sort timestamps."""
    timestamps = _dedup_timestamps(timestamps)
    timestamps = [
        t for t in timestamps
        if t.confidence >= TIMESTAMP_CONFIDENCE_THRESHOLD
        and t.end >= t.start
        and t.start >= 0
    ]
    timestamps.sort(key=lambda t: t.start)
    return timestamps


# ---------------------------------------------------------------------------
# Shared pipeline phases (used by both run_pipeline and test-pipeline)
# ---------------------------------------------------------------------------

async def run_phases(
    scenes: List[Scene],
    chunks: List[SubtitleChunk],
    router: ProviderRouter,
    rate_limiter: RateLimiter,
    movie_title: str,
    aligned_actions=None,
    extra_timestamps: Optional[List[ExtractedTimestamp]] = None,
) -> List[ExtractedTimestamp]:
    """Execute Phase 0 → 2 + spoiler refinement + post-processing.

    This is the shared core that both the full pipeline and the test-pipeline
    endpoint call, eliminating duplication.

    Args:
        scenes: Scraped scene descriptions to process.
        chunks: Pre-chunked subtitle windows.
        router: Configured ProviderRouter for LLM calls.
        rate_limiter: Rate limiter instance.
        movie_title: For spoiler refinement context.
        aligned_actions: Optional screenplay action blocks aligned to subtitles.
        extra_timestamps: Pre-validated timestamps (e.g. from CleanStream) to
            merge into the final output without running through the LLM.

    Returns:
        Post-processed list of ExtractedTimestamp objects.
    """
    # Phase 0: Extract timestamps embedded in scene descriptions (regex)
    phase0_timestamps, extracted_indices = extract_embedded_timestamps(scenes)
    if phase0_timestamps:
        logger.info(f"Phase 0: {len(phase0_timestamps)} timestamps extracted from descriptions")

    # Filter out scenes already handled by Phase 0
    remaining_scenes = [s for i, s in enumerate(scenes) if i not in set(extracted_indices)]
    logger.info(
        f"Scenes: {len(scenes)} total, {len(extracted_indices)} from Phase 0, "
        f"{len(remaining_scenes)} for LLM pipeline"
    )

    # Phase 1: Scene Location
    logger.info(f"Phase 1: Locating {len(remaining_scenes)} scenes across {len(chunks)} chunks")
    locations = await locate_scenes(remaining_scenes, chunks, router, rate_limiter, aligned_actions)

    matched_count = sum(1 for loc in locations if loc.matched_chunk_ids)
    logger.info(f"Phase 1 complete: {matched_count}/{len(remaining_scenes)} scenes located")

    # Phase 2: Timestamp Extraction
    logger.info("Phase 2: Extracting precise timestamps")
    llm_timestamps = await extract_timestamps(remaining_scenes, locations, chunks, router, rate_limiter)
    logger.info(f"Phase 2 complete: {len(llm_timestamps)} timestamps extracted")

    # Combine all timestamp sources
    timestamps = (extra_timestamps or []) + phase0_timestamps + llm_timestamps

    # Spoiler refinement
    if timestamps:
        logger.info("Refining spoiler classifications")
        timestamps = await refine_spoilers(timestamps, movie_title, router, rate_limiter)

    # Post-processing
    return _post_process(timestamps)


# ---------------------------------------------------------------------------
# Full pipeline entry point
# ---------------------------------------------------------------------------

async def run_pipeline(
    request: PipelineRequest,
    router: Optional[ProviderRouter] = None,
    rate_limiter: Optional[RateLimiter] = None,
) -> PipelineResult:
    """Main pipeline entry point.

    Args:
        request: Movie identification (title + IMDB ID).
        router: Optional pre-built ProviderRouter (for DI / testing).
        rate_limiter: Optional pre-built RateLimiter (for DI / testing).
    """
    errors: List[str] = []

    # 1 — Cache check
    cached = get_cached_pipeline_result(request.movie_title, request.imdb_id)
    if cached is not None:
        logger.info(f"Pipeline cache hit for {request.movie_title}")
        return cached

    # 2 — Load scraped scenes + CleanStream + screenplay concurrently
    logger.info(f"Loading scraped scenes for {request.movie_title}")

    scraper_result, cleanstream_segments, screenplay_blocks = await asyncio.gather(
        get_subtitles(ScraperOptions(
            movie_title=request.movie_title,
            imdb_id=request.imdb_id,
        )),
        fetch_cleanstream_segments(
            imdb_id=request.imdb_id,
            movie_title=request.movie_title,
        ),
        fetch_screenplay(
            movie_title=request.movie_title,
            imdb_id=request.imdb_id,
        ),
        return_exceptions=False,
    )

    scenes = scraper_result.scenes
    errors.extend(scraper_result.errors)

    cleanstream_timestamps = _cleanstream_to_timestamps(cleanstream_segments)
    if cleanstream_timestamps:
        logger.info(f"CleanStream: injecting {len(cleanstream_timestamps)} pre-validated timestamps")

    if not scenes and not cleanstream_timestamps:
        logger.warning(f"No scenes found for {request.movie_title}")
        result = PipelineResult(timestamps=[], errors=errors + ["No scenes found from scrapers"])
        set_cached_pipeline_result(request.movie_title, request.imdb_id, result)
        return result

    # 3 — Load & chunk subtitles
    try:
        srt_path = _find_subtitle_file(request.imdb_id)
    except FileNotFoundError as e:
        return PipelineResult(timestamps=[], errors=errors + [str(e)])

    entries = parse_srt_file(srt_path)
    if not entries:
        return PipelineResult(timestamps=[], errors=errors + ["Empty subtitle file"])

    chunks = chunk_subtitles(entries)
    logger.info(f"Parsed {len(entries)} subtitle entries into {len(chunks)} chunks")

    # 4 — Align screenplay (if available)
    aligned_actions = None
    if screenplay_blocks:
        aligned_actions = align_screenplay(screenplay_blocks, entries)
        if aligned_actions:
            logger.info(f"Screenplay: aligned {len(aligned_actions)} action blocks with timestamps")
        else:
            logger.info("Screenplay found but alignment produced no usable actions")

    # 5 — Build LLM infrastructure (unless injected)
    if router is None:
        clients = build_clients()
        if not clients:
            return PipelineResult(timestamps=[], errors=errors + ["No LLM API keys configured"])
        router, rate_limiter = build_router(
            request.movie_title, request.imdb_id, clients, rate_limiter,
        )
    elif rate_limiter is None:
        rate_limiter = build_rate_limiter()

    # 6 — Run all LLM phases
    timestamps = await run_phases(
        scenes=scenes,
        chunks=chunks,
        router=router,
        rate_limiter=rate_limiter,
        movie_title=request.movie_title,
        aligned_actions=aligned_actions,
        extra_timestamps=cleanstream_timestamps,
    )

    # 7 — Cache & return
    result = PipelineResult(
        timestamps=timestamps,
        errors=errors,
        metadata={
            "scenes_found": len(scenes),
            "cleanstream_injected": len(cleanstream_timestamps),
            "screenplay_actions_aligned": len(aligned_actions) if aligned_actions else 0,
            "timestamps_extracted": len(timestamps),
        },
    )
    set_cached_pipeline_result(request.movie_title, request.imdb_id, result)

    logger.info(f"Pipeline complete: {len(timestamps)} final timestamps for {request.movie_title}")
    return result
