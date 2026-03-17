# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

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
**IMPORTANT: Always use the venv.** Never use global python/pip.
```bash
cd movie_recommender_ai
venv/bin/pip install -r requirements.txt   # Install deps
venv/bin/python -m pytest tests/           # Run all tests
venv/bin/python -m pytest tests/scraping/test_caching.py  # Single test file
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
3. Worker picks up job → runs scrapers (IMDB, KidsInMind, DoesTheDogDie) → stores timestamps in MongoDB
4. Frontend polls/refreshes to show results

### Backend Key Patterns
- **Express 5** with Mongoose ODM, CORS locked to `localhost:5173`
- **Movie.processingStatus** field gates lazy-loading (IDLE → PROCESSING → DONE/ERROR)
- **Proposal voting**: 3-vote threshold auto-merges timestamps. Uses atomic MongoDB sessions to prevent double voting
- **MeiliSearch** provides typo-tolerant search; movies indexed on creation
- **BullMQ + Redis** for async job processing; worker runs as separate process (`npm run worker`)

### Python Scraper Patterns
- **BaseScraper** abstract class: `scrape()` handles caching, `_scrape()` is the abstract method subclasses implement
- **Cache**: MD5-hashed keys, JSON files stored in `.cache/scraping/`
- **Models**: Pydantic — `Scene`, `SceneType` enum, `ScraperResult`
- **Tests** use `pytest-asyncio` and `monkeypatch` with `tmp_path` for cache isolation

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
