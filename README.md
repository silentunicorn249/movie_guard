# 🎬 Movie Recommender

A full-stack movie recommendation application with content warning timestamps, powered by AI analysis and community-driven contributions.

## 🏗️ Architecture

- **Frontend**: React + TypeScript + Vite
- **Backend**: Node.js + Express + TypeScript
- **Database**: MongoDB
- **Search**: MeiliSearch
- **Queue**: Redis + BullMQ
- **Containerization**: Docker + Docker Compose

## 🚀 Quick Start with Docker

### Prerequisites
- Docker (v20.10+)
- Docker Compose (v2.20+)

### Setup
```bash
# 1. Configure environment
cp .env.example .env
# Edit .env and set secure passwords

# 2. Start all services
docker-compose up -d

# 3. Generate MeiliSearch search key (after services start)
cd movie_recommender_backend
npm run generate-search-key
# Copy the key to .env as VITE_MEILISEARCH_API_KEY

# 4. Rebuild frontend with search key
docker-compose up -d --build frontend
```

### Access
- **Frontend**: http://localhost:5173
- **Backend API**: http://localhost:3000
- **MeiliSearch**: http://localhost:7700

For detailed Docker setup instructions, see [DOCKER_SETUP.md](DOCKER_SETUP.md)

## 📚 Documentation

- **Backend API**: See [movie_recommender_backend/README.md](movie_recommender_backend/README.md)
- **Docker Setup**: See [DOCKER_SETUP.md](DOCKER_SETUP.md)

## 🛠️ Development (Without Docker)

### Backend
```bash
cd movie_recommender_backend
npm install
npm run dev
```

### Frontend
```bash
cd movie_recommender_frontend
npm install
npm run dev
```

## 📝 License

[Your License Here]
