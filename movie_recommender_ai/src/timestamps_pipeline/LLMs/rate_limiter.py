import asyncio
import time
from dataclasses import dataclass, field
from typing import Dict


@dataclass
class RateLimitConfig:
    requests_per_minute: int
    requests_per_day: int
    tokens_per_minute: int
    tokens_per_day: int


@dataclass
class _Bucket:
    count: int = 0
    tokens: int = 0
    window_start: float = field(default_factory=time.time)


class RateLimiter:
    """Token bucket rate limiter per provider+model."""

    def __init__(self):
        self._configs: Dict[str, RateLimitConfig] = {}
        self._minute: Dict[str, _Bucket] = {}
        self._day: Dict[str, _Bucket] = {}
        self._locks: Dict[str, asyncio.Lock] = {}

    def _key(self, provider: str, model: str) -> str:
        return f"{provider}:{model}"

    def register(self, provider: str, model: str, config: RateLimitConfig) -> None:
        k = self._key(provider, model)
        self._configs[k] = config
        self._minute[k] = _Bucket()
        self._day[k] = _Bucket()
        self._locks[k] = asyncio.Lock()

    def _reset_minute_if_needed(self, k: str) -> None:
        bucket = self._minute[k]
        now = time.time()
        if now - bucket.window_start >= 60:
            bucket.count = 0
            bucket.tokens = 0
            bucket.window_start = now

    def _reset_day_if_needed(self, k: str) -> None:
        bucket = self._day[k]
        now = time.time()
        if now - bucket.window_start >= 86400:
            bucket.count = 0
            bucket.tokens = 0
            bucket.window_start = now

    async def acquire(self, provider: str, model: str, estimated_tokens: int = 0) -> None:
        """Wait until rate limit allows a request, then reserve a slot.

        Raises ``RuntimeError`` if daily quota is exhausted.
        """
        k = self._key(provider, model)
        if k not in self._configs:
            return  # Not registered, no limits

        lock = self._locks[k]
        config = self._configs[k]

        async with lock:
            # Check daily limits
            self._reset_day_if_needed(k)
            day_bucket = self._day[k]
            if day_bucket.count >= config.requests_per_day:
                raise RuntimeError(
                    f"Daily request limit exhausted for {provider}:{model} "
                    f"({config.requests_per_day} RPD)"
                )
            if config.tokens_per_day > 0 and day_bucket.tokens + estimated_tokens > config.tokens_per_day:
                raise RuntimeError(
                    f"Daily token limit exhausted for {provider}:{model} "
                    f"({config.tokens_per_day} TPD)"
                )

            # Wait for minute window if needed
            while True:
                self._reset_minute_if_needed(k)
                minute_bucket = self._minute[k]
                rpm_ok = minute_bucket.count < config.requests_per_minute
                # Allow first request in window even if it exceeds TPM
                tpm_ok = (
                    config.tokens_per_minute <= 0
                    or minute_bucket.count == 0
                    or minute_bucket.tokens + estimated_tokens <= config.tokens_per_minute
                )
                if rpm_ok and tpm_ok:
                    break
                # Wait for the current minute window to expire
                wait_time = 60 - (time.time() - minute_bucket.window_start)
                if wait_time > 0:
                    await asyncio.sleep(wait_time + 0.1)

            # Reserve the slot
            self._minute[k].count += 1
            self._minute[k].tokens += estimated_tokens
            self._day[k].count += 1
            self._day[k].tokens += estimated_tokens

    def record_usage(self, provider: str, model: str, actual_tokens: int) -> None:
        """Adjust token usage after getting the actual response token count."""
        k = self._key(provider, model)
        if k not in self._configs:
            return
        # No-op for now — acquire already reserved estimated tokens.
        # A more sophisticated implementation could adjust the delta.

    def has_daily_quota(self, provider: str, model: str, estimated_tokens: int = 0) -> bool:
        """Check if daily quota allows another request (non-blocking)."""
        k = self._key(provider, model)
        if k not in self._configs:
            return True
        self._reset_day_if_needed(k)
        config = self._configs[k]
        day_bucket = self._day[k]
        if day_bucket.count >= config.requests_per_day:
            return False
        if config.tokens_per_day > 0 and day_bucket.tokens + estimated_tokens > config.tokens_per_day:
            return False
        return True

    def remaining_daily_requests(self, provider: str, model: str) -> int:
        k = self._key(provider, model)
        if k not in self._configs:
            return 999999
        self._reset_day_if_needed(k)
        return max(0, self._configs[k].requests_per_day - self._day[k].count)
