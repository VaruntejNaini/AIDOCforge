import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException
from groq import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)
from pydantic import ValidationError

from app.api.v1.endpoints import (
    _generation_error,
    generate_code_documentation as generate_code_documentation_endpoint,
    generate_data_dictionary as generate_data_dictionary_endpoint,
)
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
from app.schemas.generation import CodeDocumentationRequest, DataDictionaryRequest
from app.services.model_service import OutputSizeViolationError


def test_groq_provider_normalizes_mocked_response(
    caplog: pytest.LogCaptureFixture,
) -> None:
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
                            completion_tokens_details=SimpleNamespace(
                                reasoning_tokens=7,
                            ),
                        ),
                        model="mock-model",
                    ),
                )
            )
        ),
        close=AsyncMock(),
    )

    with caplog.at_level(logging.INFO, logger="app.providers.groq"):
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
    assert result.token_usage.reasoning_tokens == 7
    log_record = caplog.records[-1]
    assert log_record.model_name == "mock-model"
    assert log_record.finish_reason == "stop"
    assert log_record.choice_count == 1
    assert log_record.message_content_is_null is False
    assert log_record.content_length == len("# Documentation")
    assert log_record.refusal_present is False
    assert log_record.tool_call_count == 0
    assert log_record.prompt_tokens == 12
    assert log_record.completion_tokens == 20
    assert log_record.reasoning_tokens == 7
    assert log_record.requested_completion_tokens == 100
    assert log_record.response_status == "accepted"
    assert "# Documentation" not in caplog.text
    assert "Test prompt" not in caplog.text


@pytest.mark.parametrize("include_usage", [False, True])
def test_missing_reasoning_token_metadata_is_optional(
    include_usage: bool,
) -> None:
    usage = (
        SimpleNamespace(
            prompt_tokens=4,
            completion_tokens=5,
            total_tokens=9,
        )
        if include_usage
        else None
    )
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content="valid output"),
                                finish_reason="stop",
                            )
                        ],
                        usage=usage,
                        model="test-model",
                    )
                )
            )
        ),
        close=AsyncMock(),
    )

    result = asyncio.run(
        provider.generate(
            "Test",
            max_completion_tokens=100,
            temperature=0.2,
        )
    )

    if include_usage:
        assert result.token_usage is not None
        assert result.token_usage.reasoning_tokens is None
    else:
        assert result.token_usage is None


@pytest.mark.parametrize(
    ("model", "expected_reasoning_effort"),
    [
        ("openai/gpt-oss-120b", "low"),
        ("openai/gpt-oss-20b", "low"),
        ("llama-3.3-70b-versatile", None),
    ],
)
def test_reasoning_effort_is_only_sent_for_supported_models(
    model: str,
    expected_reasoning_effort: str | None,
) -> None:
    create = AsyncMock(
        return_value=SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="ok"),
                    finish_reason="stop",
                )
            ],
            usage=None,
            model=model,
        )
    )
    provider = GroqProvider("test-placeholder", model, 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
        close=AsyncMock(),
    )

    asyncio.run(
        provider.generate(
            "Test",
            max_completion_tokens=100,
            temperature=0.2,
            reasoning_effort="low",
        )
    )

    kwargs = create.await_args.kwargs
    if expected_reasoning_effort is None:
        assert "reasoning_effort" not in kwargs
    else:
        assert kwargs["reasoning_effort"] == expected_reasoning_effort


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


def test_empty_choices_are_rejected(caplog: pytest.LogCaptureFixture) -> None:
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

    with caplog.at_level(logging.WARNING, logger="app.providers.groq"):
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
            raise AssertionError(
                "Empty choices did not raise an empty response error"
            )

    log_record = caplog.records[-1]
    assert log_record.choice_count == 0
    assert log_record.message_content_is_null is True
    assert log_record.content_length is None
    assert log_record.requested_completion_tokens == 100
    assert log_record.response_status == "empty_response"


def test_whitespace_content_is_rejected(caplog: pytest.LogCaptureFixture) -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(
                                    content="  \n ",
                                    refusal="sensitive refusal text",
                                    tool_calls=[object(), object()],
                                ),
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

    with caplog.at_level(logging.WARNING, logger="app.providers.groq"):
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
            raise AssertionError(
                "Whitespace content did not raise an empty response error"
            )

    log_record = caplog.records[-1]
    assert log_record.message_content_is_null is False
    assert log_record.content_length == 4
    assert log_record.refusal_present is True
    assert log_record.tool_call_count == 2
    assert log_record.response_status == "empty_response"
    assert "sensitive refusal text" not in caplog.text


@pytest.mark.parametrize(
    ("content", "finish_reason", "expected_error", "expected_status"),
    [
        (None, "length", ProviderIncompleteResponseError, "incomplete_response"),
        (" \n ", "length", ProviderIncompleteResponseError, "incomplete_response"),
        (" \n ", "stop", ProviderEmptyResponseError, "empty_response"),
    ],
)
def test_empty_content_classification_respects_finish_reason(
    content: str | None,
    finish_reason: str,
    expected_error: type[ProviderRequestError],
    expected_status: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = GroqProvider("test-placeholder", "test-model", 30)
    provider._client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content=content),
                                finish_reason=finish_reason,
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

    with caplog.at_level(logging.WARNING, logger="app.providers.groq"):
        with pytest.raises(expected_error):
            asyncio.run(
                provider.generate(
                    "Test",
                    max_completion_tokens=100,
                    temperature=0.2,
                )
            )

    assert caplog.records[-1].response_status == expected_status


