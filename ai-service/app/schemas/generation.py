from pydantic import BaseModel, Field

from app.providers.base import NormalizedLLMResponse


class DataDictionaryRequest(BaseModel):
    csv_content: str = Field(min_length=1, max_length=2_000_000)
    context: str | None = Field(default=None, max_length=10_000)


class CodeDocumentationRequest(BaseModel):
    source_code: str = Field(min_length=1, max_length=2_000_000)
    language: str | None = Field(default=None, max_length=50)
    documentation_style: str = Field(default="overview", max_length=50)
    file_name: str | None = Field(default=None, max_length=255)


class GenerationResponse(BaseModel):
    result: NormalizedLLMResponse


class NumericColumnProfile(BaseModel):
    count: int = Field(ge=0)
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None


class ColumnProfile(BaseModel):
    name: str
    data_type: str
    missing_count: int = Field(ge=0)
    missing_percentage: float = Field(ge=0, le=100)
    unique_count: int = Field(ge=0)
    numeric: NumericColumnProfile | None = None


class DatasetProfile(BaseModel):
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    duplicate_row_count: int = Field(ge=0)
    columns: list[ColumnProfile]


class DataDictionaryResponse(BaseModel):
    profile: DatasetProfile
    data_dictionary: NormalizedLLMResponse


class CodeChunk(BaseModel):
    chunk_id: str
    file_name: str
    language: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    start_column: int = Field(ge=1)
    end_column: int = Field(ge=0)
    source_text: str
    related_symbols: list[str] = Field(default_factory=list)


class CodeChunkMetadata(BaseModel):
    chunk_id: str
    file_name: str
    language: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=0)
    start_column: int = Field(ge=1)
    end_column: int = Field(ge=0)
    related_symbols: list[str] = Field(default_factory=list)


class SourceCodeProfile(BaseModel):
    file_name: str
    language: str
    total_lines: int = Field(ge=1)
    total_characters: int = Field(ge=1)
    symbol_count: int = Field(ge=0)
    symbol_names: list[str] = Field(default_factory=list)
    chunk_count: int = Field(ge=1)
    chunks: list[CodeChunkMetadata] = Field(default_factory=list)
    omitted_symbol_count: int = Field(default=0, ge=0)
    omitted_chunk_reference_count: int = Field(default=0, ge=0)
    completeness_status: str = "complete"
    covered_chunk_ids: list[str] = Field(default_factory=list)
    missing_chunk_ids: list[str] = Field(default_factory=list)


class EvidenceCoverage(BaseModel):
    expected_chunk_ids: list[str]
    covered_chunk_ids: list[str]
    missing_chunk_ids: list[str] = Field(default_factory=list)
    complete: bool = False


class CodeDocumentationResponse(BaseModel):
    profile: SourceCodeProfile
    technical_documentation: NormalizedLLMResponse
    technical_specification: NormalizedLLMResponse
    runbook: NormalizedLLMResponse
    result: NormalizedLLMResponse
    evidence_coverage: EvidenceCoverage
