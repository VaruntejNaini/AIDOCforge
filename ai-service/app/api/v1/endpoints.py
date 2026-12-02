from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.providers.base import (
    ProviderConfigurationError,
    ProviderContextWindowError,
    ProviderEmptyResponseError,
    ProviderIncompleteResponseError,
    ProviderRequestError,
    PromptBudgetError,
)
from app.schemas.generation import (
    CodeDocumentationRequest,
    DataDictionaryRequest,
    DataDictionaryResponse,
    CodeDocumentationResponse,
    EvidenceCoverage,
)
from app.services.csv_service import CSVProcessingError
from app.services.code_service import CodeProcessingError
from app.services.model_service import ModelService, OutputSizeViolationError
from app.services.evidence_manifest import EvidenceIntegrityError
router = APIRouter()


def get_model_service(request: Request) -> ModelService:
    service = getattr(request.app.state, "model_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The model service is not initialized.",
        )
    return service


def _generation_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProviderConfigurationError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The generation provider is not configured.",
        )
    if isinstance(exc, ProviderContextWindowError):
        return HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The generation request exceeded the provider context limit.",
        )
    if isinstance(exc, OutputSizeViolationError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The generated output exceeded the configured size limit.",
            headers={
                "X-DocForge-Error-Code": "AI_OUTPUT_SIZE_LIMIT_EXCEEDED",
            },
        )
    if isinstance(exc, ProviderIncompleteResponseError):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The generation provider returned an incomplete response.",
            headers={"X-DocForge-Error-Code": "AI_GENERATION_INCOMPLETE"},
        )
    if isinstance(
        exc,
        ProviderEmptyResponseError,
    ):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The generation provider returned an incomplete response.",
        )
    if isinstance(exc, ProviderRequestError):
        return HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The generation provider is temporarily unavailable.",
        )
    raise exc


@router.post("/generate/data-dictionary", response_model=DataDictionaryResponse)
async def generate_data_dictionary(
    payload: DataDictionaryRequest,
    model_service: ModelService = Depends(get_model_service),
) -> DataDictionaryResponse:
    try:
        profile, result = await model_service.generate_data_dictionary(
            csv_content=payload.csv_content,
            context=payload.context,
        )
    except CSVProcessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except PromptBudgetError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The generation prompt exceeds the configured context budget.",
        ) from exc
    except (ProviderConfigurationError, ProviderRequestError) as exc:
        raise _generation_error(exc) from exc
    return DataDictionaryResponse(profile=profile, data_dictionary=result)


@router.post("/generate/code-documentation", response_model=CodeDocumentationResponse)
async def generate_code_documentation(
    payload: CodeDocumentationRequest,
    model_service: ModelService = Depends(get_model_service),
) -> CodeDocumentationResponse:
    try:
        profile, technical, specification, runbook, evidence_coverage = (
            await model_service.generate_code_documentation(
            source_code=payload.source_code,
            language=payload.language,
            documentation_style=payload.documentation_style,
            file_name=payload.file_name,
            )
        )
    except CodeProcessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except PromptBudgetError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="The generation prompt exceeds the configured context budget.",
        ) from exc
    except EvidenceIntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Source chunk coverage could not be verified.",
        ) from exc
    except (ProviderConfigurationError, ProviderRequestError) as exc:
        raise _generation_error(exc) from exc
    return CodeDocumentationResponse(
        profile=profile,
        technical_documentation=technical,
        technical_specification=specification,
        runbook=runbook,
        result=technical,
        evidence_coverage=evidence_coverage,
    )
