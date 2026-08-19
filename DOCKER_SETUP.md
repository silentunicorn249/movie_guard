# Movie Recommender - Docker Setup

## Prerequisites

- **Docker** (v20.10+)
- **Docker Compose** (v2.0+)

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

## Environment Files

Three `.env` files are required, one per service directory:

### `movie_recommender_backend/.env`

```env
PORT=3000
NODE_ENV=development

# MongoDB
MONGO_HOST=localhost
MONGO_PORT=27017
MONGO_DB_NAME=movie_db
MONGO_USERNAME=root
MONGO_PASSWORD=<your-password>

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=<your-password>

# MeiliSearch
MEILI_HOST=localhost
MEILI_PORT=7700
MEILI_MASTER_KEY=<your-master-key>       # generate: openssl rand -base64 32
MEILI_MAX_INDEXING_MEMORY=256Mb
```

### `movie_recommender_frontend/.env`

```env
VITE_API_BASE_URL=http://localhost:3000
VITE_MEILISEARCH_HOST=http://localhost:7700
VITE_MEILISEARCH_API_KEY=<public-search-key>   # generated after first start (see below)
```

### `movie_recommender_ai/.env`

```env
GOOGLE_API_KEY=<your-key>
GROQ_API_KEY=<your-key>
OPENROUTER_API=<your-key>
SUBDL_KEY=<your-key>
```

## Quick Start (Development)

### 1. Set up environment files

Create the three `.env` files listed above with your credentials.

### 2. Start all services

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build
```

### 3. Generate MeiliSearch public search key

After services are healthy:

```bash
cd movie_recommender_backend
npm run generate-key
```

Copy the output key into `movie_recommender_frontend/.env` as `VITE_MEILISEARCH_API_KEY`, then rebuild the frontend:

```bash
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up -d --build frontend
```

### 4. Access services

| Service | URL |
|---------|-----|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:3000 |
| MeiliSearch | http://localhost:7700 |
| AI Service | http://localhost:8000 |

## Production Setup

Production uses the reverse proxy with TLS termination.

### 1. Provide SSL certificates

Place your certificates in `proxy/certs/`:

```
proxy/certs/fullchain.pem
proxy/certs/privkey.pem
```

### 2. Update frontend env for production

In `movie_recommender_frontend/.env`, update URLs to go through the proxy:

```env
VITE_API_BASE_URL=https://your-domain.com/api
VITE_MEILISEARCH_HOST=https://your-domain.com/search
```

> **Note:** You will need to add a `/search/` location block in `proxy/nginx.conf` to proxy MeiliSearch requests, since it is not currently configured.

### 3. Start with proxy

```bash
docker compose up -d --build
```

The proxy routes:
- `/` → frontend
- `/api/` → backend API
- `/ai/` → AI service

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
