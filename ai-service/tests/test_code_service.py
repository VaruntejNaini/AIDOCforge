import pytest

from app.services.code_service import CodeProcessingError, CodeService


@pytest.fixture
def code_service() -> CodeService:
    return CodeService(
        max_chars=100_000,
        max_lines=5_000,
        chunk_size_lines=40,
        overlap_lines=5,
    )


def test_python_function_and_class_chunking(code_service: CodeService) -> None:
    source = """class Greeter:
    def greet(self, name):
        return f\"Hello {name}\"


def add(a, b):
    return a + b
"""
    profile, chunks = code_service.analyze(source, "python", "example.py")

    assert profile.language == "python"
    assert profile.total_lines == 7
    assert "Greeter" in profile.symbol_names
    assert "greet" not in profile.symbol_names
    assert "add" in profile.symbol_names
    assert chunks[0].start_line == 1


def test_javascript_fallback_detects_functions(code_service: CodeService) -> None:
    source = """export function calculate(a, b) {
  return a + b;
}

export class Example {
  run() {}
}
"""
    profile, chunks = code_service.analyze(source, "javascript", "example.js")

    assert profile.language == "javascript"
    assert "calculate" in profile.symbol_names
    assert "Example" in profile.symbol_names
    assert len(chunks) >= 1


def test_typescript_fallback_detects_symbols(code_service: CodeService) -> None:
    source = """export interface User {
  id: string;
}

export function loadUser(id: string): User {
  return { id };
}
"""
    profile, chunks = code_service.analyze(source, "typescript", "example.ts")

    assert profile.language == "typescript"
    assert "User" in profile.symbol_names
    assert "loadUser" in profile.symbol_names
    assert len(chunks) >= 1


def test_java_fallback_detects_classes_and_methods(code_service: CodeService) -> None:
    source = """public class Example {
  public int add(int a, int b) {
    return a + b;
  }
}
"""
    profile, chunks = code_service.analyze(source, "java", "Example.java")

    assert profile.language == "java"
    assert "Example" in profile.symbol_names
    assert "add" in profile.symbol_names


def test_empty_source_is_rejected(code_service: CodeService) -> None:
    with pytest.raises(CodeProcessingError, match="empty"):
        code_service.analyze("   ", "python", "empty.py")


def test_unsupported_language_is_rejected(code_service: CodeService) -> None:
    with pytest.raises(CodeProcessingError, match="Unsupported"):
        code_service.analyze("puts 'hello'", "ruby", "example.rb")


def test_source_character_limit_is_enforced() -> None:
    small_service = CodeService(10, 500, 40, 5)
    with pytest.raises(CodeProcessingError, match="character limit"):
        small_service.analyze("print('too much source')", "python", "example.py")


def test_source_line_limit_is_enforced() -> None:
    small_service = CodeService(100_000, 2, 40, 5)
    with pytest.raises(CodeProcessingError, match="line limit"):
        small_service.analyze("a=1\nb=2\nc=3\n", "python", "example.py")


def test_large_individual_function_is_split(code_service: CodeService) -> None:
    body = "\n".join(f"    x_{index} = {index}" for index in range(100))
    source = "def large_function():\n" + body + "\n"

    profile, chunks = code_service.analyze(source, "python", "large.py")

    assert profile.symbol_names == ["large_function"]
    assert len(chunks) > 1
    assert chunks[0].start_line == 1
    expected_end_line = len(source.splitlines()) + (
        1 if source.endswith(("\n", "\r")) else 0
    )
    assert chunks[-1].end_line == expected_end_line


def test_chunk_order_and_line_accuracy(code_service: CodeService) -> None:
    source = "\n".join(f"value_{index} = {index}" for index in range(100))

    profile, chunks = code_service.analyze(source, "python", "lines.py")

    assert [chunk.start_line for chunk in chunks] == sorted(
        chunk.start_line for chunk in chunks
    )
    for chunk in chunks:
        assert chunk.source_text == source[chunk.start_char:chunk.end_char]
    assert profile.chunk_count == len(chunks)


