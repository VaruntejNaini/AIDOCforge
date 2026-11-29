import pytest

from app.services.csv_service import CSVProcessingError, CSVService


@pytest.fixture
def csv_service() -> CSVService:
    return CSVService(
        max_size_chars=100_000,
        max_rows=10_000,
        max_columns=100,
    )


def test_valid_csv_profile(csv_service: CSVService) -> None:
    profile = csv_service.profile("name,age\nAda,36\nGrace,85\n")

    assert profile.row_count == 2
    assert profile.column_count == 2
    assert [column.name for column in profile.columns] == ["name", "age"]


def test_missing_values_are_counted(csv_service: CSVService) -> None:
    profile = csv_service.profile("name,age\nAda,36\nGrace,\n")

    age = next(column for column in profile.columns if column.name == "age")
    assert age.missing_count == 1
    assert age.missing_percentage == 50.0


def test_numeric_statistics_are_calculated(csv_service: CSVService) -> None:
    profile = csv_service.profile("score\n10\n20\n30\n")

    score = profile.columns[0]
    assert score.data_type == "numeric"
    assert score.numeric is not None
    assert score.numeric.min == 10
    assert score.numeric.max == 30
    assert score.numeric.mean == 20


def test_duplicate_rows_are_counted(csv_service: CSVService) -> None:
    profile = csv_service.profile("name,age\nAda,36\nAda,36\nGrace,85\n")

    assert profile.duplicate_row_count == 2


@pytest.mark.parametrize(
    "csv_content",
    [
        "",
        "   ",
        "name,age\nAda\n",
        "name,name\nAda,36\n",
        "name,age\nAda,\"unterminated\n",
        ",age\nAda,36\n",
    ],
)
def test_invalid_csv_structures_are_rejected(
    csv_service: CSVService,
    csv_content: str,
) -> None:
    with pytest.raises(CSVProcessingError):
        csv_service.profile(csv_content)


def test_high_cardinality_column_has_limited_metadata(csv_service: CSVService) -> None:
    csv_content = "id\n" + "\n".join(str(number) for number in range(200))

    profile = csv_service.profile(csv_content)

    assert profile.columns[0].unique_count == 200
    assert profile.columns[0].numeric is not None
    assert not hasattr(profile.columns[0], "examples")


def test_empty_dataset_is_rejected(csv_service: CSVService) -> None:
    with pytest.raises(CSVProcessingError, match="no data rows"):
        csv_service.profile("name,age\n")


def test_dataset_size_limits_are_enforced() -> None:
    small_service = CSVService(
        max_size_chars=10,
        max_rows=10,
        max_columns=2,
    )
    with pytest.raises(CSVProcessingError, match="size limit"):
        small_service.profile("name,age\nAda,36\n")


def test_row_limit_is_enforced() -> None:
    small_service = CSVService(
        max_size_chars=100_000,
        max_rows=2,
        max_columns=10,
    )
    with pytest.raises(CSVProcessingError, match="row limit"):
        small_service.profile("id\n1\n2\n3\n")


def test_column_limit_is_enforced() -> None:
    small_service = CSVService(
        max_size_chars=100_000,
        max_rows=10,
        max_columns=2,
    )
    with pytest.raises(CSVProcessingError, match="column limit"):
        small_service.profile("one,two,three\n1,2,3\n")
