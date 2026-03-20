from openai import AsyncOpenAI
from .base_client import BaseLLMClient, LLMResponse
from ..config import OPENROUTER_API_KEY

DEFAULT_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

AVAILABLE_MODELS = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen3-coder-480b-a35b:free",
    "nvidia/nemotron-3-super:free",
    "stepfun/step-3.5-flash:free",
]


class OpenRouterClient(BaseLLMClient):

    def __init__(self, api_key: str = "", **kwargs):
        super().__init__("openrouter", **kwargs)
        self._client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key or OPENROUTER_API_KEY,
        )

    def get_available_models(self) -> list[str]:
        return list(AVAILABLE_MODELS)

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str,
        model: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> LLMResponse:
        model = model or DEFAULT_MODEL
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await self._client.chat.completions.create(**kwargs)

        choice = response.choices[0]
        usage = response.usage

        return LLMResponse(
            content=choice.message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            model=model,
            provider="openrouter",
        )