def test_overlap_repeats_configured_line_window(code_service: CodeService) -> None:
    source = "\n".join(f"x{index} = {index}" for index in range(80))

    _, chunks = code_service.analyze(source, "python", "overlap.py")

    assert len(chunks) >= 2
    overlap_lines = set(range(chunks[0].start_line, chunks[0].end_line + 1))
    overlap_lines &= set(range(chunks[1].start_line, chunks[1].end_line + 1))
    assert len(overlap_lines) >= 5


def test_no_source_line_is_lost_across_chunks(code_service: CodeService) -> None:
    source = "\n".join(f"line_{index}" for index in range(120))

    profile, chunks = code_service.analyze(source, "python", "complete.txt")
    covered = {
        line_number
        for chunk in chunks
        for line_number in range(chunk.start_line, chunk.end_line + 1)
    }

    assert covered == set(range(1, profile.total_lines + 1))


def test_extremely_long_single_line_is_character_splitted() -> None:
    service = CodeService(
        max_chars=100_000,
        max_lines=5_000,
        chunk_size_lines=40,
        overlap_lines=5,
        chunk_max_chars=200,
        prompt_overhead_chars=50,
    )
    source = "x = '" + ("A" * 10_000) + "'"

    profile, chunks = service.analyze(source, "python", "long.py")
    assert len(chunks) > 1
    assert all(len(chunk.source_text) <= 150 for chunk in chunks)
    assert _reconstruct_exact_source(source, chunks) == source


def _reconstruct_exact_source(source: str, chunks) -> str:
    cursor = 0
    reconstructed = []
    for chunk in sorted(chunks, key=lambda item: item.start_char):
        if chunk.start_char > cursor:
            raise AssertionError("Source reconstruction gap detected")
        if chunk.end_char <= cursor:
            continue
        reconstructed.append(source[cursor:chunk.end_char])
        cursor = chunk.end_char
    if cursor != len(source):
        raise AssertionError("Source reconstruction ended before the source")
    return "".join(reconstructed)


@pytest.mark.parametrize(
    "source",
    [
        "print('lf')\nprint('done')",
        "print('lf')\nprint('done')\n",
        "print('crlf')\r\nprint('done')\r\n",
        "print('mixed')\r\nprint('done')\n",
        "print('blank')\n\n\n",
        "name = 'Jos\u00e9'\nprint(name)\n",
        "x = '" + ("A" * 5000) + "'",
    ],
)
def test_exact_source_reconstruction(code_service: CodeService, source: str) -> None:
    _, chunks = code_service.analyze(source, "python", "exact.py")

    assert _reconstruct_exact_source(source, chunks) == source
    for chunk in chunks:
        assert chunk.end_char >= chunk.start_char
        assert chunk.source_text == source[chunk.start_char:chunk.end_char]
        assert chunk.start_column >= 1
        assert chunk.end_column >= 0


@pytest.mark.parametrize(
    ("source", "offset", "end", "expected"),
    [
        ("a\nb", 0, False, (1, 1)),
        ("a\nb", 1, True, (1, 2)),
        ("a\nb", 2, True, (2, 1)),
        ("a\nb", 3, True, (2, 2)),
        ("a\n", 1, True, (1, 2)),
        ("a\n", 2, True, (2, 1)),
        ("a\r\nb", 1, True, (1, 2)),
        ("a\r\nb", 2, True, (1, 3)),
        ("a\r\nb", 3, True, (2, 1)),
        ("a\r\nb", 4, True, (2, 2)),
        ("你好\n", 1, True, (1, 2)),
        ("你好\n", 2, True, (1, 3)),
        ("你好\n", 3, True, (2, 1)),
        ("你好", 1, True, (1, 2)),
        ("你好", 2, True, (1, 3)),
        ("a\r\nb\rc\n", 3, True, (2, 1)),
        ("a\r\nb\rc\n", 4, True, (2, 2)),
        ("", 0, True, (1, 1)),
        ("", 0, False, (1, 1)),
    ],
)
def test_exclusive_end_positions(source, offset, end, expected) -> None:
    line_starts = []
    pos = 0
    for part in source.splitlines(keepends=True):
        line_starts.append(pos)
        pos += len(part)
    if not line_starts:
        line_starts = [0]

    actual = CodeService._position_for_offset(
        line_starts,
        offset,
        end=end,
        source_code=source,
    )
    assert actual == expected


