import time

from groq import (
    APIConnectionError,
    APITimeoutError,
    AsyncGroq,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)
from app.core.prompt_budget import GROQ_SYSTEM_INSTRUCTIONS

from app.providers.base import (
    BaseLLMProvider,
    NormalizedLLMResponse,
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderConfigurationError,
    ProviderContextWindowError,
    ProviderEmptyResponseError,
    ProviderIncompleteResponseError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderTimeoutError,
    TokenUsage,
)


class GroqProvider(BaseLLMProvider):
    provider_name = "groq"

    def __init__(
        self,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
    ) -> None:
        self.model = model
        self._client: AsyncGroq | None = None
        self._api_key = api_key
        self._timeout_seconds = timeout_seconds

    def _get_client(self) -> AsyncGroq:
        if not isinstance(self._api_key, str) or not self._api_key.strip():
            raise ProviderConfigurationError(
                "Groq is not configured. Set GROQ_API_KEY."
            )
        if not isinstance(self.model, str) or not self.model.strip():
            raise ProviderConfigurationError(
                "Groq is not configured. Set GROQ_MODEL."
            )
        self.model = self.model.strip()
        if self._client is None:
            self._client = AsyncGroq(
                api_key=self._api_key.strip(),
                timeout=self._timeout_seconds,
            )
        return self._client

    async def generate(
        self,
        prompt: str,
        *,
        max_completion_tokens: int,
        temperature: float,
    ) -> NormalizedLLMResponse:
        client = self._get_client()
        started_at = time.perf_counter()

        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": GROQ_SYSTEM_INSTRUCTIONS,
                    },
                    {"role": "user", "content": prompt},
                ],
                max_completion_tokens=max_completion_tokens,
                temperature=temperature,
            )
        except AuthenticationError:
            raise ProviderAuthenticationError(
                "The hosted Groq provider rejected its configured credentials."
            ) from None
        except RateLimitError:
            raise ProviderRateLimitError(
                "The hosted Groq provider rate limit was reached."
            ) from None
        except APITimeoutError:
            raise ProviderTimeoutError(
                "The hosted Groq provider request timed out."
            ) from None
        except APIConnectionError:
            raise ProviderConnectionError(
                "The hosted Groq provider could not be reached."
            ) from None
        except BadRequestError as exc:
            if self._is_context_window_error(exc):
                raise ProviderContextWindowError(
                    "The generation request exceeded the provider context limit."
                ) from None
            raise ProviderRequestError(
                "The hosted Groq provider request failed."
            ) from None
        except Exception as exc:
            if self._is_context_window_error(exc):
                raise ProviderContextWindowError(
                    "The generation request exceeded the provider context limit."
                ) from None
            raise ProviderRequestError(
                "The hosted Groq provider request failed."
            ) from None

        latency_ms = (time.perf_counter() - started_at) * 1000
        if not getattr(response, "choices", None):
            raise ProviderEmptyResponseError(
                "The provider returned no completion choices."
            )
        choice = response.choices[0]
        message = getattr(choice, "message", None)
        content = getattr(message, "content", None)
        if content is None or not str(content).strip():
            raise ProviderEmptyResponseError(
                "The provider returned empty completion content."
            )
        finish_reason = getattr(choice, "finish_reason", None)
        if finish_reason == "length":
            raise ProviderIncompleteResponseError(
                "The provider returned an incomplete, length-limited response."
            )

        usage = None
        if getattr(response, "usage", None) is not None:
            usage = TokenUsage(
                prompt_tokens=getattr(response.usage, "prompt_tokens", None),
                completion_tokens=getattr(
                    response.usage, "completion_tokens", None
                ),
                total_tokens=getattr(response.usage, "total_tokens", None),
            )

        return NormalizedLLMResponse(
            generated_text=content or "",
            provider=self.provider_name,
            model=getattr(response, "model", None) or self.model,
            latency_ms=latency_ms,
            token_usage=usage,
            finish_reason=finish_reason,
        )

    @staticmethod
    def _is_context_window_error(exc: Exception) -> bool:
        response = getattr(exc, "response", None)
        status_code = getattr(exc, "status_code", None) or getattr(
            response, "status_code", None
        )
        error_text = str(exc).lower()
        return (
            status_code == 413
            or "context length" in error_text
            or "context_length" in error_text
            or "context window" in error_text
            or "too many tokens" in error_text
            or "maximum context" in error_text
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
