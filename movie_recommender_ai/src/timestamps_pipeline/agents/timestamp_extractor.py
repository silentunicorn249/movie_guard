import json
import logging
from typing import List
from pydantic import BaseModel

from ..models import SubtitleChunk, SceneLocation, ExtractedTimestamp
from ..LLMs.base_client import BaseLLMClient
from ..LLMs.rate_limiter import RateLimiter
from ..LLMs.provider_router import ProviderRouter, TaskType, TASK_MODEL_CHAINS
from ..config import SCENE_CONFIDENCE_THRESHOLD
from ...scraping.models import Scene

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM_PROMPT = """You are a precise movie timestamp extractor. Given a scene description from a content warning database and the relevant subtitle segments, determine the exact start and end times for the described event.

RULES:
1. Start time: The moment the sensitive content BEGINS (first relevant dialogue, sound effect, or contextual indicator)
2. End time: The moment the sensitive content ENDS (return to normal dialogue, scene change)
3. When dialogue gaps exist (>10 seconds between cues), the visual action likely occurs in that gap
4. Add a 5-second buffer BEFORE the start (viewers need warning lead-time)
5. Add a 10-second buffer AFTER the last relevant cue (visual action often continues after last related dialogue)
6. Category must be exactly one of: SEXUAL, GORY

Category definitions:
- SEXUAL: nudity, intimate scenes, sexual content
- GORY: blood, violence, fights, dismemberment, graphic injury, combat, weapons

Description guidelines:
- Write a neutral, objective, non-graphic description
- Do NOT reveal plot twists or character deaths unless unavoidable (mark spoiler=true if so)
- Format: "[Action] happens" e.g., "Characters engage in a physical altercation"

Respond with JSON:
{
  "timestamps": [
    {
      "start": 120.5,
      "end": 145.0,
      "category": "GORY",
      "description": "Characters engage in a physical altercation involving firearms",
      "spoiler": false,
      "confidence": 0.85
    }
  ]
}

If the scene cannot be located in these subtitles, return {"timestamps": []}."""


SPOILER_SYSTEM_PROMPT = """You classify movie content warning descriptions as spoilers or non-spoilers.

A description is a SPOILER if it reveals:
- Character deaths
- Major plot twists
- Identity reveals
- Ending events

A description is NOT a spoiler if it's generic (e.g., "A fight scene occurs", "Brief nudity").

Respond with JSON:
{
  "results": [
    {"index": 0, "spoiler": false},
    {"index": 1, "spoiler": true}
  ]
}"""


class TimestampResponse(BaseModel):
    timestamps: List[ExtractedTimestamp]


def _build_extraction_prompt(scene: Scene, chunks: List[SubtitleChunk]) -> str:
    parts = [
        f'SCENE DESCRIPTION (from {scene.source}):',
        f'"{scene.description}"',
        f"Original type: {scene.type.value}",
        "",
    ]

    start_time = min(c.start_seconds for c in chunks)
    end_time = max(c.end_seconds for c in chunks)
    parts.append(f"SUBTITLE DATA ({start_time:.0f}s to {end_time:.0f}s):")

    for chunk in chunks:
        parts.append(chunk.text_block)

    parts.append("\nExtract precise timestamps for the described scene.")
    return "\n".join(parts)


