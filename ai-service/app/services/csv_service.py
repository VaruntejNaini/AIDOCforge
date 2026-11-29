import csv
import math
from io import StringIO

import pandas as pd

from app.schemas.generation import (
    ColumnProfile,
    DatasetProfile,
    NumericColumnProfile,
)


class CSVProcessingError(ValueError):
    pass


class CSVService:
    def __init__(
        self,
        max_size_chars: int,
        max_rows: int,
        max_columns: int,
    ) -> None:
        self.max_size_chars = max_size_chars
        self.max_rows = max_rows
        self.max_columns = max_columns

    def profile(self, csv_content: str) -> DatasetProfile:
        if not csv_content or not csv_content.strip():
            raise CSVProcessingError("CSV content is empty.")
        if len(csv_content) > self.max_size_chars:
            raise CSVProcessingError("CSV content exceeds the configured size limit.")
        if "\x00" in csv_content:
            raise CSVProcessingError("CSV content contains invalid null characters.")

        reader = csv.reader(StringIO(csv_content), strict=True)
        try:
            header = next(reader)
            row_count = 0
            expected_width = len(header)
            for row in reader:
                row_count += 1
                if len(row) != expected_width:
                    raise CSVProcessingError(
                        "CSV rows do not match the number of header columns."
                    )
                if row_count > self.max_rows:
                    raise CSVProcessingError(
                        "CSV exceeds the configured row limit."
                    )
        except (csv.Error, StopIteration) as exc:
            raise CSVProcessingError("CSV is malformed or could not be parsed.") from exc

        if not header:
            raise CSVProcessingError("CSV header is missing.")

        names = [name.strip() for name in header]
        if any(not name for name in names):
            raise CSVProcessingError("CSV contains a blank column name.")
        if len(set(names)) != len(names):
            raise CSVProcessingError("CSV contains duplicate column names.")
        if len(names) > self.max_columns:
            raise CSVProcessingError("CSV exceeds the configured column limit.")

        try:
            frame = pd.read_csv(
                StringIO(csv_content),
                dtype=str,
                na_filter=True,
                nrows=self.max_rows,
            )
        except (
            pd.errors.ParserError,
            pd.errors.EmptyDataError,
            UnicodeDecodeError,
            ValueError,
            OverflowError,
        ) as exc:
            raise CSVProcessingError("CSV is malformed or could not be parsed.") from exc

        if frame.shape[1] != expected_width:
            raise CSVProcessingError("CSV contains an invalid column structure.")
        if frame.shape[0] == 0:
            raise CSVProcessingError("CSV has a header but no data rows.")

        frame.columns = names

        column_profiles: list[ColumnProfile] = []
        for name in names:
            series = frame[name]
            numeric_series = pd.to_numeric(series, errors="coerce")
            numeric_count = int(numeric_series.notna().sum())
            missing_count = int(series.isna().sum())
            missing_percentage = (
                float(missing_count / len(series) * 100) if len(series) else 0.0
            )

            numeric_profile: NumericColumnProfile | None = None
            if numeric_count > 0 and numeric_count == len(series.dropna()):
                valid_numbers = numeric_series.dropna()
                std_value = float(valid_numbers.std()) if len(valid_numbers) > 1 else 0.0
                numeric_profile = NumericColumnProfile(
                    count=len(valid_numbers),
                    min=self._finite_float(valid_numbers.min()),
                    max=self._finite_float(valid_numbers.max()),
                    mean=self._finite_float(valid_numbers.mean()),
                    median=self._finite_float(valid_numbers.median()),
                    std=self._finite_float(std_value),
                )
                data_type = "numeric"
            else:
                inferred_type = pd.api.types.infer_dtype(series.dropna(), skipna=True)
                normalized_values = {
                    str(value).strip().lower()
                    for value in series.dropna()
                }
                if normalized_values and normalized_values <= {
                    "true",
                    "false",
                    "t",
                    "f",
                    "yes",
                    "no",
                    "y",
                    "n",
                }:
                    data_type = "boolean"
                else:
                    data_type = self._map_pandas_type(inferred_type)

            column_profiles.append(
                ColumnProfile(
                    name=name,
                    data_type=data_type,
                    missing_count=missing_count,
                    missing_percentage=round(missing_percentage, 4),
                    unique_count=int(series.nunique(dropna=True)),
                    numeric=numeric_profile,
                )
            )

        return DatasetProfile(
            row_count=int(frame.shape[0]),
            column_count=int(frame.shape[1]),
            duplicate_row_count=int(frame.duplicated(keep=False).sum()),
            columns=column_profiles,
        )

    @staticmethod
    def _finite_float(value: float) -> float | None:
        converted = float(value)
        return converted if math.isfinite(converted) else None

    @staticmethod
    def _map_pandas_type(inferred_type: str) -> str:
        mappings = {
            "boolean": "boolean",
            "datetime64": "datetime",
            "datetime": "datetime",
            "string": "string",
            "unicode": "string",
            "bytes": "string",
            "mixed": "mixed",
        }
        return mappings.get(inferred_type, "categorical")
