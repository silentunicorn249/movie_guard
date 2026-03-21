import os
from dotenv import load_dotenv

load_dotenv()

# --- API Keys ---
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API", "")

# --- Paths ---
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUBTITLE_DIR = os.path.join(PROJECT_ROOT, "subtitles")
PIPELINE_CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "pipeline")
LLM_CACHE_DIR = os.path.join(PROJECT_ROOT, ".cache", "llm_calls")

# --- LLM Cache ---
LLM_CACHE_ENABLED = os.getenv("LLM_CACHE_ENABLED", "true").lower() == "true"

# --- Chunking ---
CHUNK_WINDOW_MINUTES = 5
CHUNK_OVERLAP_MINUTES = 2  # 40% overlap to avoid losing boundary scenes
CHUNKS_PER_BATCH = 5
SCENES_PER_BATCH = 8  # Limit scenes per LLM call to reduce cognitive overload

# --- Pipeline ---
SCENE_CONFIDENCE_THRESHOLD = 0.3
TIMESTAMP_CONFIDENCE_THRESHOLD = 0.2
LEAD_BUFFER_SECONDS = 5.0
TRAILING_BUFFER_SECONDS = 10.0
DEDUP_OVERLAP_THRESHOLD = 0.8
