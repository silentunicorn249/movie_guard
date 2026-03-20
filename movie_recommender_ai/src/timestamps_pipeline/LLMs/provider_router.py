from enum import Enum
from typing import Tuple
from .base_client import BaseLLMClient
from .rate_limiter import RateLimiter


class TaskType(str, Enum):
    BULK_LOCATION = "bulk_location"
    PRECISE_EXTRACTION = "precise_extraction"
    SPOILER_DETECTION = "spoiler_detection"


# Ordered fallback chains: (provider, model)
TASK_MODEL_CHAINS: dict[TaskType, list[Tuple[str, str]]] = {
    TaskType.BULK_LOCATION: [
        ("google", "gemini-3.1-flash-lite"),
        ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"),
        ("groq", "llama-3.1-8b-instant"),
        ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
    ],
    TaskType.PRECISE_EXTRACTION: [
        ("groq", "llama-3.3-70b-versatile"),
        ("google", "gemini-2.5-flash"),
        ("groq", "meta-llama/llama-4-scout-17b-16e-instruct"),
        ("openrouter", "meta-llama/llama-3.3-70b-instruct:free"),
    ],
    TaskType.SPOILER_DETECTION: [
        ("groq", "llama-3.1-8b-instant"),
        ("groq", "qwen/qwen3-32b"),
        ("google", "gemini-3.1-flash-lite"),
    ],
}


class AllProvidersExhaustedError(RuntimeError):
    pass


class ProviderRouter:
    """Selects the best available model for a task type with fallback."""

    def __init__(
        self,
        clients: dict[str, BaseLLMClient],
        rate_limiter: RateLimiter,
    ):
        self.clients = clients
        self.rate_limiter = rate_limiter

    def select(
        self, task_type: TaskType, estimated_tokens: int = 0
    ) -> Tuple[BaseLLMClient, str]:
        """Return (client, model) for the given task, checking daily quota.

        Raises AllProvidersExhaustedError if no provider has remaining quota.
        """
        chain = TASK_MODEL_CHAINS.get(task_type, [])

        for provider, model in chain:
            client = self.clients.get(provider)
            if client is None:
                continue
            if self.rate_limiter.has_daily_quota(provider, model, estimated_tokens):
                return client, model

        raise AllProvidersExhaustedError(
            f"All providers exhausted for task type: {task_type}"
        )
