import logging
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
    ReasoningEffort,
    TokenUsage,
    safe_provider_error_message,
)

logger = logging.getLogger(__name__)
_GPT_OSS_MODELS = frozenset({"openai/gpt-oss-20b", "openai/gpt-oss-120b"})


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
        reasoning_effort: ReasoningEffort | None = None,
    ) -> NormalizedLLMResponse:
        client = self._get_client()
        started_at = time.perf_counter()
        messages = [
            {
                "role": "system",
                "content": GROQ_SYSTEM_INSTRUCTIONS,
            },
            {"role": "user", "content": prompt},
        ]

        try:
            if (
                reasoning_effort is not None
                and self.model.strip().lower() in _GPT_OSS_MODELS
            ):
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_completion_tokens=max_completion_tokens,
                    temperature=temperature,
                    reasoning_effort=reasoning_effort,
                )
            else:
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_completion_tokens=max_completion_tokens,
                    temperature=temperature,
                )
        except AuthenticationError as exc:
            self._log_provider_failure(exc, "authentication")
            raise ProviderAuthenticationError(
                "The hosted Groq provider rejected its configured credentials.",
                provider_category="authentication",
                http_status=self._http_status(exc),
            ) from exc
        except RateLimitError as exc:
            self._log_provider_failure(exc, "rate_limit")
            raise ProviderRateLimitError(
                "The hosted Groq provider rate limit was reached.",
                provider_category="rate_limit",
                http_status=self._http_status(exc),
            ) from exc
        except APITimeoutError as exc:
            self._log_provider_failure(exc, "timeout")
            raise ProviderTimeoutError(
                "The hosted Groq provider request timed out.",
                provider_category="timeout",
                http_status=self._http_status(exc),
            ) from exc
        except APIConnectionError as exc:
            self._log_provider_failure(exc, "connection")
            raise ProviderConnectionError(
                "The hosted Groq provider could not be reached.",
                provider_category="connection",
                http_status=self._http_status(exc),
            ) from exc
        except BadRequestError as exc:
            if self._is_context_window_error(exc):
                self._log_provider_failure(exc, "context_window")
                raise ProviderContextWindowError(
                    "The generation request exceeded the provider context limit.",
                    provider_category="context_window",
                    http_status=self._http_status(exc),
                ) from exc
            self._log_provider_failure(exc, "request")
            raise ProviderRequestError(
                "The hosted Groq provider request failed.",
                provider_category="request",
                http_status=self._http_status(exc),
            ) from exc
        except Exception as exc:
            if self._is_context_window_error(exc):
                self._log_provider_failure(exc, "context_window")
                raise ProviderContextWindowError(
                    "The generation request exceeded the provider context limit.",
                    provider_category="context_window",
                    http_status=self._http_status(exc),
                ) from exc
            self._log_provider_failure(exc, "request")
            raise ProviderRequestError(
                "The hosted Groq provider request failed.",
                provider_category="request",
                http_status=self._http_status(exc),
            ) from exc

        latency_ms = (time.perf_counter() - started_at) * 1000
        choices = getattr(response, "choices", None)
        choice_count = len(choices) if choices is not None else 0
        choice = choices[0] if choice_count else None
        message = getattr(choice, "message", None)
        content = getattr(message, "content", None)
        finish_reason = getattr(choice, "finish_reason", None)
        usage_response = getattr(response, "usage", None)
        completion_details = getattr(
            usage_response,
            "completion_tokens_details",
            None,
        )
        completion_tokens = getattr(
            usage_response,
            "completion_tokens",
            None,
        )
        reasoning_tokens = getattr(
            completion_details,
            "reasoning_tokens",
            None,
        )
        response_model = getattr(response, "model", None)
        tool_calls = getattr(message, "tool_calls", None)
        diagnostics = {
            "model_name": self._safe_diagnostic_label(
                response_model if response_model else self.model,
                fallback="unavailable",
            ),
            "finish_reason": self._safe_diagnostic_label(
                finish_reason,
                fallback="unavailable",
            ),
            "choice_count": choice_count,
            "message_content_is_null": content is None,
            "content_length": len(content) if isinstance(content, str) else None,
            "refusal_present": bool(getattr(message, "refusal", None)),
            "tool_call_count": len(tool_calls) if tool_calls is not None else 0,
            "prompt_tokens": getattr(usage_response, "prompt_tokens", None),
            "completion_tokens": getattr(
                usage_response, "completion_tokens", None
            ),
            "reasoning_tokens": reasoning_tokens,
            "requested_completion_tokens": max_completion_tokens,
        }
        if not choice_count:
            self._log_completion_diagnostics(diagnostics, "empty_response")
            raise ProviderEmptyResponseError(
                "The provider returned no completion choices."
            )
        if finish_reason == "length":
            self._log_completion_diagnostics(diagnostics, "incomplete_response")
            raise ProviderIncompleteResponseError(
                "The provider returned an incomplete, length-limited response.",
                completion_tokens=completion_tokens,
                reasoning_tokens=reasoning_tokens,
                finish_reason=finish_reason,
            )
        if content is None or not str(content).strip():
            self._log_completion_diagnostics(diagnostics, "empty_response")
            raise ProviderEmptyResponseError(
                "The provider returned empty completion content."
            )
        self._log_completion_diagnostics(diagnostics, None)

        usage = None
        if usage_response is not None:
            usage = TokenUsage(
                prompt_tokens=getattr(usage_response, "prompt_tokens", None),
                completion_tokens=getattr(
                    usage_response, "completion_tokens", None
                ),
                total_tokens=getattr(usage_response, "total_tokens", None),
                reasoning_tokens=reasoning_tokens,
            )

        return NormalizedLLMResponse(
            generated_text=content or "",
            provider=self.provider_name,
            model=response_model or self.model,
            latency_ms=latency_ms,
            token_usage=usage,
            finish_reason=finish_reason,
        )

    @staticmethod
    def _safe_diagnostic_label(value: object, *, fallback: str) -> str:
        if not isinstance(value, str):
            return fallback
        safe_value = "".join(
            character
            for character in value[:64]
            if character.isascii()
            and (character.isalnum() or character in "._:-")
        )
        return safe_value or fallback

    @staticmethod
    def _log_completion_diagnostics(
        diagnostics: dict[str, object],
        provider_category: str | None,
    ) -> None:
        response_status = provider_category or "accepted"
        logger.log(
            logging.WARNING if provider_category else logging.INFO,
            "Groq completion response parsed "
            "model_name=%s finish_reason=%s choice_count=%s "
            "message_content_is_null=%s content_length=%s "
            "refusal_present=%s tool_call_count=%s prompt_tokens=%s "
            "completion_tokens=%s reasoning_tokens=%s "
            "requested_completion_tokens=%s "
            "response_status=%s",
            diagnostics["model_name"],
            diagnostics["finish_reason"],
            diagnostics["choice_count"],
            diagnostics["message_content_is_null"],
            diagnostics["content_length"],
            diagnostics["refusal_present"],
            diagnostics["tool_call_count"],
            diagnostics["prompt_tokens"],
            diagnostics["completion_tokens"],
            diagnostics["reasoning_tokens"],
            diagnostics["requested_completion_tokens"],
            response_status,
            extra={
                **diagnostics,
                "provider_category": provider_category,
                "response_status": response_status,
            },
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

    @staticmethod
    def _http_status(exc: Exception) -> int | None:
        response = getattr(exc, "response", None)
        status_code = getattr(exc, "status_code", None) or getattr(
            response, "status_code", None
        )
        return status_code if isinstance(status_code, int) else None

    def _log_provider_failure(self, exc: Exception, category: str) -> None:
        exception_class = type(exc).__name__
        diagnostic_message = safe_provider_error_message(category)[:240]
        http_status = self._http_status(exc)
        logger.warning(
            "LLM provider request failed "
            "exception_class=%s provider_category=%s http_status=%s "
            "diagnostic_message=%s",
            exception_class,
            category,
            http_status if http_status is not None else "unavailable",
            diagnostic_message,
            extra={
                "exception_class": exception_class,
                "diagnostic_message": diagnostic_message,
                "provider_category": category,
                "http_status": http_status,
            },
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
