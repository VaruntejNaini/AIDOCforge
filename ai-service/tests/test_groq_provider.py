import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from groq import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)
from pydantic import ValidationError

from app.api.v1.endpoints import _generation_error
from app.core.config import Settings
from app.providers.groq import GroqProvider
from app.providers.base import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderConfigurationError,
    ProviderContextWindowError,
    ProviderEmptyResponseError,
    ProviderIncompleteResponseError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderTimeoutError,
)


def test_groq_provider_normalizes_mocked_response() -> None:
    provider = GroqProvider(
        api_key="test-placeholder",
        model="configured-test-model",
        timeout_seconds=30,
    )
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content="# Documentation"),
                                finish_reason="stop",
                            )
                        ],
                        usage=SimpleNamespace(
                            prompt_tokens=12,
                            completion_tokens=20,
                            total_tokens=32,
                        ),
                        model="mock-model",
                    ),
                )
            )
        ),
        close=AsyncMock(),
    )

    result = asyncio.run(
        provider.generate(
            "Test prompt",
            max_completion_tokens=100,
            temperature=0.2,
        )
    )

    assert result.generated_text == "# Documentation"
    assert result.provider == "groq"
    assert result.model == "mock-model"
    assert result.finish_reason == "stop"
    assert result.token_usage is not None
    assert result.token_usage.total_tokens == 32


def test_groq_request_uses_completion_token_parameter() -> None:
    create = AsyncMock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="ok"),
                    finish_reason="stop",
                )
            ],
            usage=None,
            model="test-model",
        )
    )
    provider = GroqProvider("test-placeholder", "test-model", 17)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        close=AsyncMock(),
    )

    asyncio.run(
        provider.generate(
            "Test",
            max_completion_tokens=123,
            temperature=0.2,
        )
    )

    assert create.await_args.kwargs["max_completion_tokens"] == 123
    assert "max_tokens" not in create.await_args.kwargs


def test_groq_client_uses_configured_timeout(monkeypatch) -> None:
    client = SimpleNamespace()
    captured_kwargs = {}

    def constructor(**kwargs):
        captured_kwargs.update(kwargs)
        return client

    monkeypatch.setattr("app.providers.groq.AsyncGroq", constructor)
    provider = GroqProvider("test-placeholder", "test-model", 17)

    assert provider._get_client() is client

    assert captured_kwargs["timeout"] == 17


def test_missing_api_key_is_reported_safely() -> None:
    provider = GroqProvider(api_key=None, model="test-model", timeout_seconds=30)

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderConfigurationError as exc:
        assert "Set GROQ_API_KEY" in str(exc)
        assert "test-model" not in str(exc)
    else:
        raise AssertionError("Missing API key did not raise a configuration error")


def test_whitespace_api_key_is_reported_safely() -> None:
    provider = GroqProvider(api_key=" \t ", model="test-model", timeout_seconds=30)

    with pytest.raises(ProviderConfigurationError, match="GROQ_API_KEY"):
        provider._get_client()


def test_missing_model_is_rejected_by_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, groq_api_key="test-placeholder")


def test_whitespace_model_is_rejected_by_settings_and_provider() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            groq_api_key="test-placeholder",
            groq_model=" \t ",
        )

    provider = GroqProvider("test-placeholder", " \t ", 30)
    with pytest.raises(ProviderConfigurationError, match="GROQ_MODEL"):
        provider._get_client()


def test_invalid_timeout_completion_limit_and_temperature_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, groq_model="test-model", request_timeout_seconds=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, groq_model="test-model", max_completion_tokens=0)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, groq_model="test-model", temperature=2.1)


def test_sdk_exception_is_sanitized() -> None:
    provider = GroqProvider(
        api_key="test-placeholder",
        model="configured-test-model",
        timeout_seconds=30,
    )
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(side_effect=RuntimeError("credential-secret-detail"))
            )
        ),
        close=AsyncMock(),
    )

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderRequestError as exc:
        assert "temporarily unavailable" not in str(exc).lower()
        assert "credential-secret-detail" not in str(exc)
    else:
        raise AssertionError("SDK failure did not raise a provider request error")


def test_empty_choices_are_rejected() -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[],
                        usage=None,
                        model="test-model",
                    )
                )
            )
        ),
        close=AsyncMock(),
    )

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderEmptyResponseError:
        pass
    else:
        raise AssertionError("Empty choices did not raise an empty response error")


def test_whitespace_content_is_rejected() -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content="  \n "),
                                finish_reason="stop",
                            )
                        ],
                        usage=None,
                        model="test-model",
                    )
                )
            )
        ),
        close=AsyncMock(),
    )

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderEmptyResponseError:
        pass
    else:
        raise AssertionError("Whitespace content did not raise an empty response error")


def test_length_finish_reason_is_incomplete() -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content="truncated"),
                                finish_reason="length",
                            )
                        ],
                        usage=None,
                        model="test-model",
                    )
                )
            )
        ),
        close=AsyncMock(),
    )

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderIncompleteResponseError:
        pass
    else:
        raise AssertionError("Length finish reason did not raise an incomplete error")


def test_context_window_exception_is_classified() -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    side_effect=RuntimeError("context_length_exceeded")
                )
            )
        ),
        close=AsyncMock(),
    )

    try:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )
    except ProviderContextWindowError:
        pass
    else:
        raise AssertionError("Context overflow did not raise context-window error")


def _http_error_response(status_code: int) -> httpx.Response:
    return httpx.Response(
        status_code,
        request=httpx.Request("POST", "https://example.invalid"),
    )


@pytest.mark.parametrize(
    ("exception", "expected_error"),
    [
        (
            AuthenticationError(
                "sensitive authentication response",
                response=_http_error_response(401),
                body={"secret": "provider-body"},
            ),
            ProviderAuthenticationError,
        ),
        (
            RateLimitError(
                "sensitive rate-limit response",
                response=_http_error_response(429),
                body={"secret": "provider-body"},
            ),
            ProviderRateLimitError,
        ),
        (
            APITimeoutError(
                request=httpx.Request("POST", "https://example.invalid")
            ),
            ProviderTimeoutError,
        ),
        (
            APIConnectionError(
                request=httpx.Request("POST", "https://example.invalid")
            ),
            ProviderConnectionError,
        ),
        (
            BadRequestError(
                "context_length_exceeded: sensitive provider detail",
                response=_http_error_response(400),
                body={"message": "provider-body"},
            ),
            ProviderContextWindowError,
        ),
        (
            RuntimeError("sensitive generic provider response"),
            ProviderRequestError,
        ),
    ],
)
def test_provider_failures_are_classified_and_sanitized(
    exception: Exception,
    expected_error: type[ProviderRequestError],
) -> None:
    provider = GroqProvider(
        "test-placeholder",
        "test-model",
        30,
    )
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(side_effect=exception)
            )
        ),
        close=AsyncMock(),
    )

    with pytest.raises(expected_error) as raised:
        asyncio.run(
            provider.generate(
                "Test",
                max_completion_tokens=100,
                temperature=0.2,
            )
        )

    assert "sensitive" not in str(raised.value)
    assert "provider-body" not in str(raised.value)
    http_error = _generation_error(raised.value)
    assert "sensitive" not in http_error.detail
    assert "provider-body" not in http_error.detail
