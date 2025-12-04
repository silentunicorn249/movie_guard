# 🎬 Movie Recommender - Docker Setup

This guide explains how to run the Movie Recommender application using Docker and Docker Compose.

## 📋 Prerequisites

- **Docker** (v20.10 or later)
- **Docker Compose** (v2.0 or later)

To verify installation:
```bash
docker --version
docker-compose --version
```

## 🚀 Quick Start

### 1. Configure Environment Variables

Copy the example environment file and configure it:

```bash
cd /Users/mark.bassemthirdwayv.com/Desktop/projects/movie_recommender
cp .env.example .env
```

Edit `.env` and update the following **critical** security settings:

```env
# IMPORTANT: Change these for production!
MONGO_ROOT_PASSWORD=your_secure_mongodb_password
REDIS_PASSWORD=your_secure_redis_password
MEILI_MASTER_KEY=your_secure_meilisearch_master_key

# Generate MeiliSearch key with:
# openssl rand -base64 32
```

### 2. Generate MeiliSearch Public Search Key

After starting the services (see step 3), you'll need to generate a public search-only API key for the frontend:

```bash
# Start services first
docker-compose up -d

# Generate public search key (run from backend directory)
cd movie_recommender_backend
npm run generate-search-key

# Copy the generated key to .env as VITE_MEILISEARCH_API_KEY
# Then rebuild frontend:
docker-compose up -d --build frontend
```

### 3. Start All Services

```bash
# Build and start all containers
docker-compose up -d

# View logs
docker-compose logs -f

# View logs for specific service
docker-compose logs -f frontend
docker-compose logs -f api
```

### 4. Access the Application

- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:3000
- **MeiliSearch**: http://localhost:7700

## 🛠️ Management Commands

### View Running Containers
```bash
docker-compose ps
```

### Stop All Services
```bash
docker-compose down
```

### Stop and Remove All Data (⚠️ Destructive)
```bash
docker-compose down -v
```

### Rebuild Services
```bash
# Rebuild all
docker-compose up -d --build

# Rebuild specific service
docker-compose up -d --build frontend
docker-compose up -d --build api
```

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f api
docker-compose logs -f frontend
docker-compose logs -f mongo
```

### Execute Commands in Containers
```bash
# Access backend shell
docker-compose exec api sh

# Access frontend shell
docker-compose exec frontend sh

# Access MongoDB shell
docker-compose exec mongo mongosh
```

## 🏗️ Architecture

The application consists of the following services:

### Backend Services
- **mongo** - MongoDB database (port 27017)
- **redis** - Redis queue (port 6379)
- **meilisearch** - MeiliSearch engine (port 7700)
- **api** - Node.js/Express API server (port 3000)
- **worker** - Background job processor

### Frontend Service
- **frontend** - React app served by nginx (port 5173→80)

All services communicate via the `movie_network` bridge network.

## 🔒 Security Features

### Docker Security Hardening

✅ **Non-root users**: All containers run as non-root users
✅ **Multi-stage builds**: Minimal production images
✅ **No secrets in images**: Secrets passed via environment variables
✅ **Health checks**: Automatic container health monitoring
✅ **Resource limits**: Prevent resource exhaustion
✅ **Security headers**: nginx configured with security headers
✅ **Read-only filesystems**: Where applicable

### Network Security
- Services isolated in private Docker network
- Only necessary ports exposed to host
- CORS configured for frontend origin

## 📊 Monitoring

### Check Service Health
```bash
# Check all containers
docker-compose ps

# Inspect specific service health
docker inspect movie_api | grep -A 10 Health
```

### Resource Usage
```bash
# View resource consumption
docker stats

# View specific container
docker stats movie_api
```

## 🐛 Troubleshooting

### Services Won't Start

1. **Check environment variables**:
   ```bash
   docker-compose config
   ```

2. **View error logs**:
   ```bash
   docker-compose logs api
   ```

3. **Verify ports aren't in use**:
   ```bash
   lsof -i :3000   # API
   lsof -i :5173   # Frontend
   lsof -i :27017  # MongoDB
   ```

### Database Connection Issues

```bash
# Test MongoDB connection
docker-compose exec mongo mongosh

# Check MongoDB logs
docker-compose logs mongo
```

### Frontend Can't Connect to API

1. Verify API is healthy:
   ```bash
   curl http://localhost:3000/health
   ```

2. Check CORS configuration in backend
3. Verify `VITE_API_BASE_URL` in `.env`

### MeiliSearch Issues

```bash
# Check MeiliSearch health
curl http://localhost:7700/health

# Verify master key is set
docker-compose logs meilisearch
```

## 🔄 Development vs Production

### Development Mode

For development with hot reload, run services locally:

```bash
# Backend (from movie_recommender_backend/)
npm run dev

# Frontend (from movie_recommender_frontend/)
npm run dev
```

### Production Mode

Use Docker Compose for production deployment:

```bash
# Set production environment
echo "NODE_ENV=production" >> .env

# Start services
docker-compose up -d

# Monitor
docker-compose logs -f
```

## 📦 Data Persistence

Data is persisted in Docker volumes:

- **mongo_data**: MongoDB database files
- **redis_data**: Redis persistence files  
- **meili_data**: MeiliSearch index data

### Backup Data
```bash
# Backup MongoDB
docker-compose exec mongo mongodump --out /tmp/backup
docker cp movie_mongo:/tmp/backup ./mongo_backup

# Backup all volumes
docker run --rm -v movie_recommender_mongo_data:/data -v $(pwd):/backup alpine tar czf /backup/mongo_backup.tar.gz /data
```

## 🧹 Cleanup

### Remove Stopped Containers
```bash
docker-compose down
```

### Remove All Data (⚠️ Irreversible)
```bash
docker-compose down -v
docker system prune -a
```

## 📝 Environment Variables Reference

See [.env.example](.env.example) for a complete list of configuration options.

### Required Variables
- `MEILI_MASTER_KEY` - MeiliSearch master key (generate with `openssl rand -base64 32`)
- `VITE_MEILISEARCH_API_KEY` - Public search-only key (generate with script)

### Optional Variables (with defaults)
- `MONGO_PORT=27017`
- `REDIS_PORT=6379`
- `MEILI_PORT=7700`
- `PORT=3000`
- `FRONTEND_PORT=5173`

## 🤝 Contributing

When making changes:

1. Update Dockerfiles if dependencies change
2. Update `.env.example` if new variables are needed
3. Test with `docker-compose up --build`
4. Document any new requirements

## 📄 License

[Your License Here]