async def extract_timestamps(
    scenes: List[Scene],
    locations: List[SceneLocation],
    all_chunks: List[SubtitleChunk],
    router: ProviderRouter,
    rate_limiter: RateLimiter,
) -> List[ExtractedTimestamp]:
    """Phase 2: Extract precise timestamps for located scenes."""
    if not scenes or not locations:
        return []

    chunk_map = {c.chunk_id: c for c in all_chunks}
    all_timestamps: List[ExtractedTimestamp] = []

    # Track providers that fail so we skip them for subsequent scenes
    failed_providers: set[str] = set()

    for scene, location in zip(scenes, locations):
        if location.confidence < SCENE_CONFIDENCE_THRESHOLD and not location.matched_chunk_ids:
            logger.info(
                f"Skipping scene {location.scene_index} (confidence {location.confidence:.2f})"
            )
            continue

        # Get the relevant chunks for this scene
        matched_chunks = [chunk_map[cid] for cid in location.matched_chunk_ids if cid in chunk_map]
        if not matched_chunks:
            continue

        matched_chunks.sort(key=lambda c: c.start_seconds)
        prompt = _build_extraction_prompt(scene, matched_chunks)

        # Try providers in fallback order
        chain = TASK_MODEL_CHAINS.get(TaskType.PRECISE_EXTRACTION, [])
        scene_succeeded = False

        for provider, model in chain:
            if provider in failed_providers:
                continue
            client = router.clients.get(provider)
            if client is None:
                continue
            if not rate_limiter.has_daily_quota(provider, model, estimated_tokens=3000):
                continue

            client.current_phase = "timestamp_extraction"

            try:
                await rate_limiter.acquire(provider, model, estimated_tokens=3000)
                response = await client.generate(
                    prompt=prompt,
                    system_prompt=EXTRACTION_SYSTEM_PROMPT,
                    model=model,
                    temperature=0.1,
                    json_mode=True,
                )
                rate_limiter.record_usage(
                    provider, model,
                    response.input_tokens + response.output_tokens,
                )

                data = json.loads(response.content)
                for t_data in data.get("timestamps", []):
                    try:
                        ts = ExtractedTimestamp(**t_data)
                        all_timestamps.append(ts)
                    except Exception as e:
                        logger.warning(f"Invalid timestamp data: {e}")

                scene_succeeded = True
                break  # Success, move to next scene

            except Exception as e:
                logger.warning(f"Timestamp extraction failed with {provider}:{model} for scene {location.scene_index}: {e}")
                failed_providers.add(provider)
                continue

        if not scene_succeeded:
            logger.warning(f"All providers failed for scene {location.scene_index}")

    return all_timestamps


async def refine_spoilers(
    timestamps: List[ExtractedTimestamp],
    movie_title: str,
    router: ProviderRouter,
    rate_limiter: RateLimiter,
) -> List[ExtractedTimestamp]:
    """Post-processing: refine spoiler classification in a single batched call."""
    if not timestamps:
        return timestamps

    descriptions = [
        f'{i}. [{t.category.value}] {t.description}'
        for i, t in enumerate(timestamps)
    ]
    prompt = (
        f'Movie: "{movie_title}"\n\n'
        f"Descriptions:\n" + "\n".join(descriptions)
    )

    # Try providers in fallback order
    chain = TASK_MODEL_CHAINS.get(TaskType.SPOILER_DETECTION, [])

    for provider, model in chain:
        client = router.clients.get(provider)
        if client is None:
            continue
        if not rate_limiter.has_daily_quota(provider, model, estimated_tokens=1000):
            continue

        client.current_phase = "spoiler_detection"

        try:
            await rate_limiter.acquire(provider, model, estimated_tokens=1000)
            response = await client.generate(
                prompt=prompt,
                system_prompt=SPOILER_SYSTEM_PROMPT,
                model=model,
                temperature=0.1,
                json_mode=True,
            )
            rate_limiter.record_usage(
                provider, model,
                response.input_tokens + response.output_tokens,
            )

            data = json.loads(response.content)
            results = {r["index"]: r["spoiler"] for r in data.get("results", [])}

            updated = []
            for i, ts in enumerate(timestamps):
                if i in results:
                    ts = ts.model_copy(update={"spoiler": results[i]})
                updated.append(ts)
            return updated

        except Exception as e:
            logger.warning(f"Spoiler refinement failed with {provider}:{model}: {e}")
            continue

    logger.warning("All providers failed for spoiler refinement, returning originals")
    return timestamps