def test_incomplete_response_marks_request_as_terminal_for_worker() -> None:
    http_error = _generation_error(
        ProviderIncompleteResponseError("length-limited output")
    )

    assert http_error.status_code == 502
    assert http_error.headers == {
        "X-DocForge-Error-Code": "AI_GENERATION_INCOMPLETE"
    }


@pytest.mark.parametrize("endpoint_name", ["data_dictionary", "code_documentation"])
def test_output_size_violation_is_terminal_422_for_both_endpoints(
    endpoint_name: str,
) -> None:
    output_error = OutputSizeViolationError()
    model_service = SimpleNamespace()
    if endpoint_name == "data_dictionary":
        model_service.generate_data_dictionary = AsyncMock(
            side_effect=output_error
        )
        endpoint = generate_data_dictionary_endpoint
        payload = DataDictionaryRequest(csv_content="name\nAda\n")
    else:
        model_service.generate_code_documentation = AsyncMock(
            side_effect=output_error
        )
        endpoint = generate_code_documentation_endpoint
        payload = CodeDocumentationRequest(source_code="print('safe')")

    with pytest.raises(HTTPException) as raised:
        asyncio.run(endpoint(payload=payload, model_service=model_service))

    assert raised.value.status_code == 422
    assert raised.value.status_code != 502
    assert raised.value.detail == (
        "The generated output exceeded the configured size limit."
    )
    assert raised.value.headers == {
        "X-DocForge-Error-Code": "AI_OUTPUT_SIZE_LIMIT_EXCEEDED"
    }


def test_generic_provider_request_failure_remains_http_502() -> None:
    error = _generation_error(ProviderRequestError("sensitive provider detail"))

    assert error.status_code == 502
    assert error.detail == "The generation provider is temporarily unavailable."
    assert error.headers is None


def test_length_finish_reason_is_incomplete(
    caplog: pytest.LogCaptureFixture,
) -> None:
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
                        usage=SimpleNamespace(
                            prompt_tokens=50,
                            completion_tokens=100,
                            completion_tokens_details=SimpleNamespace(
                                reasoning_tokens=37,
                            ),
                        ),
                        model="test-model",
                    )
                )
            )
        ),
        close=AsyncMock(),
    )

    with caplog.at_level(logging.WARNING, logger="app.providers.groq"):
        with pytest.raises(ProviderIncompleteResponseError) as raised:
            asyncio.run(
                provider.generate(
                    "Test",
                    max_completion_tokens=100,
                    temperature=0.2,
                )
            )

    log_record = caplog.records[-1]
    assert log_record.finish_reason == "length"
    assert log_record.choice_count == 1
    assert log_record.content_length == len("truncated")
    assert log_record.prompt_tokens == 50
    assert log_record.completion_tokens == 100
    assert log_record.reasoning_tokens == 37
    assert log_record.requested_completion_tokens == 100
    assert log_record.response_status == "incomplete_response"
    assert raised.value.completion_tokens == 100
    assert raised.value.reasoning_tokens == 37
    assert raised.value.finish_reason == "length"
    assert "truncated" not in caplog.text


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
    (
        "exception",
        "expected_error",
        "expected_category",
        "expected_status",
        "expected_http_status",
    ),
    [
        (
            AuthenticationError(
                "sensitive authentication response",
                response=_http_error_response(401),
                body={"secret": "provider-body"},
            ),
            ProviderAuthenticationError,
            "authentication",
            401,
            502,
        ),
        (
            RateLimitError(
                "sensitive rate-limit response",
                response=_http_error_response(429),
                body={"secret": "provider-body"},
            ),
            ProviderRateLimitError,
            "rate_limit",
            429,
            502,
        ),
        (
            APITimeoutError(
                request=httpx.Request("POST", "https://example.invalid")
            ),
            ProviderTimeoutError,
            "timeout",
            None,
            502,
        ),
        (
            APIConnectionError(
                request=httpx.Request("POST", "https://example.invalid")
            ),
            ProviderConnectionError,
            "connection",
            None,
            502,
        ),
        (
            BadRequestError(
                "context_length_exceeded: sensitive provider detail",
                response=_http_error_response(400),
                body={"message": "provider-body"},
            ),
            ProviderContextWindowError,
            "context_window",
            400,
            413,
        ),
        (
            RuntimeError(
                "sensitive generic provider response "
                "source=TOP_SECRET password=secret Bearer token"
            ),
            ProviderRequestError,
            "request",
            None,
            502,
        ),
    ],
)
def test_provider_failures_are_classified_and_sanitized(
    exception: Exception,
    expected_error: type[ProviderRequestError],
    expected_category: str,
    expected_status: int | None,
    expected_http_status: int,
    caplog: pytest.LogCaptureFixture,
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
    assert raised.value.__cause__ is exception
    log_record = caplog.records[-1]
    assert log_record.exception_class == type(exception).__name__
    assert log_record.provider_category == expected_category
    assert log_record.http_status == expected_status
    assert raised.value.http_status == expected_status
    assert len(log_record.diagnostic_message) <= 240
    assert f"exception_class={type(exception).__name__}" in log_record.message
    assert f"provider_category={expected_category}" in log_record.message
    assert (
        f"http_status={expected_status if expected_status is not None else 'unavailable'}"
        in log_record.message
    )
    assert f"diagnostic_message={log_record.diagnostic_message}" in log_record.message
    assert "sensitive" not in caplog.text
    assert "provider-body" not in caplog.text
    assert "TOP_SECRET" not in caplog.text
    assert "password=secret" not in caplog.text
    assert "Bearer token" not in caplog.text
    http_error = _generation_error(raised.value)
    assert http_error.status_code == expected_http_status
    assert "sensitive" not in http_error.detail
    assert "provider-body" not in http_error.detail
