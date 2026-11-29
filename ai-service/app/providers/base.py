from abc import ABC, abstractmethod
from pydantic import BaseModel, Field


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class NormalizedLLMResponse(BaseModel):
    generated_text: str
    provider: str
    model: str
    latency_ms: float = Field(ge=0)
    token_usage: TokenUsage | None = None
    finish_reason: str | None = None


class LLMProviderError(Exception):
    pass


class ProviderConfigurationError(LLMProviderError):
    pass


class ProviderRequestError(LLMProviderError):
    pass


class ProviderAuthenticationError(ProviderRequestError):
    pass


class ProviderRateLimitError(ProviderRequestError):
    pass


class ProviderTimeoutError(ProviderRequestError):
    pass


class ProviderConnectionError(ProviderRequestError):
    pass


class ProviderEmptyResponseError(ProviderRequestError):
    pass


class ProviderIncompleteResponseError(ProviderRequestError):
    pass


class ProviderContextWindowError(ProviderRequestError):
    pass


from app.core.prompt_budget import PromptBudgetError


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        *,
        max_completion_tokens: int,
        temperature: float,
    ) -> NormalizedLLMResponse:
        raise NotImplementedError

    @abstractmethod
    async def close(self) -> None:
        raise NotImplementedError
