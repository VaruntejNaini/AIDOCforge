from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field

ReasoningEffort = Literal["low", "medium", "high"]


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    reasoning_tokens: int | None = None


class NormalizedLLMResponse(BaseModel):
    generated_text: str
    provider: str
    model: str
    latency_ms: float = Field(ge=0)
    token_usage: TokenUsage | None = None
    finish_reason: str | None = None


class LLMProviderError(Exception):
    def __init__(
        self,
        message: str,
        *,
        provider_category: str | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider_category = provider_category
        self.http_status = http_status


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
    def __init__(
        self,
        message: str,
        *,
        completion_tokens: int | None = None,
        reasoning_tokens: int | None = None,
        finish_reason: str | None = None,
    ) -> None:
        super().__init__(
            message,
            provider_category="incomplete_response",
        )
        self.completion_tokens = completion_tokens
        self.reasoning_tokens = reasoning_tokens
        self.finish_reason = finish_reason


class ProviderContextWindowError(ProviderRequestError):
    pass


def provider_error_category(exc: Exception) -> str | None:
    category = getattr(exc, "provider_category", None)
    if category in {
        "authentication",
        "rate_limit",
        "timeout",
        "connection",
        "context_window",
        "empty_response",
        "incomplete_response",
        "output_size_violation",
        "request",
    }:
        return category
    if isinstance(exc, ProviderAuthenticationError):
        return "authentication"
    if isinstance(exc, ProviderRateLimitError):
        return "rate_limit"
    if isinstance(exc, ProviderTimeoutError):
        return "timeout"
    if isinstance(exc, ProviderConnectionError):
        return "connection"
    if isinstance(exc, ProviderContextWindowError):
        return "context_window"
    if isinstance(exc, ProviderEmptyResponseError):
        return "empty_response"
    if isinstance(exc, ProviderIncompleteResponseError):
        return "incomplete_response"
    if isinstance(exc, ProviderRequestError):
        return "request"
    return None


def safe_provider_error_message(category: str | None) -> str:
    messages = {
        "authentication": "The provider rejected the configured credentials.",
        "rate_limit": "The provider rate limit was reached.",
        "timeout": "The provider request timed out.",
        "connection": "The provider could not be reached.",
        "context_window": "The provider context limit was exceeded.",
        "empty_response": "The provider returned no usable completion.",
        "incomplete_response": "The provider returned an incomplete completion.",
        "output_size_violation": (
            "The generated output exceeded its configured size limit."
        ),
        "request": "The provider rejected the generation request.",
    }
    return messages.get(category or "", "The generation stage failed.")


from app.core.prompt_budget import PromptBudgetError


class BaseLLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        *,
        max_completion_tokens: int,
        temperature: float,
        reasoning_effort: ReasoningEffort | None = None,
    ) -> NormalizedLLMResponse:
        raise NotImplementedError

    @abstractmethod
    async def close(self) -> None:
        raise NotImplementedError
