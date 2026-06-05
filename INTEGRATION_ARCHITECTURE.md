# Backend ↔ AI Integration: Complete Architecture Documentation

> **Status:** Fully implemented and operational
> **Last Updated:** 2026-04-01
> **Audience:** Developers, LLM agents implementing features, DevOps engineers

---

## Table of Contents

1. [System Architecture Overview](#1-system-architecture-overview)
2. [Request Lifecycle (End-to-End Flow)](#2-request-lifecycle-end-to-end-flow)
3. [HTTP Contract: Worker → AI Service](#3-http-contract-worker--ai-service)
4. [Data Models & Type Contracts](#4-data-models--type-contracts)
5. [Backend Integration Layer](#5-backend-integration-layer)
6. [AI Pipeline Architecture](#6-ai-pipeline-architecture)
7. [Error Handling Architecture](#7-error-handling-architecture)
8. [Docker Orchestration](#8-docker-orchestration)
9. [Environment Variables Reference](#9-environment-variables-reference)
10. [Scalability Considerations](#10-scalability-considerations)
11. [Development & Debugging](#11-development--debugging)
12. [File Reference](#12-file-reference)

---

## 1. System Architecture Overview

### 1.1 Service Topology

```
┌─────────────────────────────────────────────────────────────────────────┐
│                     Docker Network: movie_network (bridge)              │
│                                                                         │
│  ┌──────────────┐    ┌──────────────┐    ┌───────────────────────────┐  │
│  │   Frontend    │    │  Backend API │    │   AI Service (FastAPI)    │  │
│  │  React + Vite │───▶│   Express 5  │    │   Uvicorn :8000           │  │
│  │  nginx :80    │    │   :3000      │    │                           │  │
│  │  (ext :5173)  │    │              │    │  POST /generate-timestamps│  │
│  └──────┬────────┘    └──────┬───────┘    │  GET  /health             │  │
│         │                    │            │  POST /test-pipeline       │  │
│         │                    │            │  DELETE /cache/*           │  │
│         │               ┌────▼────┐      └─────────────▲──────────────┘  │
│         │               │  Redis  │                    │                  │
│         │               │  :6379  │              HTTP POST               │
│         │               │ (BullMQ)│             (2-5 min)               │
│         │               └────┬────┘                    │                  │
│         │                    │                         │                  │
│         │               ┌────▼─────────┐               │                  │
│         │               │    Worker    │───────────────┘                  │
│         │               │  (BullMQ)   │                                  │
│         │               │  No port    │                                  │
│         │               └────┬────────┘                                  │
│         │                    │                                            │
│         │  ┌─────────┐ ┌────▼─────┐  ┌─────────────┐                   │
│         └─▶│MeiliSrch│ │ MongoDB  │  │  AI Cache   │                   │
│            │  :7700   │ │  :27017  │  │ (volume)    │                   │
│            └──────────┘ └──────────┘  └─────────────┘                   │
└─────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Component Responsibilities

| Component | Process | Responsibility | Knows About |
|-----------|---------|----------------|-------------|
| **Frontend** | `nginx` serving React SPA | Display timestamps, poll for processing status | Backend API only |
| **Backend API** | `node dist/index.js` (:3000) | REST API, enqueue jobs, serve movie data, CRUD | MongoDB, Redis/BullMQ, MeiliSearch |
| **Worker** | `node dist/services/worker.js` | Orchestrate: dequeue job → call AI → store results | MongoDB, Redis, AI HTTP API |
| **AI Service** | `uvicorn` FastAPI (:8000) | Scrape scenes + LLM pipeline → return timestamps | External APIs (LLM providers, scrapers) |
| **MongoDB** | `mongod` (:27017) | Primary data store (movies, timestamps, proposals) | — |
| **Redis** | `redis-server` (:6379) | BullMQ job queue backend | — |
| **MeiliSearch** | `meilisearch` (:7700) | Typo-tolerant movie search | — |

### 1.3 Key Architecture Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Inter-service communication** | HTTP REST (Worker → AI) | AI stays a pure stateless HTTP service. Language-agnostic. Horizontally scalable. No subprocess spawning. |
| **Job orchestration** | BullMQ (Redis-backed) | Native retries, exponential backoff, progress tracking, job persistence. Worker runs as separate process. |
| **Category system** | Unified enums (`GORE`, `SEX`) | AI and backend share identical category strings. No mapping layer needed. |
| **Processing trigger** | Lazy-load on first movie access | No upfront batch processing. Timestamps generated on-demand when user visits movie detail page. |
| **Frontend updates** | Simple polling (5s interval) | Sufficient for 2-5 minute processing time. No WebSocket complexity. |

---

## 2. Request Lifecycle (End-to-End Flow)

### 2.1 Happy Path

```
Step 1: User visits /movies/:id
  Frontend → GET /api/movies/:id → Backend API (movies.controller.ts)

Step 2: Backend checks lazy-load conditions:
  IF timestamps.length === 0
     AND processingStatus === "IDLE"
     AND movie.imdbId exists
  THEN:
    a. Set processingStatus → "QUEUED" (save to MongoDB)
    b. Enqueue BullMQ job: { movieId, movieTitle, imdbId }
    c. Return: { processingStatus: "QUEUED", timestamps: [],
                 message: "Timestamps are currently being generated by AI." }

Step 3: Frontend starts polling GET /api/movies/:id every 5 seconds

Step 4: Worker picks up job from Redis queue:
    a. Update processingStatus → "PROCESSING" (progress: 10%)
    b. HTTP POST http://ai:8000/generate-timestamps
       Body: { "movie_title": "The Matrix", "imdb_id": "tt0133093" }
    c. AI Service runs (2-5 minutes):
       - Scrapes scenes from 4 sources (concurrent)
       - Fetches CleanStream pre-timestamped segments (concurrent)
       - Fetches screenplay from IMSDB (concurrent)
       - Downloads & chunks SRT subtitles
       - Phase 0: Regex timestamp extraction
       - Phase 1: LLM scene location (match scenes to subtitle chunks)
       - Phase 2: LLM timestamp extraction (precise start/end seconds)
       - Spoiler refinement (LLM classifies descriptions)
       - Merge + dedup + filter → return timestamps
    d. Worker receives timestamp array (progress: 90%)
    e. $push timestamps to movie.timestamps in MongoDB
    f. Set processingStatus → "COMPLETED" (progress: 100%)

Step 5: Frontend poll detects "COMPLETED" → renders timestamp list, stops polling
```

### 2.2 Error Paths

```
Path A: Missing imdbId
  Worker detects !imdbId → throws UnrecoverableError
  → processingStatus = "FAILED" (no retries)
  → Frontend shows error + "Retry" button

Path B: AI returns 4xx (validation error)
  Worker classifies as non-retryable → throws UnrecoverableError
  → processingStatus = "FAILED" (no retries)

Path C: AI returns 5xx or network timeout
  Worker classifies as retryable → re-throws error
  → BullMQ retries (attempt 2 after 30s, attempt 3 after 60s)
  → If all 3 attempts fail: processingStatus = "FAILED"
  → During retries: processingStatus stays "PROCESSING"

Path D: AI service unreachable (container down)
  Same as Path C (network error → retryable)
```

### 2.3 Frontend Polling State Machine

| `processingStatus` | Frontend Display | Polling | User Action |
|--------------------|------------------|---------|-------------|
| `IDLE` (no imdbId) | Normal page, empty timestamps section | None | — |
| `IDLE` (has imdbId) | Brief flash before auto-enqueue | None | — |
| `QUEUED` | "Analyzing movie content..." spinner | Every 5s | Wait |
| `PROCESSING` | "Extracting timestamps..." spinner | Every 5s | Wait |
| `COMPLETED` | Rendered timestamp list with category badges | Stop | Browse timestamps |
| `FAILED` | Error message | Stop | "Retry" button → re-enqueue |

---

## 3. HTTP Contract: Worker → AI Service

### 3.1 POST /generate-timestamps

**Purpose:** Run the full scraping + LLM pipeline for a movie.

**Request:**
```http
POST /generate-timestamps HTTP/1.1
Host: ai:8000
Content-Type: application/json

{
  "movie_title": "The Matrix",
  "imdb_id": "tt0133093"
}
```

**Validation Rules:**
- `imdb_id`: Must match regex `^tt\d{7,10}$` (e.g., `tt0133093`)
- `movie_title`: Non-empty after trimming, max 200 chars, matches `^[\w\s\-\':,.!?&()/]+$`

**Response (200 OK):**
```json
[
  {
    "start": 1234.5,
    "end": 1267.0,
    "category": "GORE",
    "description": "Neo fights Agent Smith in the subway",
    "spoiler": false
  },
  {
    "start": 3400.0,
    "end": 3450.5,
    "category": "SEX",
    "description": "Brief intimate scene",
    "spoiler": false
  }
]
```

**Response Fields:**

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| `start` | `float` | >= 0 | Start time in seconds from movie beginning |
| `end` | `float` | >= `start` | End time in seconds |
| `category` | `string` | `"GORE"` or `"SEX"` | Content warning category |
| `description` | `string` | Non-empty | Human-readable scene description |
| `spoiler` | `boolean` | — | Whether description contains plot spoilers |

**Error Responses:**

| Status | Body | Cause |
|--------|------|-------|
| `422` | `{"detail": [{"msg": "...", "type": "value_error"}]}` | Invalid imdb_id format or movie_title |
| `500` | `{"detail": "Pipeline failed: <reason>"}` | Subtitle not found, no LLM keys, internal error |

### 3.2 GET /health

**Purpose:** Verify AI service is running.

**Response (200):** `{"status": "ok"}`

**Usage:** Called by `checkAIHealth()` in aiService.ts with 5s timeout. Used for diagnostics only — does not gate job processing.

### 3.3 POST /test-pipeline

**Purpose:** Debug endpoint — bypass scrapers, inject manual scenes.

**Request:**
```json
{
  "movie_title": "The Matrix",
  "imdb_id": "tt0133093",
  "scenes": [
    { "description": "Violent fight scene", "type": "GORE", "source": "manual" }
  ]
}
```

**Response:** Same format as `/generate-timestamps`.

### 3.4 Cache Management Endpoints

| Method | Path | Response | Purpose |
|--------|------|----------|---------|
| `DELETE` | `/cache/llm` | `{"deleted": <count>}` | Clear all LLM response cache |
| `DELETE` | `/cache/llm/{phase}` | `{"phase": "<phase>", "deleted": <count>}` | Clear cache for one phase (`scene_location`, `timestamp_extraction`, `spoiler_detection`) |
| `DELETE` | `/cache/pipeline` | `{"deleted": <count>}` | Clear full pipeline result cache |
| `DELETE` | `/cache/scrapers` | `{"deleted": <count>}` | Clear scraper cache (forces re-scraping) |

---

## 4. Data Models & Type Contracts

### 4.1 Unified Category System

**One enum shared across all components — no mapping needed:**

| Value | Meaning | AI generates? | Manual input? |
|-------|---------|---------------|---------------|
| `GORE` | Blood, violence, graphic injury | Yes | Yes |
| `SEX` | Nudity, intimacy, sexual content | Yes | Yes |
| `VIOLENCE` | Fight scenes, weapons (non-graphic) | Not yet | Yes |
| `PROFANITY` | Strong language | Not yet | Yes |

**Python (AI):**
```python
class SceneType(str, Enum):
    GORE = "GORE"
    SEX = "SEX"
```

**TypeScript (Backend):**
```typescript
const TIMESTAMP_CATEGORIES = ['SEX', 'VIOLENCE', 'GORE', 'PROFANITY'] as const;
```

### 4.2 Movie Schema (MongoDB via Mongoose)

```typescript
interface IMovie {
  title: string;              // required, unique, trimmed
  imdbId?: string;            // optional, unique (sparse), regex: /^tt\d{7,10}$/
  director: string;           // required
  releaseDate: Date;          // required
  genres: string[];           // required, default []
  rating: number;             // 0-10, default 0
  isAvailable: boolean;       // default true
  timestamps: ITimestamp[];   // default []
  processingStatus: 'IDLE' | 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';  // default 'IDLE'
}

interface ITimestamp {
  start: number;              // seconds
  end: number;                // seconds, must be > start
  category: string;           // one of TIMESTAMP_CATEGORIES
  description: string;
  spoiler: boolean;
}
```

### 4.3 BullMQ Job Data

```typescript
interface JobData {
  movieId: string;     // MongoDB ObjectId as string
  movieTitle: string;  // Movie title for AI request
  imdbId: string;      // IMDb identifier (e.g., "tt0133093")
}
```

### 4.4 AI Pipeline Internal Models (Python/Pydantic)

| Model | Purpose | Key Fields |
|-------|---------|------------|
| `PipelineRequest` | API input | `movie_title`, `imdb_id` (validated) |
| `PipelineResult` | Full pipeline output | `timestamps: List[ExtractedTimestamp]`, `errors: List[str]`, `metadata: Optional[dict]` |
| `ExtractedTimestamp` | Single timestamp | `start`, `end`, `category: SceneType`, `description`, `spoiler`, `confidence` (0.0-1.0) |
| `BackendTimestamp` | Response to backend | `start`, `end`, `category: SceneType`, `description`, `spoiler` (no confidence — internal only) |
| `Scene` | Scraped scene | `description`, `type: SceneType`, `source` |
| `SubtitleChunk` | Windowed subtitles | `chunk_id`, `start_seconds`, `end_seconds`, `entries`, `text_block` |
| `SceneLocation` | Phase 1 output | `scene_index`, `matched_chunk_ids`, `confidence`, `reasoning` |
| `CleanStreamSegment` | Pre-timestamped | `start_ms`, `end_ms`, `category`, `description` |

---

## 5. Backend Integration Layer

### 5.1 AI Service Client (`aiService.ts`)

**Location:** `movie_recommender_backend/src/services/aiService.ts`

**Configuration:**
```typescript
const AI_SERVICE_URL = process.env.AI_SERVICE_URL || "http://ai:8000";
const AI_TIMEOUT_MS = parseInt(process.env.AI_TIMEOUT_MS || "600000"); // 10 minutes
```

**Axios Client Setup:**
```typescript
const aiClient = axios.create({
  baseURL: AI_SERVICE_URL,
  timeout: AI_TIMEOUT_MS,
  headers: { "Content-Type": "application/json" },
});
```

**Functions:**

| Function | Signature | Purpose |
|----------|-----------|---------|
| `generateTimestamps` | `(movieTitle: string, imdbId: string) → Promise<ITimestamp[]>` | POST to AI, map response to ITimestamp[] |
| `checkAIHealth` | `() → Promise<boolean>` | GET /health with 5s timeout |
| `isRetryableError` | `(error: unknown) → boolean` | Classify errors for retry logic |
| `extractErrorMessage` | `(error: unknown) → string` | Extract human-readable error message |

**Error Classification Logic:**
```
Non-Axios error     → retryable (assume network issue)
No response object  → retryable (timeout/connection refused)
4xx status          → NOT retryable (validation/client error)
5xx status          → retryable (server error)
```

**Response Mapping (no conversion needed after category unification):**
```typescript
// AI returns: { start, end, category, description, spoiler }
// Backend expects: { start, end, category, description, spoiler }
// Direct 1:1 mapping — categories match exactly
```

### 5.2 Queue Configuration (`queue.ts`)

**Location:** `movie_recommender_backend/src/services/queue.ts`

```typescript
const QUEUE_NAME = "movie-timestamp-processing";

const AI_JOB_OPTIONS = {
  attempts: 3,
  backoff: { type: "exponential", delay: 30_000 },  // 30s → 60s → 120s
  removeOnComplete: { count: 100 },  // keep last 100 completed jobs
  removeOnFail: { count: 200 },      // keep last 200 failed jobs
};
```

### 5.3 Worker (`worker.ts`)

**Location:** `movie_recommender_backend/src/services/worker.ts`

**Startup:**
1. Validates required env vars (`MONGO_HOST`, `MONGO_PORT`, `MONGO_DB_NAME`, `REDIS_HOST`, `REDIS_PORT`) — exits process with code 1 if missing
2. Connects to MongoDB
3. Creates BullMQ Worker listening on `"movie-timestamp-processing"` queue

**Job Processing Flow:**
```
1. Extract { movieId, movieTitle, imdbId } from job.data
2. Guard: if !imdbId → throw UnrecoverableError, set FAILED
3. Set processingStatus → "PROCESSING", report progress 10%
4. Call generateTimestamps(movieTitle, imdbId) — waits up to 10 min
5. Report progress 90%
6. $push timestamps to movie.timestamps, set processingStatus → "COMPLETED"
7. Report progress 100%
```

**Error Handling:**
```
catch (error):
  isLastAttempt = (job.attemptsMade + 1 >= maxAttempts)

  if (isLastAttempt OR !isRetryableError(error)):
    Set processingStatus → "FAILED"

  if (!isRetryableError(error)):
    throw UnrecoverableError  // BullMQ stops retrying
  else:
    throw error  // BullMQ retries with backoff
```

**Progress Reporting:**
```typescript
job.updateProgress({ stage: "CALLING_AI", percent: 10 });
job.updateProgress({ stage: "STORING_RESULTS", percent: 90 });
job.updateProgress({ stage: "DONE", percent: 100 });
```

**Graceful Shutdown:** Listens for SIGINT → closes worker → disconnects MongoDB → exits 0.

### 5.4 Controller Integration (`movies.controller.ts`)

**Location:** `movie_recommender_backend/src/controllers/movies.controller.ts`

**Lazy-load trigger in `getMovieById()`:**
```typescript
if (movie.timestamps.length === 0
    && movie.processingStatus === "IDLE"
    && movie.imdbId) {
  movie.processingStatus = "QUEUED";
  await movie.save();
  await aiQueue.add("generate-timestamps", {
    movieId: movie._id.toString(),
    movieTitle: movie.title,
    imdbId: movie.imdbId,
  }, AI_JOB_OPTIONS);
}
```

**Timestamp overlap detection (manual additions):**
- Validates `end > start`
- Checks existing timestamps for same-category time overlap
- Returns 409 on conflict
- Atomic variant (`addTimestamp2`) uses `findOneAndUpdate` with guard clause for race-condition safety

---

## 6. AI Pipeline Architecture

### 6.1 Pipeline Flow

```
run_pipeline() entry point
        │
        ▼
  ┌─ CACHE CHECK ─────────────────────────────────────┐
  │ Pipeline cache hit? → return cached PipelineResult │
  └────────────────────────────────────────────────────┘
        │ (miss)
        ▼
  ┌─ CONCURRENT DATA LOADING (asyncio.gather) ────────┐
  │ get_subtitles()          → scenes from 4 scrapers  │
  │ fetch_cleanstream()      → pre-timestamped segments │
  │ fetch_screenplay()       → dialogue/action blocks   │
  └────────────────────────────────────────────────────┘
        │
        ▼
  Load & chunk SRT subtitles (5-min windows, 2-min overlap)
  Align screenplay to subtitles (fuzzy dialogue matching)
        │
        ▼
  Phase 0: Regex Extraction (timestamp_parser.py)
  e.g. "nudity at 1:23:45" → direct timestamp (0.95 conf)
  Buffers: 5s lead, 30s trailing
        │
        ▼ (remaining scenes only)
  Phase 1: Scene Location (scene_locator.py) [LLM]
  8 scenes x 5 chunks per LLM call
  Screenplay enrichment: [SCRIPT ACTION] in chunks
        │
        ▼ (scenes with confidence >= 0.3)
  Phase 2: Timestamp Extraction (timestamp_extractor.py) [LLM]
  Precise start/end seconds. Buffers: 5s lead, 10s trail
        │
        ▼
  Spoiler Refinement (timestamp_extractor.py) [LLM]
  Classifies each description as spoiler or safe
        │
        ▼
  MERGE: CleanStream (0.90) + Phase0 (0.95) + LLM (varies)
        │
        ▼
  Post-process: dedup (80%+ overlap), filter (conf >= 0.2),
  sort by start time → cache & return
```

### 6.2 Scene Scrapers (Concurrent)

| Scraper | Source | Data Quality | Category Coverage |
|---------|--------|-------------|-------------------|
| **IMDb Parental Guide** | imdb.com | High (curated) | GORE, SEX |
| **KidsInMind** | kidsinmind.com | High (professional) | GORE, SEX |
| **DoesTheDogDie** | doesthedogdie.com | Medium (community) | GORE, SEX |
| **CommonSenseMedia** | commonsensemedia.org | Medium (editorial) | GORE, SEX |
| **CleanStream** | cleanstream API | High (pre-validated timestamps) | GORE, SEX |
| **Screenplay (IMSDB)** | imsdb.com | Supplementary (action blocks) | — |

### 6.3 LLM Provider Routing

| Task Type | Priority Chain |
|-----------|---------------|
| `BULK_LOCATION` (Phase 1) | gemini-2.5-flash-lite → llama-4-scout → llama-3.1-8b → openrouter llama-3.3-70b |
| `PRECISE_EXTRACTION` (Phase 2) | llama-3.3-70b-versatile → gemini-2.5-flash → llama-4-scout → openrouter llama-3.3-70b |
| `SPOILER_DETECTION` | llama-3.1-8b → qwen3-32b → gemini-2.5-flash-lite |

**Fallback behavior:** Try each (provider, model) in order. Skip if provider not configured or daily quota exhausted. Track failed providers per phase to avoid retrying.

### 6.4 Configuration Constants

| Constant | Value | Purpose |
|----------|-------|---------|
| `CHUNK_WINDOW_MINUTES` | 5 | Subtitle window per chunk |
| `CHUNK_OVERLAP_MINUTES` | 2 | 40% overlap prevents boundary loss |
| `CHUNKS_PER_BATCH` | 5 | Chunks per Phase 1 LLM call |
| `SCENES_PER_BATCH` | 8 | Scenes per Phase 1 LLM call |
| `SCENE_CONFIDENCE_THRESHOLD` | 0.3 | Min Phase 1 confidence to proceed to Phase 2 |
| `TIMESTAMP_CONFIDENCE_THRESHOLD` | 0.2 | Min final confidence to keep timestamp |
| `PHASE0_LEAD_BUFFER_SECONDS` | 5.0 | Regex timestamp lead buffer |
| `PHASE0_TRAILING_BUFFER_SECONDS` | 30.0 | Regex timestamp trailing buffer |
| `DEDUP_OVERLAP_THRESHOLD` | 0.8 | Merge if 80%+ time overlap |
| `SCENE_DEDUP_THRESHOLD` | 0.8 | Word overlap for scene dedup |

### 6.5 Three-Layer Caching

| Layer | Location | Scope | Invalidation |
|-------|----------|-------|-------------|
| **Pipeline** | `.cache/pipeline/{movie}.json` | Full PipelineResult | `DELETE /cache/pipeline` |
| **LLM** | `.cache/llm_calls/{movie}/{phase}/{md5}.json` | Individual LLM call | `DELETE /cache/llm[/{phase}]` or change prompt (auto-invalidates via MD5) |
| **Scraper** | `.cache/scraping/{movie-slug}_{imdb_id}/` | Per-scraper + aggregated | `DELETE /cache/scrapers` |

**Cache behavior:**
- Pipeline cache stores final merged result — if hit, no scrapers or LLM calls run
- LLM cache keys on `MD5(provider + model + system_prompt + prompt)` — changing prompts auto-invalidates
- Empty scraper results are **not** cached so failed scrapes get retried
- All cache layers can be cleared independently via API endpoints
- Cache persists across container restarts via Docker named volume (`ai_cache:/app/.cache`)

### 6.6 Rate Limiting

Per-provider, per-model token-bucket rate limiter with async blocking:

| Provider/Model | RPM | RPD | Input Tokens/Day | Output Tokens/Day |
|----------------|-----|-----|-------------------|-------------------|
| groq/llama-3.3-70b-versatile | 30 | 1,000 | 12,000 | 100,000 |
| groq/llama-3.1-8b-instant | 30 | 14,400 | 6,000 | 500,000 |
| groq/llama-4-scout | 30 | 1,000 | 30,000 | 500,000 |
| groq/qwen3-32b | 60 | 1,000 | 6,000 | 500,000 |
| google/gemini-2.5-flash-lite | 10 | 20 | 250,000 | — |
| google/gemini-2.5-flash | 5 | 20 | 250,000 | — |
| openrouter/llama-3.3-70b-instruct:free | 20 | 50 | — | — |
| openrouter/qwen3-coder-480b:free | 20 | 50 | — | — |

---

## 7. Error Handling Architecture

### 7.1 Error Classification Matrix

| Error | Source | HTTP Status | Retryable? | BullMQ Action | Final Status |
|-------|--------|-------------|-----------|----------------|-------------|
| Missing `imdbId` | Worker guard | N/A | No | `UnrecoverableError` | FAILED |
| Invalid imdb_id format | AI Pydantic validation | 422 | No | `UnrecoverableError` | FAILED |
| No subtitle file found | AI pipeline | 500 | Yes | Retry up to 3x | FAILED after 3 |
| LLM rate limit exhausted | AI pipeline | 500 | Yes | Retry up to 3x | FAILED after 3 |
| AI service unreachable | Network | N/A (no response) | Yes | Retry up to 3x | FAILED after 3 |
| HTTP timeout (10 min) | Axios | N/A (timeout) | Yes | Retry up to 3x | FAILED after 3 |
| Empty subtitle file | AI pipeline | 500 | Yes | Retry up to 3x | FAILED after 3 |
| No LLM API keys configured | AI startup | 500 | No | `UnrecoverableError` | FAILED |

### 7.2 Retry Strategy

```
Attempt 1: Immediate execution
Attempt 2: After 30 seconds (exponential backoff base)
Attempt 3: After 60 seconds (30s x 2)
(If attempt 3 fails: job marked as permanently failed)
```

**Status during retries:** `processingStatus` stays `"PROCESSING"` — only set to `"FAILED"` on final attempt or non-retryable error.

### 7.3 Error Message Extraction

The worker extracts error messages using `extractErrorMessage()`:
1. Axios error with response body → extracts `response.data.detail` (FastAPI format)
2. Axios error without response → uses `error.message` (e.g., "timeout of 600000ms exceeded")
3. Standard Error → uses `error.message`
4. Unknown type → `String(error)` fallback

---

## 8. Docker Orchestration

### 8.1 Compose Structure

**Root `docker-compose.yml`** includes three sub-compose files:
```yaml
include:
  - path: ./movie_recommender_backend/docker-compose.yml
    env_file: ./movie_recommender_backend/.env
  - path: ./movie_recommender_frontend/docker-compose.yml
    env_file: ./movie_recommender_frontend/.env
  - path: ./movie_recommender_ai/docker-compose.yml
    env_file: ./movie_recommender_ai/.env
```

### 8.2 Service Details

| Service | Container | Image/Build | Port (ext:int) | Restart | Depends On |
|---------|-----------|-------------|-----------------|---------|------------|
| `mongo` | movie_mongo | `mongo:latest` | `${MONGO_PORT}:27017` | — | — |
| `redis` | movie_redis | `base-redis` | `${REDIS_PORT}:6379` | — | — |
| `meilisearch` | movie_search | `getmeili/meilisearch:latest` | `${MEILI_PORT}:7700` | — | — |
| `api` | movie_api | Built from backend/ | `${PORT}:${PORT}` | `always` | mongo, redis, meilisearch |
| `worker` | movie_worker | Built from backend/ | None (no port) | `always` | mongo, redis, meilisearch |
| `frontend` | movie_frontend | Built from frontend/ | `${FRONTEND_PORT:-5173}:80` | `unless-stopped` | — |
| `ai` | movie_ai | Built from ai/ | `${AI_PORT:-8000}:8000` | `unless-stopped` | — |

### 8.3 Network Communication Map

```
worker → ai:8000            HTTP POST /generate-timestamps
worker → mongo:27017         MongoDB read/write (movie status, timestamps)
worker → redis:6379          BullMQ job dequeue
api    → mongo:27017         MongoDB CRUD
api    → redis:6379          BullMQ job enqueue
api    → meilisearch:7700    Search indexing
frontend → api:${PORT}       REST API calls (via VITE_API_BASE_URL)
frontend → meilisearch:7700  Client-side search (via VITE_MEILISEARCH_HOST)
```

All services communicate via the shared `movie_network` Docker bridge network using container DNS names.

### 8.4 Persistent Volumes

| Volume | Mount Path | Service | Purpose |
|--------|-----------|---------|---------|
| `mongo_data` | `/data/db` | mongo | MongoDB data persistence |
| `meili_data` | `/meili_data` | meilisearch | Search index persistence |
| `ai_cache` | `/app/.cache` | ai | LLM + scraper + pipeline cache |

### 8.5 Startup Commands

| Service | Command | Description |
|---------|---------|-------------|
| `api` | `npm start` → `node dist/index.js` | Express API server on configured PORT |
| `worker` | `node dist/services/worker.js` | BullMQ worker (no npm, direct Node) |
| `ai` | `uvicorn src.timestamps_pipeline.api:app --host 0.0.0.0 --port 8000` | FastAPI via Uvicorn |
| `frontend` | nginx serves `/usr/share/nginx/html` | Static SPA with SPA routing |

### 8.6 Health Checks

Only the frontend has a Docker-level health check:
```yaml
healthcheck:
  test: ["CMD", "wget", "--no-verbose", "--spider", "http://localhost/"]
  interval: 30s
  timeout: 3s
  retries: 3
```

The AI service has an application-level health endpoint (`GET /health`) used by `aiService.ts` for diagnostics.

---

## 9. Environment Variables Reference

### 9.1 Required (fail-fast with Docker `:?` syntax)

| Variable | Service(s) | Example | Purpose |
|----------|-----------|---------|---------|
| `MONGO_PORT` | api, worker, mongo | `27017` | MongoDB port |
| `MONGO_DB_NAME` | api, worker | `movie_guard` | Database name |
| `REDIS_PORT` | api, worker, redis | `6379` | Redis port |
| `MEILI_PORT` | api, worker, meilisearch | `7700` | MeiliSearch port |
| `MEILI_MASTER_KEY` | api, worker, meilisearch | `your-master-key` | MeiliSearch admin key |
| `PORT` | api | `3000` | Backend API port |

### 9.2 Optional (with defaults)

| Variable | Default | Service | Purpose |
|----------|---------|---------|---------|
| `AI_SERVICE_URL` | `http://ai:8000` | worker | AI service endpoint |
| `AI_TIMEOUT_MS` | `600000` | worker | AI request timeout (10 min) |
| `AI_PORT` | `8000` | ai | External port mapping |
| `FRONTEND_PORT` | `5173` | frontend | External port mapping |
| `MEILI_MAX_INDEXING_MEMORY` | `256Mb` | meilisearch | Indexing memory limit |
| `LLM_CACHE_ENABLED` | `true` | ai | Toggle LLM response caching |

### 9.3 LLM API Keys (at least one required for AI to function)

| Variable | Provider | Models |
|----------|----------|--------|
| `GOOGLE_API_KEY` | Google GenAI | gemini-2.5-flash, gemini-2.5-flash-lite, gemini-2.0-flash, gemini-2.0-flash-lite |
| `GROQ_API_KEY` | Groq | llama-3.3-70b, llama-3.1-8b, llama-4-scout, qwen3-32b |
| `OPENROUTER_API` | OpenRouter | llama-3.3-70b-instruct:free, qwen3-coder-480b:free |

### 9.4 Frontend Build-Time Variables

| Variable | Example | Purpose |
|----------|---------|---------|
| `VITE_API_BASE_URL` | `http://localhost:3000/api` | Backend API URL (baked into build) |
| `VITE_MEILISEARCH_HOST` | `http://localhost:7700` | MeiliSearch URL (baked into build) |
| `VITE_MEILISEARCH_API_KEY` | `generated-public-key` | MeiliSearch public search key |

---

## 10. Scalability Considerations

### 10.1 Current Design (Single Worker)
- One BullMQ worker process handles all jobs sequentially
- AI service handles one pipeline at a time (CPU/memory intensive due to Playwright browser + LLM calls)
- Suitable for low-to-medium traffic (< 100 movies/day)

### 10.2 Horizontal Scaling Path

**Multiple Workers:**
- BullMQ natively supports concurrent workers on the same queue
- Add `concurrency` option to worker constructor, or deploy multiple worker containers
- No code changes needed — Redis serializes job delivery

**Multiple AI Instances:**
- AI service is stateless (cache on shared volume or external store)
- Load balance with Docker replicas (`deploy.replicas`) or Kubernetes
- Each instance needs its own Playwright browser pool

**Distributed Rate Limiting:**
- Current `RateLimiter` is in-process (Python memory)
- For multi-instance AI, move rate limiting to Redis (distributed token bucket)
- Alternative: assign different providers to different instances

### 10.3 Bottlenecks
- **LLM API rate limits:** Per-provider daily quotas (especially free tiers)
- **Subtitle download:** Network I/O, depends on external subtitle sources
- **Scraper execution:** Playwright browser instances (memory-heavy)
- **Pipeline duration:** 2-5 minutes per movie is inherent to the multi-phase LLM approach

---

## 11. Development & Debugging

### 11.1 Local Development (without Docker)

```bash
# Terminal 1: Infrastructure services
docker-compose up -d mongo redis meilisearch

# Terminal 2: Backend API
cd movie_recommender_backend && npm run dev

# Terminal 3: BullMQ Worker
cd movie_recommender_backend && npm run worker

# Terminal 4: AI Service
cd movie_recommender_ai && uv run uvicorn src.timestamps_pipeline.api:app --host 0.0.0.0 --port 8000

# Terminal 5: Frontend
cd movie_recommender_frontend && npm run dev
```

**Note:** When running locally, set `AI_SERVICE_URL=http://localhost:8000` in the backend `.env` (default `http://ai:8000` uses Docker DNS).

### 11.2 Testing the Integration

```bash
# 1. Health check AI service
curl http://localhost:8000/health

# 2. Test AI pipeline directly (bypass backend)
curl -X POST http://localhost:8000/generate-timestamps \
  -H "Content-Type: application/json" \
  -d '{"movie_title": "The Matrix", "imdb_id": "tt0133093"}'

# 3. Test via backend (full flow)
curl -X POST http://localhost:3000/api/movies \
  -H "Content-Type: application/json" \
  -d '{"title": "The Matrix", "imdbId": "tt0133093", "director": "Wachowskis", "releaseDate": "1999-03-31", "genres": ["Sci-Fi"]}'

curl http://localhost:3000/api/movies/<movieId>  # Triggers lazy-load

# 4. Monitor worker logs
docker logs -f movie_worker

# 5. Clear caches for re-processing
curl -X DELETE http://localhost:8000/cache/pipeline
curl -X DELETE http://localhost:8000/cache/llm
curl -X DELETE http://localhost:8000/cache/scrapers
```

### 11.3 Debugging Guide

| Issue | Check File | What to Look For |
|-------|-----------|-----------------|
| Job not enqueuing | `movies.controller.ts` | Lazy-load conditions: status must be IDLE, imdbId must exist, timestamps must be empty |
| Worker not processing | `worker.ts` | Env var validation (process exits if missing), MongoDB connection failure, queue name mismatch |
| AI call failing | `aiService.ts` | `AI_SERVICE_URL` value, timeout setting, error classification logic |
| Pipeline returning empty | `pipeline.py` | Cache hit returning stale data, subtitle file not found, no scenes from scrapers, no LLM API keys |
| Wrong categories | `models.py` (scraping) | SceneType enum values must be `GORE`/`SEX` (not `GORY`/`SEXUAL`) |
| Timestamps not appearing in DB | `worker.ts` | Check `$push` operation, verify processingStatus updated to COMPLETED |
| Retry not working | `worker.ts` | Verify errors are re-thrown (not swallowed), check `isRetryableError` classification |

### 11.4 Useful Docker Commands

```bash
# Full stack up
docker-compose up -d

# Rebuild specific service
docker-compose up -d --build ai
docker-compose up -d --build worker

# View worker logs (follow)
docker logs -f movie_worker

# View AI service logs (follow)
docker logs -f movie_ai

# Check Redis queue state (BullMQ)
docker exec -it movie_redis redis-cli
> KEYS bull:movie-timestamp-processing:*

# Check MongoDB for movie status
docker exec -it movie_mongo mongosh movie_guard
> db.movies.findOne({ title: "The Matrix" }, { processingStatus: 1, timestamps: 1 })
```

---

## 12. File Reference

### Integration-Specific Files

| File | Purpose |
|------|---------|
| `movie_recommender_backend/src/services/aiService.ts` | HTTP client for AI service + error classification |
| `movie_recommender_backend/src/services/worker.ts` | BullMQ job processor — orchestrates AI calls and DB updates |
| `movie_recommender_backend/src/services/queue.ts` | Queue definition + job options (retry, backoff) |
| `movie_recommender_backend/src/controllers/movies.controller.ts` | Lazy-load trigger (enqueues jobs on first movie access) |
| `movie_recommender_backend/src/schemas/Movie.ts` | Movie schema with `imdbId`, `processingStatus`, `timestamps` |
| `movie_recommender_ai/src/timestamps_pipeline/api.py` | FastAPI endpoints (generate-timestamps, health, cache mgmt) |
| `movie_recommender_ai/src/timestamps_pipeline/pipeline.py` | Pipeline entry point (`run_pipeline`) |
| `movie_recommender_ai/src/timestamps_pipeline/models.py` | Pydantic models (PipelineRequest/Result, BackendTimestamp) |
| `movie_recommender_ai/src/scraping/models.py` | SceneType enum, Scene, validation functions |
| `movie_recommender_ai/src/timestamps_pipeline/config.py` | All configuration constants, API keys, rate limits |
| `docker-compose.yml` (root) | Orchestrates all services via includes |
| `movie_recommender_backend/docker-compose.yml` | Backend services: mongo, redis, meilisearch, api, worker |
| `movie_recommender_ai/docker-compose.yml` | AI service: FastAPI on port 8000 |
| `movie_recommender_frontend/docker-compose.yml` | Frontend: nginx serving React SPA |

### AI Pipeline Files (for reference)

| File | Purpose |
|------|---------|
| `src/timestamps_pipeline/agents/scene_locator.py` | Phase 1: LLM scene-to-chunk matching |
| `src/timestamps_pipeline/agents/timestamp_extractor.py` | Phase 2: LLM precise timestamp extraction + spoiler refinement |
| `src/timestamps_pipeline/agents/timestamp_parser.py` | Phase 0: Regex-based timestamp extraction |
| `src/timestamps_pipeline/LLMs/base_client.py` | Abstract LLM client with caching |
| `src/timestamps_pipeline/LLMs/provider_router.py` | Provider selection + fallback chains |
| `src/timestamps_pipeline/LLMs/rate_limiter.py` | Token-bucket rate limiting |
| `src/timestamps_pipeline/llm_cache.py` | MD5-keyed JSON file cache for LLM responses |
| `src/scraping/scene_scraper/` | Individual scraper implementations (imdb, kids_in_mind, etc.) |
