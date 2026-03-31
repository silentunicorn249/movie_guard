# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Rules

- **Save all scripts to `movie_recommender_ai/utils/claude_scripts/`**: When creating Python scripts for debugging, data processing, migration, file manipulation, cache inspection, or ANY one-off operational task, ALWAYS save them as files in `movie_recommender_ai/utils/claude_scripts/` with a descriptive name. NEVER run throwaway inline Python — even short scripts should be saved first, then executed. Add a docstring explaining the script's purpose and usage.
- **Update this file after creating scripts**: After creating a new utility script, append an entry to the "Claude Code Utility Scripts" table at the bottom of this file.
- **Check existing scripts before writing new ones**: Before creating a new utility script, review the "Claude Code Utility Scripts" table below. If an existing script already does what's needed (or is close), reuse or extend it instead of writing a duplicate.
- **Always use uv for Python**: Run all Python commands through `uv run` or `.venv/Scripts/python` (Windows) / `.venv/bin/python` (Linux/Mac). Use `uv add <pkg>` to add dependencies, `uv sync` to install. Never use global python/pip.

- **Commit message format**: Use the pattern `<Scope>: <Action> <description>` where:
  - **Scope** is `AI`, `Backend`, or `Frontend` (based on which folder the changes are in). For changes spanning multiple folders, list them comma-separated (e.g., `Backend, Frontend`).
  - **Action** is `Updated`, `Added`, or `Fixed` — whichever best describes the change.
  - Example: `AI: Added subtitle chunk overlap config`
  - Example: `Backend: Fixed double-vote race condition`
  - Example: `Frontend: Updated movie detail polling logic`
  - Example: `Backend, Frontend: Added proposal voting endpoint and UI`

## Project Overview

Full-stack movie content-warning timestamp app. Users browse movies, view/propose timestamps marking sensitive scenes (sex, violence, gore, profanity), and vote on community proposals. AI lazy-loads timestamps on first movie access via async job queue.

## Monorepo Structure

