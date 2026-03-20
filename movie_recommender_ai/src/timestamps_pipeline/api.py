import logging
from typing import Optional
from fastapi import FastAPI, HTTPException

from .models import PipelineRequest, BackendTimestamp
from .pipeline import run_pipeline
from .cache import clear_pipeline_cache
from .LLMs.llm_cache import clear_phase_cache, clear_all_llm_cache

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
