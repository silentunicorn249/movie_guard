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
DEDUP_OVERLAP_THRESHOLD = 0.8

# --- Phase 0 (regex timestamp extraction) ---
# Generous trailing buffer since regex only gives a point-in-time, not a range
PHASE0_LEAD_BUFFER_SECONDS = 5.0
PHASE0_TRAILING_BUFFER_SECONDS = 30.0

# --- Scene deduplication ---
SCENE_DEDUP_THRESHOLD = 0.8  # Word overlap ratio to consider scenes duplicate

# --- Rate Limits ---
# Format: (requests_per_minute, requests_per_day, input_tokens_per_day, output_tokens_per_day)
RATE_LIMITS = {
    ("groq", "llama-3.3-70b-versatile"): (30, 1000, 12000, 100000),
    ("groq", "llama-3.1-8b-instant"): (30, 14400, 6000, 500000),
    ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"): (30, 1000, 30000, 500000),
    ("groq", "qwen/qwen3-32b"): (60, 1000, 6000, 500000),
    ("google", "gemini-2.5-flash-lite"): (10, 20, 250000, 0),
    ("google", "gemini-2.5-flash"): (5, 20, 250000, 0),
    ("google", "gemini-2.0-flash-lite"): (15, 500, 250000, 0),
    ("google", "gemini-2.0-flash"): (15, 500, 250000, 0),
    ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"): (20, 50, 0, 0),
    ("openrouter", "qwen/qwen3-coder-480b-a35b:free"): (20, 50, 0, 0),
}