@pytest.mark.parametrize(
    ("source", "start_offset", "end_offset", "start_expected", "end_expected"),
    [
        ("", 0, 0, (1, 1), (1, 1)),
        ("a\n", 2, 2, (2, 1), (2, 1)),
        ("a\r\nb", 3, 3, (2, 1), (2, 1)),
        ("a\r\nb", 4, 4, (2, 2), (2, 2)),
        ("a\nb\r\nc", 5, 5, (3, 1), (3, 1)),
        ("你好\r\n世界", 2, 2, (1, 3), (1, 3)),
        ("你好\r\n世界", 4, 4, (2, 1), (2, 1)),
    ],
)
def test_empty_ranges_and_eof_positions(
    source: str,
    start_offset: int,
    end_offset: int,
    start_expected: tuple[int, int],
    end_expected: tuple[int, int],
) -> None:
    line_starts = []
    pos = 0
    for part in source.splitlines(keepends=True):
        line_starts.append(pos)
        pos += len(part)
    if not line_starts:
        line_starts = [0]

    assert CodeService._position_for_offset(
        line_starts,
        start_offset,
        end=False,
        source_code=source,
    ) == start_expected
    assert CodeService._position_for_offset(
        line_starts,
        end_offset,
        end=True,
        source_code=source,
    ) == end_expected


def test_reconstruction_detects_missing_duplicate_and_order_errors(
    code_service: CodeService,
) -> None:
    source = "first\r\nsecond\n"
    _, chunks = code_service.analyze(source, "python", "ranges.py")
    ordered = sorted(chunks, key=lambda chunk: chunk.start_char)

    covered = [False] * len(source)
    for chunk in ordered:
        assert chunk.start_char <= chunk.end_char
        for index in range(chunk.start_char, chunk.end_char):
            assert 0 <= index < len(source)
            covered[index] = True

    assert all(covered)

    canonical = []
    cursor = 0
    for chunk in ordered:
        if chunk.start_char > cursor:
            raise AssertionError("Missing character range")
        if chunk.start_char < cursor:
            if chunk.end_char <= cursor:
                continue
        canonical.append(source[max(cursor, chunk.start_char):chunk.end_char])
        cursor = max(cursor, chunk.end_char)
    assert "".join(canonical) == source

    out_of_order = list(reversed(ordered))
    if len(out_of_order) > 1:
        assert all(
            out_of_order[index].start_char
            >= out_of_order[index - 1].start_char
            for index in range(1, len(out_of_order))
        ) is False


def test_overlap_is_explicit_and_canonical_reconstruction_is_exact() -> None:
    source = ("abcdefghij\n" * 20)
    service = CodeService(
        max_chars=100_000,
        max_lines=5_000,
        chunk_size_lines=3,
        overlap_lines=1,
        chunk_max_chars=15,
        prompt_overhead_chars=5,
    )

    profile, chunks = service.analyze(source, "python", "overlap.py")
    counts = [0] * len(source)
    intervals: list[tuple[int, int]] = []
    for chunk in sorted(chunks, key=lambda item: item.start_char):
        assert chunk.start_char >= 0
        assert chunk.end_char <= len(source)
        assert chunk.source_text == source[chunk.start_char:chunk.end_char]
        intervals.append((chunk.start_char, chunk.end_char))
        for index in range(chunk.start_char, chunk.end_char):
            counts[index] += 1

    assert all(count > 0 for count in counts)
    assert any(count > 1 for count in counts)

    canonical = bytearray()
    cursor = 0
    for start, end in sorted(set(intervals)):
        if start > cursor:
            raise AssertionError("Missing source range")
        if end <= cursor:
            continue
        canonical.extend(source[cursor:end].encode("utf-8"))
        cursor = end
    assert canonical.decode("utf-8") == source
    assert profile.total_characters == len(source)
