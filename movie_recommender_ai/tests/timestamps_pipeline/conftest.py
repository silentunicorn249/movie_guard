import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from src.scraping.models import Scene, SceneType
from src.timestamps_pipeline.LLMs.base_client import LLMResponse
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter, RateLimitConfig


SAMPLE_SRT = """1
00:00:41,341 --> 00:00:43,543
[TELEPHONE RINGS]

2
00:00:46,813 --> 00:00:47,947
Cypher: YEAH.

3
00:00:47,947 --> 00:00:49,516
Trinity: IS EVERYTHING IN PLACE?

4
00:01:00,927 --> 00:01:03,763
MORPHEUS BELIEVES HE IS THE ONE.

5
00:05:10,000 --> 00:05:14,000
[GUNSHOT]

6
00:05:14,500 --> 00:05:18,000
Neo: I need guns. Lots of guns.

7
00:10:30,000 --> 00:10:35,000
[SCREAMING]

8
00:10:35,500 --> 00:10:40,000
There is so much blood everywhere.

9
00:15:00,000 --> 00:15:05,000
[ROMANTIC MUSIC PLAYING]

10
00:15:05,500 --> 00:15:10,000
I love you, Trinity.
"""


SAMPLE_SCENES = [
    Scene(
        description="A man is shot during a gun battle. Blood spurts from the wound.",
        type=SceneType.GORY,
        source="kids-in-mind",
    ),
    Scene(
        description="Two characters share an intimate scene with partial nudity.",
        type=SceneType.SEXUAL,
        source="imdb",
    ),
    Scene(
        description="A character is beaten and there is graphic blood.",
        type=SceneType.GORY,
        source="does-the-dog-die",
    ),
]


@pytest.fixture
def sample_srt_text():
    return SAMPLE_SRT


@pytest.fixture
def sample_scenes():
    return SAMPLE_SCENES


# ---------------------------------------------------------------------------
# Shared LLM mock helpers
# ---------------------------------------------------------------------------

def make_mock_client(response_json: dict, provider: str = "groq"):
    """Create a mock LLM client that returns a fixed JSON response."""
    client = AsyncMock()
    client.provider_name = provider
    client.current_phase = ""
    client.generate = AsyncMock(return_value=LLMResponse(
        content=json.dumps(response_json),
        input_tokens=500,
        output_tokens=200,
        model="test-model",
        provider=provider,
    ))
    return client


def make_mock_router(response_json: dict, provider: str = "google"):
    """Create a mock ProviderRouter with a client returning a fixed response."""
    client = make_mock_client(response_json, provider=provider)
    router = MagicMock()
    router.clients = {"google": client, "groq": client}
    return router, client


def make_test_rate_limiter(models: list[tuple[str, str]] | None = None) -> RateLimiter:
    """Create a RateLimiter with generous limits for all common test models."""
    rl = RateLimiter()
    default_models = [
        ("groq", "llama-3.3-70b-versatile"),
        ("groq", "llama-3.1-8b-instant"),
        ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"),
        ("groq", "qwen/qwen3-32b"),
        ("google", "gemini-2.5-flash"),
        ("google", "gemini-2.5-flash-lite"),
    ]
    for provider, model in (models or default_models):
        rl.register(provider, model, RateLimitConfig(100, 1000, 100000, 1000000))
    return rl


@pytest.fixture
def rate_limiter():
    """Pre-configured rate limiter for tests (all common models registered)."""
    return make_test_rate_limiter()
