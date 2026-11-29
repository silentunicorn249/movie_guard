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

From the repository root, copy each service's example environment file and start the development stack.

```bash
cp movie_recommender_backend/.env.example movie_recommender_backend/.env
cp movie_recommender_frontend/.env.example movie_recommender_frontend/.env
cp movie_recommender_ai/.env.example movie_recommender_ai/.env
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml up --build --wait
docker compose -f docker-compose.dev.yml -f docker-compose.dev.ports.yml exec -T api node dist/src/scripts/seed-demo.js
```

Search for **Movie Guard Demo** and open its detail page to see the sample warning.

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
npm ci
npm run dev
```

### Frontend
```bash
cd movie_recommender_frontend
npm ci
npm run dev
```

## 📝 License

[Your License Here]
