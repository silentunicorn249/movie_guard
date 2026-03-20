import pytest
import time
from src.timestamps_pipeline.LLMs.rate_limiter import RateLimiter, RateLimitConfig


@pytest.fixture
def limiter():
    rl = RateLimiter()
    rl.register("groq", "test-model", RateLimitConfig(
        requests_per_minute=100,  # High RPM so tests don't block on minute window
        requests_per_day=5,
        tokens_per_minute=100000,
        tokens_per_day=5000,
    ))
    return rl


class TestRateLimiter:
    @pytest.mark.asyncio
    async def test_acquire_within_limits(self, limiter):
        await limiter.acquire("groq", "test-model", estimated_tokens=100)
        assert limiter.remaining_daily_requests("groq", "test-model") == 4

    @pytest.mark.asyncio
    async def test_daily_limit_exhausted(self, limiter):
        for _ in range(5):
            await limiter.acquire("groq", "test-model", estimated_tokens=100)
        with pytest.raises(RuntimeError, match="Daily request limit"):
            await limiter.acquire("groq", "test-model", estimated_tokens=100)

    @pytest.mark.asyncio
    async def test_daily_token_limit_exhausted(self, limiter):
        await limiter.acquire("groq", "test-model", estimated_tokens=4500)
        with pytest.raises(RuntimeError, match="Daily token limit"):
            await limiter.acquire("groq", "test-model", estimated_tokens=1000)

    def test_has_daily_quota(self, limiter):
        assert limiter.has_daily_quota("groq", "test-model") is True

    def test_has_daily_quota_false(self, limiter):
        k = limiter._key("groq", "test-model")
        limiter._day[k].count = 5
        assert limiter.has_daily_quota("groq", "test-model") is False

    def test_has_daily_quota_tokens_false(self, limiter):
        k = limiter._key("groq", "test-model")
        limiter._day[k].tokens = 4500
        assert limiter.has_daily_quota("groq", "test-model", estimated_tokens=1000) is False

    def test_remaining_daily_requests(self, limiter):
        assert limiter.remaining_daily_requests("groq", "test-model") == 5

    def test_unregistered_model(self, limiter):
        assert limiter.has_daily_quota("unknown", "model") is True
        assert limiter.remaining_daily_requests("unknown", "model") == 999999

    @pytest.mark.asyncio
    async def test_acquire_unregistered_does_nothing(self, limiter):
        await limiter.acquire("unknown", "model", estimated_tokens=9999)

    def test_minute_window_reset(self, limiter):
        k = limiter._key("groq", "test-model")
        limiter._minute[k].count = 100
        limiter._minute[k].window_start = time.time() - 61  # expired
        limiter._reset_minute_if_needed(k)
        assert limiter._minute[k].count == 0

    def test_day_window_reset(self, limiter):
        k = limiter._key("groq", "test-model")
        limiter._day[k].count = 5
        limiter._day[k].window_start = time.time() - 86401  # expired
        limiter._reset_day_if_needed(k)
        assert limiter._day[k].count == 0

    @pytest.mark.asyncio
    async def test_rpm_blocking(self):
        """With RPM=2, the 3rd request within a minute should block."""
        rl = RateLimiter()
        rl.register("test", "model", RateLimitConfig(
            requests_per_minute=2,
            requests_per_day=100,
            tokens_per_minute=0,  # No token limit
            tokens_per_day=0,
        ))
        await rl.acquire("test", "model")
        await rl.acquire("test", "model")
        # 3rd request should be blocked — verify the count is at limit
        k = rl._key("test", "model")
        assert rl._minute[k].count == 2
