import pytest
from pydantic import ValidationError

from app.schemas.generation import CodeDocumentationRequest, DataDictionaryRequest


def test_data_dictionary_request_accepts_structured_csv_content() -> None:
    request = DataDictionaryRequest(
        csv_content="name,age\nAda,36",
        context="User records",
    )

    assert request.csv_content.startswith("name,age")


def test_data_dictionary_request_rejects_empty_csv_content() -> None:
    with pytest.raises(ValidationError):
        DataDictionaryRequest(csv_content="")


def test_code_documentation_request_accepts_source_code() -> None:
    request = CodeDocumentationRequest(
        source_code="def add(a, b):\n    return a + b",
        language="python",
        documentation_style="api-reference",
    )

    assert request.language == "python"
