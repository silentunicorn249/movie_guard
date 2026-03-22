import json
import logging
from typing import List, Optional
from pydantic import BaseModel

from ..models import SubtitleChunk, SceneLocation
from ..LLMs.base_client import BaseLLMClient
from ..LLMs.rate_limiter import RateLimiter
from ..LLMs.provider_router import ProviderRouter, TaskType, TASK_MODEL_CHAINS
from ..config import CHUNKS_PER_BATCH, SCENES_PER_BATCH
from ..script_aligner import AlignedAction, get_actions_for_time_range
from ...scraping.models import Scene

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a movie content analysis expert. Your task is to match scene descriptions (from content-warning databases) to subtitle segments.

## How Subtitles Work
Subtitles capture DIALOGUE and [SOUND EFFECTS/ACTION TAGS] only — they do NOT describe visual content. A nude scene may have zero dialogue. A violent scene might only show [GUNSHOT] or have characters screaming.

## Your Reasoning Process (follow these steps for EACH scene)

**Step 1: Identify key signals in the scene description**
- Character names, objects, actions, locations
- Type of content: GORY (violence, blood, weapons) or SEXUAL (nudity, intimacy)

**Step 2: Scan each chunk for matching signals**
- Direct mentions: character names, specific actions, sound effects like [GUNSHOT], [SCREAM], [CRASH]
- Emotional tone: screaming/panic/fear → violence; whispered/moaning/romantic → intimate
- Thematic dialogue: threats, weapons mentions, insults → violent scene nearby; flirting, compliments, bedroom references → intimate scene nearby

**Step 3: Look for dialogue gaps (critical for visual scenes)**
- Many sensitive scenes are PURELY VISUAL with no dialogue
- A gap of 5+ seconds between subtitle entries often means visual action is occurring
- If surrounding dialogue sets up a violent or intimate scene, the gap IS the scene
- Example: Characters argue → [5s gap] → "Oh my god, are you okay?" = violence happened in the gap

**Step 4: Assign confidence using these anchors**
- **0.85-1.0**: Exact match — character name + specific action/sound effect directly matches
- **0.65-0.84**: Strong contextual — right characters + emotional tone + timing align
- **0.40-0.64**: Inferred — dialogue gap near thematic setup, or weak textual clues
- **0.15-0.39**: Very weak — only vague thematic similarity
- **0.0**: No match — nothing in this chunk relates to the scene

## Few-Shot Examples

### Example 1: High confidence (direct sound effect match)
Scene: "[GORY] A character is shot during a robbery"
Chunk 5 contains: "Don't move! Give me the money!" → [GUNSHOT] → "Someone call 911!"
→ **confidence: 0.92** — Direct [GUNSHOT] sound effect + robbery dialogue context

### Example 2: Medium confidence (contextual + dialogue gap)
Scene: "[SEXUAL] Brief nudity during a romantic scene"
Chunk 12 contains: "I've wanted this for so long..." → "You're beautiful" → [8-second gap] → "We should get dressed, someone's coming"
→ **confidence: 0.72** — Romantic dialogue before gap, "get dressed" after gap implies nudity occurred

### Example 3: Low confidence (only vague thematic match)
Scene: "[GORY] A character is stabbed in an alley"
Chunk 3 contains: General dialogue about going to a restaurant, no violence-related content
→ **confidence: 0.0** — No relevant signals whatsoever

### Example 4: Medium confidence (reaction dialogue)
Scene: "[GORY] Graphic car accident"
Chunk 8 contains: "Watch out!" → [TIRES SCREECHING] → [CRASH] → [3-second gap] → "Oh no... there's blood everywhere"
→ **confidence: 0.88** — Sound effects + reaction dialogue confirm the event

## Response Format
Return JSON matching this exact schema:
{
  "matches": [
    {
      "scene_index": 0,
      "matched_chunk_ids": [3, 4],
      "confidence": 0.8,
      "reasoning": "Brief explanation of your reasoning"
    }
  ]
}

## Script Action Annotations
Some chunks may include [SCRIPT ACTION: ...] lines. These come from the movie's screenplay and describe VISUAL action that subtitles cannot capture (e.g. violence, nudity, physical actions). When present:
- Treat [SCRIPT ACTION] as a HIGH-PRIORITY signal — it describes what the camera shows
- If a scene description matches a [SCRIPT ACTION] annotation, this is strong evidence (confidence 0.75+)
- [SCRIPT ACTION] is especially valuable for SEXUAL and purely visual GORY scenes that have no dialogue

