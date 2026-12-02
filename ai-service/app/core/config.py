from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    host: str = "0.0.0.0"
    port: int = 8000
    environment: str = "development"
    groq_api_key: str | None = None
    groq_model: str
    request_timeout_seconds: float = Field(default=90.0, gt=0)
    max_completion_tokens: int = Field(default=4096, gt=0)
    min_completion_tokens: int = Field(default=256, gt=0)
    max_completion_budget_escalations: int = Field(default=2, ge=0)
    completion_budget_escalation_factor: float = Field(default=1.5, gt=1)
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_csv_size_chars: int = Field(default=2_000_000, gt=0)
    max_csv_rows: int = Field(default=100_000, gt=0)
    max_csv_columns: int = Field(default=500, gt=0)
    csv_sample_limit: int = Field(default=5, gt=0)
    max_source_chars: int = Field(default=2_000_000, gt=0)
    max_source_lines: int = Field(default=50_000, gt=0)
    code_chunk_size_lines: int = Field(default=400, gt=0)
    code_chunk_overlap_lines: int = Field(default=40, ge=0)
    code_chunk_max_chars: int = Field(default=12_000, gt=0)
    code_prompt_overhead_chars: int = Field(default=1_500, gt=0)
    code_aggregation_group_chars: int = Field(default=12_000, gt=0)
    code_synthesis_context_chars: int = Field(default=18_000, gt=0)
    code_context_window_estimate_tokens: int = Field(default=32_768, gt=0)
    code_estimated_chars_per_token: int = Field(default=4, gt=0)
    code_prompt_safety_margin: float = Field(default=1.25, gt=1)
    code_chunk_output_chars: int = Field(default=4_000, gt=0)
    code_aggregation_output_chars: int = Field(default=4_000, gt=0)
    code_synthesis_output_chars: int = Field(default=8_000, gt=0)
    data_dictionary_output_chars: int = Field(default=12_000, gt=0)
    code_chunk_min_split_chars: int = Field(default=512, gt=0)
    code_chunk_max_split_depth: int = Field(default=5, ge=0)

    @field_validator("groq_model", mode="before")
    @classmethod
    def require_groq_model(cls, value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("GROQ_MODEL must be configured.")
        return value.strip()

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
