import logging
import os
from typing import List
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, Depends, Header

from .models import PipelineRequest, BackendTimestamp
from .pipeline import run_pipeline, build_clients, build_router, run_phases, _find_subtitle_file
from .srt_parser import parse_srt_file, chunk_subtitles
from .cache import clear_pipeline_cache
from .LLMs.llm_cache import clear_phase_cache, clear_all_llm_cache
from ..scraping.models import Scene, SceneType
from ..scraping.cache import CACHE_DIR as SCRAPER_CACHE_DIR

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Movie Timestamp AI Pipeline", version="1.0.0")

INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY")


async def require_api_key(x_api_key: str = Header(..., alias="X-API-Key")):
    """Dependency that validates the internal API key for protected endpoints."""
    if not INTERNAL_API_KEY:
        raise HTTPException(status_code=500, detail="INTERNAL_API_KEY not configured")
    if x_api_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")
    return x_api_key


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
        logger.exception("Pipeline failed")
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
        logger.info(f"Parsed {len(entries)} entries into {len(chunks)} chunks")

        # Build LLM infra
        clients = build_clients()
        if not clients:
            raise HTTPException(status_code=500, detail="No LLM API keys configured")

        router, rate_limiter = build_router(
            request.movie_title, request.imdb_id, clients,
        )

        # Run shared pipeline phases (Phase 0 → 2 + spoiler + post-process)
        timestamps = await run_phases(
            scenes=scenes,
            chunks=chunks,
            router=router,
            rate_limiter=rate_limiter,
            movie_title=request.movie_title,
        )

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
        logger.exception("Test pipeline failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.delete("/cache/llm", dependencies=[Depends(require_api_key)])
async def delete_llm_cache():
    """Clear all LLM call cache."""
    deleted = clear_all_llm_cache()
    return {"deleted": deleted}


@app.delete("/cache/llm/{phase}", dependencies=[Depends(require_api_key)])
async def delete_llm_phase_cache(phase: str):
    """Clear LLM call cache for a specific phase.

    Valid phases: scene_location, timestamp_extraction, spoiler_detection
    """
    deleted = clear_phase_cache(phase)
    return {"phase": phase, "deleted": deleted}


@app.delete("/cache/pipeline", dependencies=[Depends(require_api_key)])
async def delete_pipeline_cache():
    """Clear all pipeline result cache."""
    deleted = clear_pipeline_cache()
    return {"deleted": deleted}


@app.delete("/cache/scrapers", dependencies=[Depends(require_api_key)])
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