- **movie_recommender_frontend/** — React 19 + TypeScript + Vite SPA
- **movie_recommender_backend/** — Node.js + Express 5 + TypeScript API
- **movie_recommender_ai/** — Python scraping & AI analysis module

## Commands

### Backend (movie_recommender_backend/)
```bash
npm run dev                  # Dev server with ts-node-dev (port 3000)
npm run build                # TypeScript → dist/
npm run worker               # Start BullMQ worker for async AI jobs
npm run test:scraper         # Run scene scraper tests
npm run test:scraper:imdb    # Test IMDB scraper only
npm run test:scraper:kids    # Test KidsInMind scraper only
npm run test:scraper:dtdd    # Test DoesTheDogDie scraper only
npm run test:subtitles       # Test subtitle downloader
npm run db:sync-search       # Sync MongoDB → MeiliSearch index
npm run generate-key         # Generate MeiliSearch public search key
npm run reset                # Drop and reset database
```

### Frontend (movie_recommender_frontend/)
```bash
npm run dev      # Vite dev server (port 5173)
npm run build    # TypeScript check + Vite production build
npm run lint     # ESLint
```

### Python AI (movie_recommender_ai/)
**IMPORTANT: Always use uv.** Never use global python/pip.
```bash
cd movie_recommender_ai
uv sync                                    # Install all deps (reads pyproject.toml + uv.lock)
uv add <package>                           # Add a new dependency
uv run pytest tests/                       # Run all tests
uv run pytest tests/scraping/test_caching.py  # Single test file
```

### Docker (full stack)
```bash
docker-compose up -d                       # Start all services
docker-compose up -d --build frontend      # Rebuild frontend only
```

## Architecture

### Data Flow
1. User visits movie detail page → backend checks if timestamps exist
2. If no timestamps and `processingStatus === IDLE` → enqueues BullMQ job on `movie-timestamp-processing` queue
3. Worker picks up job → calls Python AI pipeline:
   - Scrapes scenes from IMDb, KidsInMind, DoesTheDogDie, CommonSenseMedia
   - Fetches CleanStream pre-timestamped segments + IMSDB screenplay (concurrently)
   - Downloads SRT subtitles (SDH preferred), chunks into 5-min windows with 2-min overlap
   - Runs 4-phase LLM pipeline (regex → scene location → timestamp extraction → spoiler refinement)
   - Merges LLM timestamps with CleanStream pre-validated timestamps
   - Stores final timestamps in MongoDB
4. Frontend polls/refreshes to show results

### Backend Key Patterns
- **Express 5** with Mongoose ODM, CORS locked to `localhost:5173`
- **Movie.processingStatus** field gates lazy-loading (IDLE → PROCESSING → DONE/ERROR)
- **Proposal voting**: 3-vote threshold auto-merges timestamps. Uses atomic MongoDB sessions to prevent double voting
- **MeiliSearch** provides typo-tolerant search; movies indexed on creation
- **BullMQ + Redis** for async job processing; worker runs as separate process (`npm run worker`)

### Python Scraper Patterns
- **BaseScraper** abstract class: `scrape()` handles caching, `_scrape()` is the abstract method subclasses implement
- **Scene Scrapers** (all run concurrently): IMDb Parental Guide, KidsInMind, DoesTheDogDie, CommonSenseMedia
- **Side Data Sources** (not BaseScraper subclasses):
  - **CleanStream** — Returns `CleanStreamSegment` with pre-validated `start_ms`/`end_ms` timestamps (0.90 confidence, bypass LLM phases)
  - **Screenplay** — Fetches from IMSDB, parsed into dialogue/action blocks, used for subtitle alignment in Phase 1
- **Cache**: Two-level JSON cache in `.cache/scraping/{movie-slug}_{imdb_id}/`:
  - Per-scraper: `{source_name}.json` (e.g. `imdb.json`, `cleanstream.json`)
  - Aggregated: `_result.json` (deduplicated scenes from all scrapers)
  - Empty results are **not** cached (failed scrapes get retried)
- **Models**: Pydantic — `Scene`, `SceneType` enum (`GORY`, `SEXUAL`), `ScraperResult`, `CleanStreamSegment`
- **Tests** use `pytest-asyncio` and `monkeypatch` with `tmp_path` for cache isolation

### LLM Timestamp Pipeline (`src/timestamps_pipeline/`)

The pipeline converts scraped scene descriptions into precise timestamp ranges by matching them against SRT subtitle files using LLMs.

**Entry point:** `pipeline.py → run_pipeline()` (called from FastAPI `api.py`)

#### Pipeline Flow

```
run_pipeline() entry point
        │
        ▼
  ┌─ CACHE CHECK ─────────────────────────────────────┐
  │ Pipeline cache hit? → return cached PipelineResult │
  └────────────────────────────────────────────────────┘
        │ (miss)
        ▼
  ┌─ CONCURRENT DATA LOADING ─────────────────────────┐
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
  Extracts timestamps embedded in descriptions
  e.g. "nudity at 1:23:45" → direct timestamp (0.95 conf)
  Buffers: 5s lead, 30s trailing (generous for point-in-time)
        │
        ▼ (remaining scenes only)
  Phase 1: Scene Location (scene_locator.py) [LLM]
  Matches scene descriptions to subtitle chunks
  Double-loop batching: 8 scenes × 5 chunks per LLM call
  Screenplay enrichment: injects [SCRIPT ACTION] into chunks
        │
        ▼ (scenes with confidence ≥ 0.3)
  Phase 2: Timestamp Extraction (timestamp_extractor.py) [LLM]
  Reads matched chunks to extract precise start/end seconds
  Buffers: 5s lead, 10s trailing
        │
        ▼
  Spoiler Refinement (timestamp_extractor.py) [LLM]
  Classifies each timestamp description as spoiler or safe
        │
        ▼
  MERGE: CleanStream (0.90) + Phase0 (0.95) + LLM (varies)
        │
        ▼
  Post-processing: dedup (80%+ overlap), filter by confidence
  threshold (0.2), sort by start time → cache & return
```

#### Key Config (`config.py`)

| Constant | Value | Purpose |
|----------|-------|---------|
| `CHUNK_WINDOW_MINUTES` | 5 | SRT subtitle window per chunk |
| `CHUNK_OVERLAP_MINUTES` | 2 | 40% overlap prevents boundary loss |
| `CHUNKS_PER_BATCH` | 5 | Chunks sent per Phase 1 LLM call |
| `SCENES_PER_BATCH` | 8 | Scenes sent per Phase 1 LLM call (reduces cognitive overload) |
| `SCENE_CONFIDENCE_THRESHOLD` | 0.3 | Min Phase 1 confidence to proceed to Phase 2 |
| `TIMESTAMP_CONFIDENCE_THRESHOLD` | 0.2 | Min final confidence to keep timestamp |
| `PHASE0_LEAD_BUFFER_SECONDS` | 5.0 | Lead buffer for regex-extracted timestamps |
| `PHASE0_TRAILING_BUFFER_SECONDS` | 30.0 | Trailing buffer for regex-extracted timestamps (generous for point-in-time) |
| `DEDUP_OVERLAP_THRESHOLD` | 0.8 | Merge timestamps if 80%+ overlap |
| `SCENE_DEDUP_THRESHOLD` | 0.8 | Word overlap ratio to consider scenes duplicate |

#### LLM Infrastructure (`LLMs/`)

- **`BaseLLMClient`** — Abstract client with caching. Providers: `GroqClient`, `GoogleClient`, `OpenRouterClient`
- **`ProviderRouter`** — Selects best available model per task type with ordered fallback chains:
  - `BULK_LOCATION` (Phase 1): gemini-2.5-flash-lite → llama-4-scout → llama-3.1-8b → openrouter llama-3.3-70b
  - `PRECISE_EXTRACTION` (Phase 2): llama-3.3-70b-versatile → gemini-2.5-flash → llama-4-scout → openrouter llama-3.3-70b
  - `SPOILER_DETECTION`: llama-3.1-8b → qwen3-32b → gemini-2.5-flash-lite
- **Fallback behavior**: Try each (provider, model) in order; skip if provider not configured or daily quota exhausted; track failed providers per phase to avoid retrying
- **`RateLimiter`** — Token-bucket per-minute & per-day enforcement with async blocking on quota exhaustion. Limits defined in `config.py:RATE_LIMITS` as `(RPM, RPD, input_tokens/day, output_tokens/day)` per provider/model pair
- **`llm_cache.py`** — MD5-keyed JSON file cache in `.cache/llm_calls/{movie-slug}_{imdb_id}/{phase}/`, organized by movie and phase for selective clearing

#### Caching Architecture (3 layers)

| Layer | Location | Scope | Granularity |
|-------|----------|-------|-------------|
| **Pipeline** | `.cache/pipeline/{movie}.json` | Full `PipelineResult` | Per movie (checked first) |
| **LLM** | `.cache/llm_calls/{movie}/{phase}/{md5}.json` | Individual LLM responses | Per call, organized by phase |
| **Scraper** | `.cache/scraping/{movie}/` | Scene data | Per-scraper (`{source}.json`) + aggregated (`_result.json`) |

- Pipeline cache stores the final merged result — if hit, no scrapers or LLM calls run
- LLM cache keys on `MD5(provider + model + system_prompt + prompt)` — changing prompts auto-invalidates
- Empty scraper results are **not** cached so failed scrapes get retried
- All cache layers can be cleared independently via API endpoints

#### Phase 1 Prompting Strategy

The scene locator uses chain-of-thought reasoning with confidence calibration:
1. Identify key signals in each scene (character names, actions, objects)
2. Scan chunks for those signals in dialogue or [ACTION] tags
3. Check for dialogue gaps (visual-only scenes happen in silence)
4. Assign calibrated confidence (0.85+ exact match, 0.65-0.84 contextual, 0.40-0.64 inferred, <0.40 unlikely)

Includes 4 few-shot examples covering high/medium/low-confidence matches and reaction-based inference. Has dedicated guidance for visual-only scenes (violence/intimate content often has no dialogue).

#### Testing Strategy

Tests live in `tests/timestamps_pipeline/`. Key pattern: **phase isolation testing** — each phase is unit-tested by injecting crafted inputs from the prior phase, not by mocking cache internals.

- `test_phase_isolation.py` — Phase 0/1/2/spoiler isolation + cache bypass tests
- `test_scene_locator.py` — Batching logic, prompt construction, provider fallback
- `test_timestamp_parser.py` — Regex extraction patterns and edge cases
- `test_pipeline.py` — Full pipeline integration with mocked LLM/scraper
- `test_llm_cache.py` — Cache roundtrip, phase clearing, key isolation

#### API Endpoints (`api.py`)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/generate-timestamps` | POST | Full pipeline (scrapers + LLM) |
| `/test-pipeline` | POST | LLM phases only with manual scenes (bypass scrapers) |
| `/cache/llm` | DELETE | Clear all LLM response cache |
| `/cache/llm/{phase}` | DELETE | Clear cache for one phase (`scene_location`, `timestamp_extraction`, `spoiler_detection`) |
| `/cache/pipeline` | DELETE | Clear pipeline result cache |
| `/cache/scrapers` | DELETE | Clear scraper cache |

#### Known Limitations

- **SEXUAL scenes underperform**: Most intimate/nudity content is purely visual with no subtitle footprint. DoesTheDogDie scraper also returns low-quality data (forum comments, UI artifacts) tagged as SEXUAL scenes.
- **Visual-only scenes**: Any scene without dialogue (action sequences, visual nudity) can only be inferred from surrounding context — confidence is inherently lower.

### Frontend Patterns
- React Router v6 with Layout outlet pattern
- React Hook Form for movie/timestamp forms
- MeiliSearch client-side search with public API key
- Axios for backend API calls

## Infrastructure
- **MongoDB**: Primary data store (port 27017)
- **Redis**: BullMQ job queue backend (port 6379)
- **MeiliSearch**: Search engine (port 7700), requires generated public key for frontend
- All services orchestrated via root `docker-compose.yml`

## Environment Variables
- Backend `.env`: `MONGO_HOST`, `MONGO_PORT`, `MONGO_DB_NAME`, `REDIS_HOST`, `REDIS_PORT`, `MEILISEARCH_HOST`, `MEILISEARCH_API_KEY`, `PORT`
- Frontend `.env`: `VITE_MEILISEARCH_API_KEY`, `VITE_MEILISEARCH_HOST`
- Python `.env`: `GOOGLE_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API`

## Claude Code Utility Scripts

All one-off scripts created by Claude Code live in `movie_recommender_ai/utils/claude_scripts/`. Before creating a new script, check this table — reuse or extend existing scripts when possible.

| Script | Purpose | Usage | Tags |
|--------|---------|-------|------|
| `migrate_flat_cache.py` | Migrate flat `.cache/` files to nested `{movie}/{phase}/` structure | `venv/bin/python utils/claude_scripts/migrate_flat_cache.py [--dry-run]` | cache, migration |
| `run_pipeline_test.py` | Run full timestamp pipeline on a movie and display results with source breakdown | `venv/bin/python utils/claude_scripts/run_pipeline_test.py [--title TITLE] [--imdb IMDB_ID]` | pipeline, debug |

### Tags Reference

Use these tags when documenting new scripts so future sessions can quickly find relevant existing tools:

- **cache** — Cache inspection, migration, cleanup
- **migration** — Data/schema migrations
- **db** — MongoDB queries, data fixes, integrity checks
- **debug** — Debugging helpers, log parsers, state inspectors
- **scraper** — Scraper output inspection, test data generation
- **llm** — LLM response analysis, prompt testing, token counting
- **data** — Data export, import, transformation
- **pipeline** — Pipeline debugging, intermediate result inspection