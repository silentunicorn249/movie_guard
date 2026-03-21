import json
import logging
from typing import List
from pydantic import BaseModel

from ..models import SubtitleChunk, SceneLocation
from ..LLMs.base_client import BaseLLMClient
from ..LLMs.rate_limiter import RateLimiter
from ..LLMs.provider_router import ProviderRouter, TaskType, TASK_MODEL_CHAINS
from ..config import CHUNKS_PER_BATCH
from ...scraping.models import Scene

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a movie content analysis assistant. Your task is to match scene descriptions to subtitle segments based on contextual clues.

IMPORTANT: Subtitles only capture DIALOGUE and [SOUND EFFECTS/ACTION TAGS], not visual content. A nude scene may have no dialogue. A violent scene might only show [GUNSHOT]. You must reason about:
- Character names mentioned near the event
- Emotional tone of dialogue (screaming, whispering, crying)
- Action descriptions in [BRACKETS]
- Plot context (arguments leading to violence, romantic dialogue leading to intimate scenes)
- Gaps in dialogue (long pauses may indicate non-verbal action scenes)

For each scene description, identify which chunk(s) most likely contain or surround the described event. A scene may span multiple chunks or appear in none of the provided chunks.

Respond with JSON matching this exact schema:
{
  "matches": [
    {
      "scene_index": 0,
      "matched_chunk_ids": [3, 4],
      "confidence": 0.8,
      "reasoning": "Brief explanation of why this chunk matches"
    }
  ]
}

Rules:
- scene_index corresponds to the numbered scene in the input
- matched_chunk_ids is a list of chunk IDs from the subtitle data
- confidence is 0.0 to 1.0
- If a scene cannot be located, return it with matched_chunk_ids: [] and confidence: 0.0
- Always return an entry for EVERY scene_index"""


class SceneLocationResponse(BaseModel):
    matches: List[SceneLocation]


def _build_user_prompt(scenes: List[Scene], chunks: List[SubtitleChunk]) -> str:
    parts = ["SCENE DESCRIPTIONS:"]
    for i, scene in enumerate(scenes):
        parts.append(f"{i}. [{scene.type.value}] {scene.description} (source: {scene.source})")

    parts.append("\nSUBTITLE SEGMENTS:")
    for chunk in chunks:
        parts.append(f"\n--- Chunk {chunk.chunk_id} ---")
        parts.append(chunk.text_block)

    return "\n".join(parts)


async def locate_scenes(
    scenes: List[Scene],
    chunks: List[SubtitleChunk],
    router: ProviderRouter,
    rate_limiter: RateLimiter,
) -> List[SceneLocation]:
    """Phase 1: Match scene descriptions to subtitle chunks.

    Batches chunks (CHUNKS_PER_BATCH at a time) and sends each batch
    with ALL scenes to the LLM. Aggregates results across batches.
    """
    if not scenes or not chunks:
        return []

    # Track best match per scene across all batches
    best: dict[int, SceneLocation] = {}

    # Track providers that fail so we skip them for subsequent batches
    failed_providers: set[str] = set()

    for batch_start in range(0, len(chunks), CHUNKS_PER_BATCH):
        batch_chunks = chunks[batch_start : batch_start + CHUNKS_PER_BATCH]
        prompt = _build_user_prompt(scenes, batch_chunks)

        # Try providers in fallback order for this batch
        chain = TASK_MODEL_CHAINS.get(TaskType.BULK_LOCATION, [])
        batch_succeeded = False

        for provider, model in chain:
            if provider in failed_providers:
                continue
            client = router.clients.get(provider)
            if client is None:
                continue
            if not rate_limiter.has_daily_quota(provider, model, estimated_tokens=4000):
                continue

            client.current_phase = "scene_location"

            try:
                await rate_limiter.acquire(provider, model, estimated_tokens=4000)
                response = await client.generate(
                    prompt=prompt,
                    system_prompt=SYSTEM_PROMPT,
                    model=model,
                    temperature=0.1,
                    json_mode=True,
                )
                rate_limiter.record_usage(
                    provider, model,
                    response.input_tokens + response.output_tokens,
                )

                data = json.loads(response.content)
                matches = [SceneLocation(**m) for m in data.get("matches", [])]

                for match in matches:
                    existing = best.get(match.scene_index)
                    if existing is None or match.confidence > existing.confidence:
                        if existing and existing.matched_chunk_ids:
                            merged_ids = list(set(existing.matched_chunk_ids + match.matched_chunk_ids))
                            match = match.model_copy(update={"matched_chunk_ids": merged_ids})
                        best[match.scene_index] = match

                batch_succeeded = True
                break  # Success, move to next batch

            except Exception as e:
                logger.warning(f"Scene location failed with {provider}:{model}: {e}")
                failed_providers.add(provider)
                continue

        if not batch_succeeded:
            logger.warning(f"All providers failed for batch starting at chunk {batch_start}")

    # Fill in any scenes that were never matched
    for i in range(len(scenes)):
        if i not in best:
            best[i] = SceneLocation(
                scene_index=i,
                matched_chunk_ids=[],
                confidence=0.0,
                reasoning="No match found in any subtitle segment",
            )

    return [best[i] for i in sorted(best.keys())]
