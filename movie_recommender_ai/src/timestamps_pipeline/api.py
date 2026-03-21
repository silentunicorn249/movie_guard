import logging
import os
from typing import List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException

from .models import PipelineRequest, PipelineResult, BackendTimestamp
from .pipeline import run_pipeline, _build_rate_limiter, _build_clients, _dedup_timestamps, _find_subtitle_file
from .srt_parser import parse_srt_file, chunk_subtitles
from .agents.scene_locator import locate_scenes
from .agents.timestamp_extractor import extract_timestamps, refine_spoilers
from .agents.timestamp_parser import extract_embedded_timestamps
from .cache import clear_pipeline_cache
from .LLMs.llm_cache import clear_phase_cache, clear_all_llm_cache
from .LLMs.provider_router import ProviderRouter
from .config import TIMESTAMP_CONFIDENCE_THRESHOLD
from ..scraping.models import Scene, SceneType
from ..scraping.cache import get_cached_result, set_cached_result, CACHE_DIR as SCRAPER_CACHE_DIR
from ..scraping.models import ScraperResult

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Movie Timestamp AI Pipeline", version="1.0.0")


@app.post("/generate-timestamps", response_model=list[BackendTimestamp])
async def generate_timestamps(request: PipelineRequest):
    """Generate content warning timestamps for a movie.

    Called by the Node.js backend worker via HTTP.
    Returns ITimestamp[]-compatible JSON array.
    """
    try:
        result = await run_pipeline(request)

        return [
            BackendTimestamp(
                start=t.start,
                end=t.end,
                category=t.category,
                description=t.description,
                spoiler=t.spoiler,
            )
            for t in result.timestamps
        ]

    except Exception as e:
        logging.exception("Pipeline failed")
        raise HTTPException(status_code=500, detail=str(e))


class TestScene(BaseModel):
    description: str
    type: str  # "SEXUAL" or "GORY"
    source: str = "manual"


class TestPipelineRequest(BaseModel):
    movie_title: str
    imdb_id: str
    scenes: List[TestScene]


@app.post("/test-pipeline", response_model=list[BackendTimestamp])
async def test_pipeline(request: TestPipelineRequest):
    """Test the LLM pipeline with manually provided scenes.

    Bypasses the scrapers entirely — useful for debugging the LLM
    phases when scrapers return empty or when you want to test with
    specific scene descriptions.
    """
    try:
        scenes = [
            Scene(
                description=s.description,
                type=SceneType(s.type),
                source=s.source,
            )
            for s in request.scenes
        ]

        # Load and parse subtitles
        srt_path = _find_subtitle_file(request.imdb_id)
        entries = parse_srt_file(srt_path)
        if not entries:
            raise HTTPException(status_code=400, detail="Empty subtitle file")

        chunks = chunk_subtitles(entries)
        logging.info(f"Parsed {len(entries)} entries into {len(chunks)} chunks")

        # Build LLM infra
        rate_limiter = _build_rate_limiter()
        clients = _build_clients()
        if not clients:
            raise HTTPException(status_code=500, detail="No LLM API keys configured")

        # Set movie context on all clients for cache folder naming
        for client in clients.values():
            client.current_movie_title = request.movie_title
            client.current_movie_imdb_id = request.imdb_id

        router = ProviderRouter(clients, rate_limiter)

        # Phase 0: Extract embedded timestamps from descriptions
        phase0_timestamps, extracted_indices = extract_embedded_timestamps(scenes)
        if phase0_timestamps:
            logging.info(f"Phase 0: {len(phase0_timestamps)} timestamps from descriptions")

        # Filter out scenes handled by Phase 0
        remaining_scenes = [s for i, s in enumerate(scenes) if i not in set(extracted_indices)]
        logging.info(
            f"Scenes: {len(scenes)} total, {len(extracted_indices)} Phase 0, "
            f"{len(remaining_scenes)} for LLM"
        )

        # Phase 1: Scene Location
        logging.info(f"Phase 1: Locating {len(remaining_scenes)} scenes")
        locations = await locate_scenes(remaining_scenes, chunks, router, rate_limiter)
        matched = sum(1 for l in locations if l.matched_chunk_ids)
        logging.info(f"Phase 1 done: {matched}/{len(remaining_scenes)} located")

        # Phase 2: Timestamp Extraction
        logging.info("Phase 2: Extracting timestamps")
        llm_timestamps = await extract_timestamps(remaining_scenes, locations, chunks, router, rate_limiter)
        logging.info(f"Phase 2 done: {len(llm_timestamps)} timestamps")

        # Combine Phase 0 + LLM timestamps
        timestamps = phase0_timestamps + llm_timestamps

        # Phase 3: Spoiler refinement
        if timestamps:
            timestamps = await refine_spoilers(timestamps, request.movie_title, router, rate_limiter)

        # Post-process
        timestamps = _dedup_timestamps(timestamps)
        timestamps = [
            t for t in timestamps
            if t.confidence >= TIMESTAMP_CONFIDENCE_THRESHOLD and t.end >= t.start and t.start >= 0
        ]
        timestamps.sort(key=lambda t: t.start)

        return [
            BackendTimestamp(
                start=t.start, end=t.end, category=t.category,
                description=t.description, spoiler=t.spoiler,
            )
            for t in timestamps
        ]

    except HTTPException:
        raise
    except Exception as e:
        logging.exception("Test pipeline failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.delete("/cache/llm")
async def delete_llm_cache():
    """Clear all LLM call cache."""
    deleted = clear_all_llm_cache()
    return {"deleted": deleted}


@app.delete("/cache/llm/{phase}")
async def delete_llm_phase_cache(phase: str):
    """Clear LLM call cache for a specific phase.

    Valid phases: scene_location, timestamp_extraction, spoiler_detection
    """
    deleted = clear_phase_cache(phase)
    return {"phase": phase, "deleted": deleted}


@app.delete("/cache/pipeline")
async def delete_pipeline_cache():
    """Clear all pipeline result cache."""
    deleted = clear_pipeline_cache()
    return {"deleted": deleted}


@app.delete("/cache/scrapers")
async def delete_scraper_cache():
    """Clear all scraper cache (forces re-scraping on next run)."""
    deleted = 0
    if os.path.isdir(SCRAPER_CACHE_DIR):
        for root, dirs, files in os.walk(SCRAPER_CACHE_DIR):
            for fname in files:
                if fname.endswith(".json"):
                    os.remove(os.path.join(root, fname))
                    deleted += 1
        # Clean up empty directories
        for root, dirs, files in os.walk(SCRAPER_CACHE_DIR, topdown=False):
            for d in dirs:
                try:
                    os.rmdir(os.path.join(root, d))
                except OSError:
                    pass
    return {"deleted": deleted}
