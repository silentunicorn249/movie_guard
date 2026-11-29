# Movie Recommender - Docker Setup

## Prerequisites

- **Docker** (v20.10+)
- **Docker Compose** (v2.20+) with the `include` feature
- **Node.js** 20.19+ for the smoke-test script

## Architecture

### Services

| Service | Container | Internal Port | Dev Host Port |
|---------|-----------|---------------|---------------|
| MongoDB | movie_mongo | 27017 | 27017 |
| Redis | movie_redis | 6379 | 6379 |
| MeiliSearch | movie_search | 7700 | 7700 |
| Backend API | movie_api | 3000 | 3000 |
| BullMQ Worker | movie_worker | — | — |
| AI Service | movie_ai | 8000 | 8000 |
| Frontend (nginx) | movie_frontend | 80 | 5173 |
| Reverse Proxy | movie_proxy | 80/443 | 80/443 |

All services communicate via the `movie_network` bridge network.

### Compose Files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | **Production** — includes reverse proxy with TLS |
| `docker-compose.dev.yml` | **Development** — no proxy, services only |
| `docker-compose.dev.ports.yml` | **Development** — exposes all ports to host (merged on top of dev.yml) |
| `movie_recommender_backend/docker-compose.yml` | Backend services (mongo, redis, meilisearch, api, worker) |
| `movie_recommender_frontend/docker-compose.yml` | Frontend service |
| `movie_recommender_ai/docker-compose.yml` | AI pipeline service |
| `proxy/docker-compose.yml` | Nginx reverse proxy (production only) |

## Environment files

Copy the three checked-in templates to service-local `.env` files. Run the commands in this guide from the repository root.

```bash
cp movie_recommender_backend/.env.example movie_recommender_backend/.env
cp movie_recommender_frontend/.env.example movie_recommender_frontend/.env
cp movie_recommender_ai/.env.example movie_recommender_ai/.env
```

The backend template contains credentials for local development. Use your own MongoDB, Redis, and MeiliSearch credentials for production. Use URI-safe MongoDB credentials for the current backend connection configuration. The frontend calls the backend for search and needs only `VITE_API_BASE_URL`. For tools that connect directly to MeiliSearch, the optional key-generation command is `npm --prefix movie_recommender_backend run generate-key` after installing the backend dependencies.

AI provider and subtitle keys can be blank for the demo. Configure provider keys in the AI `.env` to run live analysis. Set `TMDB_API_KEY` in the backend `.env` to enable poster lookups.

## Development quick start

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up --build --wait
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec -T api node dist/src/scripts/seed-demo.js
node scripts/smoke-test.mjs
```

The seed inserts one fictional movie with a sample warning and indexes it for search. The smoke test checks the API and AI health endpoints, finds the movie through search, fetches its warning, and checks that the frontend serves the movie's route. You can also open the frontend and search for **Movie Guard Demo**.

| Service | URL |
|---------|-----|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:3000 |
| MeiliSearch | http://localhost:7700 |
| AI Service | http://localhost:8000 |

## Production setup

1. Put your TLS certificate at `proxy/certs/fullchain.pem` and its private key at `proxy/certs/privkey.pem`.
2. Set `VITE_API_BASE_URL=/api` in the frontend `.env` and replace the example backend credentials.
3. Start the stack with `docker compose up -d --build`.

The reverse proxy serves the frontend at `/` and the API at `/api/`. The frontend sends searches to `/api/movies/search`. The existing AI proxy route is `/ai/`.

## Management Commands (Development)

### Start / Stop

```bash
# Start all services
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build

# Stop all services (data preserved)
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml down

# Stop and delete all data (volumes removed)
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml down -v
```

### Logs

```bash
# All services
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f

# Single service
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f api
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f frontend
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f ai
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f mongo
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f meilisearch
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs -f worker
```

### Status

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml ps
```

### Rebuild

```bash
# Rebuild all
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build

# Rebuild a single service
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build api
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build frontend
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build ai
```

### Shell Access

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec api sh
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec frontend sh
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec ai sh
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec mongo mongosh
```

## Data Persistence

Data persists in Docker volumes:

| Volume | Contents |
|--------|----------|
| `mongo_data` | MongoDB database |
| `redis_data` | Redis AOF persistence |
| `meili_data` | MeiliSearch indexes |
| `ai_cache` | AI pipeline caches (LLM, scraper, pipeline) |

### Backup MongoDB

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec mongo mongodump --out /tmp/backup
docker cp movie_mongo:/tmp/backup ./mongo_backup
```

## Management Commands (Production)

```bash
# Start (requires SSL certs in proxy/certs/)
docker compose up -d --build

# Stop
docker compose down

# Logs
docker compose logs -f

# Status
docker compose ps
```

## Troubleshooting

### Services won't start

```bash
# Validate compose config (catches missing env vars)
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml config

# Check logs for a specific service
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs api
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs worker
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs ai
```

### Port already in use

```bash
lsof -i :3000   # API
lsof -i :5173   # Frontend
lsof -i :27017  # MongoDB
lsof -i :7700   # MeiliSearch
lsof -i :8000   # AI
```

### Frontend can't reach API

1. Verify API is running: `curl http://localhost:3000/health`
2. Check `VITE_API_BASE_URL` in `movie_recommender_frontend/.env` matches the exposed port
3. Check CORS — backend defaults to `http://localhost:5173`

### MeiliSearch issues

```bash
curl http://localhost:7700/health
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs meilisearch
```

### AI service issues

```bash
curl http://localhost:8000/health
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml logs ai
```
