from google import genai
from .base_client import BaseLLMClient, LLMResponse
from ..config import GOOGLE_API_KEY

DEFAULT_MODEL = "gemini-2.5-flash-lite"

AVAILABLE_MODELS = [
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash",
]


class GoogleClient(BaseLLMClient):

    def __init__(self, api_key: str = "", **kwargs):
        super().__init__("google", **kwargs)
        self._client = genai.Client(api_key=api_key or GOOGLE_API_KEY)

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

        config = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if json_mode:
            config["response_mime_type"] = "application/json"

        contents = []
        if system_prompt:
            config["system_instruction"] = system_prompt
        contents.append(prompt)

        response = await self._client.aio.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )

        input_tokens = 0
        output_tokens = 0
        if response.usage_metadata:
            input_tokens = response.usage_metadata.prompt_token_count or 0
            output_tokens = response.usage_metadata.candidates_token_count or 0

        return LLMResponse(
            content=response.text or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model=model,
            provider="google",
        )
