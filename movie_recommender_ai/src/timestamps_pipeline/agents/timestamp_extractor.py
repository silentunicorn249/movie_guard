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

EXTRACTION_SYSTEM_PROMPT = """You are a precise movie timestamp extractor. Given a scene description from a content warning database and the relevant subtitle segments, determine the exact start and end times (in SECONDS as float numbers) for the described event.

## Timestamp Extraction Process

**Step 1: Find the start boundary**
- Identify the FIRST relevant cue: dialogue about the event, sound effect, or emotional shift
- The start is when a viewer should be warned — typically the first dialogue line leading into the scene
- Subtract 5 seconds as a lead-time buffer for viewers

**Step 2: Find the end boundary**
- Identify the LAST relevant cue: return to normal dialogue, topic change, or scene transition
- Look for dialogue that reacts to the event being over ("Are you okay?", "It's over", etc.)
- Add 10 seconds after the last cue — visual action typically continues past the last subtitle

**Step 3: Handle dialogue gaps**
- If there's a gap of 5+ seconds between subtitles, visual action is likely occurring
- The gap IS part of the scene — include it in your timestamp range
- Don't end the timestamp at the start of a gap; end it after the gap closes

## Categories (use exactly one)
- SEXUAL: nudity, intimate scenes, sexual content
- GORY: blood, violence, fights, dismemberment, graphic injury, combat, weapons

## Description Guidelines
- Write neutral, objective, non-graphic descriptions
- Do NOT reveal plot twists or character deaths unless unavoidable (mark spoiler=true if so)
- Format: "[Action] happens" e.g., "Characters engage in a physical altercation"

## Few-Shot Examples

### Example 1: Violence with sound effects
Subtitle data (120s-180s):
  00:02:05 "Get down!"
  00:02:08 [GUNSHOT]
  00:02:09 [SCREAMING]
  00:02:18 "Is everyone okay?"
  00:02:22 "Call an ambulance!"

Scene: "A character is shot during a confrontation"
Result:
- start: 120.0 (00:02:05 minus 5s buffer = 120s)
- end: 152.0 (00:02:22 = 142s plus 10s buffer)
- category: GORY, confidence: 0.90

### Example 2: Intimate scene with dialogue gap
Subtitle data (1800s-1860s):
  00:30:05 "I've been waiting for this moment..."
  00:30:12 "Come here"
  [18-SECOND GAP — visual content occurs here]
  00:30:35 "We should get some sleep"

Scene: "Brief nudity during romantic scene"
Result:
- start: 1800.0 (00:30:05 minus 5s buffer = 1800s)
- end: 1845.0 (00:30:35 = 1835s plus 10s buffer)
- category: SEXUAL, confidence: 0.80

## Response Format
All times must be in SECONDS (float), not timecodes.

{
  "timestamps": [
    {
      "start": 120.0,
      "end": 152.0,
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