## Rules
- scene_index corresponds to the numbered scene in the input
- matched_chunk_ids is a list of chunk IDs where the scene likely occurs (can be multiple for scenes spanning chunks)
- If a scene cannot be located, return it with matched_chunk_ids: [] and confidence: 0.0
- Always return an entry for EVERY scene_index provided
- Think step-by-step before assigning confidence — don't default to 0.0 just because there's no explicit mention"""


class SceneLocationResponse(BaseModel):
    matches: List[SceneLocation]


def _build_user_prompt(
    scenes: List[Scene],
    chunks: List[SubtitleChunk],
    scene_offset: int = 0,
    aligned_actions: Optional[List[AlignedAction]] = None,
) -> str:
    """Build user prompt with clear structure and count headers.

    If aligned_actions are provided, enriches each chunk with [SCRIPT ACTION]
    annotations from the movie's screenplay.
    """
    # Time range header
    if chunks:
        from ..srt_parser import seconds_to_timecode
        time_start = seconds_to_timecode(chunks[0].start_seconds)[:8]  # HH:MM:SS
        time_end = seconds_to_timecode(chunks[-1].end_seconds)[:8]
    else:
        time_start = "00:00:00"
        time_end = "00:00:00"

    parts = [f"SCENES ({len(scenes)} descriptions to locate):"]
    for i, scene in enumerate(scenes):
        idx = scene_offset + i
        parts.append(f"{idx}. [{scene.type.value}] {scene.description} (source: {scene.source})")

    parts.append(f"\nSUBTITLE SEGMENTS ({len(chunks)} chunks, {time_start} - {time_end}):")
    for chunk in chunks:
        from ..srt_parser import seconds_to_timecode
        c_start = seconds_to_timecode(chunk.start_seconds)[:8]
        c_end = seconds_to_timecode(chunk.end_seconds)[:8]
        parts.append(f"\n--- CHUNK {chunk.chunk_id} [{c_start} → {c_end}] ---")
        parts.append(chunk.text_block)

        # Inject screenplay action annotations if available
        if aligned_actions:
            actions_in_range = get_actions_for_time_range(
                aligned_actions, chunk.start_seconds, chunk.end_seconds,
            )
            for action in actions_in_range:
                parts.append(f"[SCRIPT ACTION: {action.text}]")

    parts.append(f"\nMatch each scene ({scene_offset}-{scene_offset + len(scenes) - 1}) to the chunk(s) where it most likely occurs. Use the reasoning process from the system prompt.")
    return "\n".join(parts)


async def locate_scenes(
    scenes: List[Scene],
    chunks: List[SubtitleChunk],
    router: ProviderRouter,
    rate_limiter: RateLimiter,
    aligned_actions: Optional[List[AlignedAction]] = None,
) -> List[SceneLocation]:
    """Phase 1: Match scene descriptions to subtitle chunks.

    Double-loop: iterates scene batches x chunk batches to reduce cognitive
    overload (previously ALL scenes were sent with each chunk batch).

    If aligned_actions are provided (from screenplay alignment), chunk prompts
    are enriched with [SCRIPT ACTION] annotations describing visual content.
    """
    if not scenes or not chunks:
        return []

    # Track best match per scene across all batches
    best: dict[int, SceneLocation] = {}

    # Track providers that fail so we skip them for subsequent batches
    failed_providers: set[str] = set()

    # Double-loop: scene batches × chunk batches
    for scene_start in range(0, len(scenes), SCENES_PER_BATCH):
        scene_batch = scenes[scene_start : scene_start + SCENES_PER_BATCH]
        scene_offset = scene_start

        for chunk_start in range(0, len(chunks), CHUNKS_PER_BATCH):
            chunk_batch = chunks[chunk_start : chunk_start + CHUNKS_PER_BATCH]
            prompt = _build_user_prompt(scene_batch, chunk_batch, scene_offset, aligned_actions)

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
                    break  # Success, move to next chunk batch

                except Exception as e:
                    logger.warning(f"Scene location failed with {provider}:{model}: {e}")
                    failed_providers.add(provider)
                    continue

            if not batch_succeeded:
                logger.warning(
                    f"All providers failed for scene batch {scene_start}-{scene_start + len(scene_batch) - 1}, "
                    f"chunk batch starting at {chunk_start}"
                )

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
