# Movie Recommender Frontend

A modern React + TypeScript frontend for the Movie Recommender application with MeiliSearch instant search integration.

## Features

- ✅ **Full Movie CRUD**: Create, read, update, and delete movies
- ⏱️ **Timestamp Management**: Add content warnings with overlap detection
- 🔍 **Instant Search**: Lightning-fast, typo-tolerant search via MeiliSearch
- 🎨 **Modern UI**: Glassmorphic dark theme with smooth animations
- 📱 **Responsive Design**: Works on desktop, tablet, and mobile
- 🤖 **AI Status**: Real-time AI processing status display

## Tech Stack

- **React 18** - UI framework
- **TypeScript** - Type safety
- **Vite** - Build tool
- **React Router v6** - Routing
- **Axios** - HTTP client
- **MeiliSearch JS SDK** - Instant search
- **React Hook Form** - Form management
- **date-fns** - Date formatting

## Getting Started

### Prerequisites

- Node.js 20.19+ or 22.12+ (for Vite 7)
- Backend API running on `http://localhost:3000`
- MeiliSearch running on `http://localhost:7700`

### Installation

```bash
# Install dependencies
npm install
```

### Environment Variables

The `.env` file is already configured with:

```env
VITE_API_BASE_URL=http://localhost:3000
VITE_MEILISEARCH_HOST=http://localhost:7700
VITE_MEILISEARCH_API_KEY=<your_generated_key>
```

The MeiliSearch API key was generated using the backend script.

### Development

```bash
# Start dev server (requires Node 20.19+)
npm run dev
```

The app will be available at `http://localhost:5173`

### Build

```bash
# Build for production
npm run build

# Preview production build
npm run preview
```

## Project Structure

```
src/
├── components/
│   ├── common/           # Reusable UI components
│   ├── layout/           # Layout components
│   ├── movies/           # Movie-related components
│   ├── timestamps/       # Timestamp components
│   └── search/           # Search components
├── pages/                # Route pages
├── services/             # API & Search services
├── hooks/                # Custom React hooks
├── types/                # TypeScript types
├── App.tsx               # App routing
├── main.tsx              # Entry point
└── index.css             # Global styles
```

## Troubleshooting

### Node Version Error

If you see "Unsupported engine" warnings, you need Node.js 20.19+:

```bash
# Using nvm
nvm install 20.19
nvm use 20.19
```

## License

MIT
