import asyncio
import json
import logging
from abc import ABC, abstractmethod
from typing import TypeVar, Type, Optional
from pydantic import BaseModel
from .llm_cache import get_cached_llm_response, set_cached_llm_response
from ..config import LLM_CACHE_ENABLED

# Retry configuration
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0  # seconds
RETRY_MAX_DELAY = 30.0  # seconds
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

T = TypeVar("T", bound=BaseModel)


class LLMResponse(BaseModel):
    """Standardized response from any LLM provider."""
    content: str
    input_tokens: int
    output_tokens: int
    model: str
    provider: str


class BaseLLMClient(ABC):
    """Abstract LLM client with built-in response caching."""

    def __init__(self, provider_name: str, cache_enabled: Optional[bool] = None):
        self.provider_name = provider_name
        self.cache_enabled = cache_enabled if cache_enabled is not None else LLM_CACHE_ENABLED
        self.current_phase: str = ""
        self.current_movie_title: str = ""
        self.current_movie_imdb_id: str = ""
        self.logger = logging.getLogger(f"llm.{provider_name}")

    @abstractmethod
    async def _call_api(
        self,
        prompt: str,
        system_prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        """Make the actual API call. Implemented by each provider."""
        pass

    @abstractmethod
    def get_available_models(self) -> list[str]:
        pass

    async def _call_api_with_retry(
        self,
        prompt: str,
        system_prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> "LLMResponse":
        """Call the API with exponential backoff retry on transient errors."""
        last_error: Optional[Exception] = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                return await self._call_api(
                    prompt, system_prompt, model, temperature, max_tokens, json_mode
                )
            except Exception as e:
                last_error = e
                status_code = getattr(e, "status_code", None) or getattr(
                    getattr(e, "response", None), "status_code", None
                )
                is_retryable = (
                    status_code in RETRYABLE_STATUS_CODES
                    or isinstance(e, (asyncio.TimeoutError, ConnectionError, OSError))
                )
                if not is_retryable or attempt == MAX_RETRIES:
                    raise
                delay = min(
                    RETRY_BASE_DELAY * (2 ** attempt), RETRY_MAX_DELAY
                )
                self.logger.warning(
                    f"[{self.provider_name}:{model}] Attempt {attempt + 1} failed "
                    f"(status={status_code}), retrying in {delay:.1f}s: {e}"
                )
                await asyncio.sleep(delay)
        raise last_error  # unreachable, but satisfies type checker

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        model: str = "",
        temperature: float = 0.1,
        max_tokens: int = 4096,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Send a prompt with optional caching."""
        if self.cache_enabled:
            cached = get_cached_llm_response(
                self.provider_name, model, system_prompt, prompt,
                movie_title=self.current_movie_title,
                imdb_id=self.current_movie_imdb_id,
                phase=self.current_phase,
            )
            if cached:
                self.logger.info(f"[CACHE HIT] {self.provider_name}:{model}")
                return LLMResponse(**cached)

        response = await self._call_api_with_retry(
            prompt, system_prompt, model, temperature, max_tokens, json_mode
        )

        if self.cache_enabled:
            set_cached_llm_response(
                self.provider_name, model, system_prompt, prompt,
                response.model_dump(), phase=self.current_phase,
                movie_title=self.current_movie_title,
                imdb_id=self.current_movie_imdb_id,
            )

        return response

    async def generate_structured(
        self,
        prompt: str,
        response_model: Type[T],
        system_prompt: str = "",
        model: str = "",
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> T:
        """Send a prompt and parse the JSON response into a Pydantic model."""
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        structured_system = (
            f"{system_prompt}\n\n"
            f"You MUST respond with valid JSON matching this schema:\n{schema_json}\n"
            f"Do NOT include any text outside the JSON object."
        )

        response = await self.generate(
            prompt=prompt,
            system_prompt=structured_system,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=True,
        )

        # Parse the JSON response
        content = response.content.strip()
        # Strip markdown code fences if present
        if content.startswith("```"):
            lines = content.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            content = "\n".join(lines)

        data = json.loads(content)
        return response_model.model_validate(data)
