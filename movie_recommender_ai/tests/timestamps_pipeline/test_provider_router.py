import pytest
from unittest.mock import MagicMock
from src.timestamps_pipeline.LLMs.provider_router import (
    ProviderRouter,
    TaskType,
    AllProvidersExhaustedError,
)
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter


@pytest.fixture
def mock_clients():
    groq = MagicMock()
    groq.provider_name = "groq"
    google = MagicMock()
    google.provider_name = "google"
    openrouter = MagicMock()
    openrouter.provider_name = "openrouter"
    return {"groq": groq, "google": google, "openrouter": openrouter}


@pytest.fixture
def rate_limiter():
    return RateLimiter()


class TestProviderRouter:
    def test_selects_first_available(self, mock_clients, rate_limiter):
        router = ProviderRouter(mock_clients, rate_limiter)
        client, model = router.select(TaskType.BULK_LOCATION)
        assert client.provider_name == "google"
        assert model == "gemini-3.1-flash-lite"

    def test_selects_groq_for_extraction(self, mock_clients, rate_limiter):
        router = ProviderRouter(mock_clients, rate_limiter)
        client, model = router.select(TaskType.PRECISE_EXTRACTION)
        assert client.provider_name == "groq"
        assert model == "llama-3.3-70b-versatile"

    def test_falls_back_when_first_exhausted(self, mock_clients, rate_limiter):
        from src.timestamps_pipeline.LLMs.rate_limiter import RateLimitConfig
        rate_limiter.register("google", "gemini-3.1-flash-lite", RateLimitConfig(
            requests_per_minute=15, requests_per_day=0,  # exhausted
            tokens_per_minute=250000, tokens_per_day=0,
        ))
        router = ProviderRouter(mock_clients, rate_limiter)
        client, model = router.select(TaskType.BULK_LOCATION)
        # Should skip google and pick groq
        assert client.provider_name == "groq"

    def test_all_exhausted_raises(self, rate_limiter):
        from src.timestamps_pipeline.LLMs.rate_limiter import RateLimitConfig
        exhausted_config = RateLimitConfig(
            requests_per_minute=0, requests_per_day=0,
            tokens_per_minute=0, tokens_per_day=0,
        )
        for provider, model in [
            ("google", "gemini-3.1-flash-lite"),
            ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"),
            ("groq", "llama-3.1-8b-instant"),
            ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
        ]:
            rate_limiter.register(provider, model, exhausted_config)

        mock = {"groq": MagicMock(), "google": MagicMock(), "openrouter": MagicMock()}
        router = ProviderRouter(mock, rate_limiter)
        with pytest.raises(AllProvidersExhaustedError):
            router.select(TaskType.BULK_LOCATION)

    def test_missing_provider_client_skipped(self, rate_limiter):
        # Only groq client available, no google or openrouter
        groq = MagicMock()
        groq.provider_name = "groq"
        router = ProviderRouter({"groq": groq}, rate_limiter)
        client, model = router.select(TaskType.BULK_LOCATION)
        # Should skip google (missing) and pick groq
        assert client.provider_name == "groq"
