import ast
import re
from dataclasses import dataclass
from bisect import bisect_right

from app.schemas.generation import (
    CodeChunk,
    CodeChunkMetadata,
    SourceCodeProfile,
)


SUPPORTED_LANGUAGES = {"python", "javascript", "typescript", "java"}


class CodeProcessingError(ValueError):
    pass


@dataclass(frozen=True)
class _Range:
    start: int
    end: int
    symbols: tuple[str, ...] = ()


class CodeService:
    def __init__(
        self,
        max_chars: int,
        max_lines: int,
        chunk_size_lines: int,
        overlap_lines: int,
        chunk_max_chars: int = 12_000,
        prompt_overhead_chars: int = 1_500,
    ) -> None:
        if max_chars <= 0:
            raise ValueError("Maximum source characters must be positive.")
        if max_lines <= 0:
            raise ValueError("Maximum source lines must be positive.")
        if chunk_size_lines <= 0:
            raise ValueError("Chunk size must be positive.")
        if overlap_lines < 0:
            raise ValueError("Chunk overlap cannot be negative.")
        if overlap_lines >= chunk_size_lines:
            raise ValueError("Code chunk overlap must be smaller than chunk size.")
        self.max_chars = max_chars
        self.max_lines = max_lines
        self.chunk_size_lines = chunk_size_lines
        self.overlap_lines = overlap_lines
        self.chunk_max_chars = chunk_max_chars
        self.prompt_overhead_chars = prompt_overhead_chars
        self.usable_chunk_chars = max(
            1,
            chunk_max_chars - prompt_overhead_chars,
        )

    def analyze(
        self,
        source_code: str,
        language: str | None = None,
        file_name: str | None = None,
    ) -> tuple[SourceCodeProfile, list[CodeChunk]]:
        if not source_code or not source_code.strip():
            raise CodeProcessingError("Source code is empty.")
        if len(source_code) > self.max_chars:
            raise CodeProcessingError(
                "Source code exceeds the configured character limit."
            )
        if "\x00" in source_code:
            raise CodeProcessingError("Source code contains invalid null characters.")

        lines = source_code.splitlines()
        if not lines:
            raise CodeProcessingError("Source code is empty.")
        if len(lines) > self.max_lines:
            raise CodeProcessingError(
                "Source code exceeds the configured line limit."
            )

        normalized_file_name = file_name or "source"
        normalized_language = self.identify_language(
            language,
            normalized_file_name,
            source_code,
        )

        ranges = self._logical_ranges(lines, normalized_language)
        chunks: list[CodeChunk] = []
        source_parts = source_code.splitlines(keepends=True)
        line_starts: list[int] = []
        offset = 0
        for part in source_parts:
            line_starts.append(offset)
            offset += len(part)
        if (
            source_code
            and source_code.endswith(("\n", "\r"))
            and (not line_starts or line_starts[-1] != len(source_code))
        ):
            line_starts.append(len(source_code))
        if not line_starts:
            line_starts = [0]

        for logical_range in ranges:
            for window_start, window_end in self._line_windows(
                logical_range.start,
                logical_range.end,
            ):
                for split_start, split_end, chunk_text in self._split_window_by_chars(
                    source_code,
                    line_starts,
                    window_start,
                    window_end,
                ):
                    chunk_id = f"chunk-{len(chunks) + 1:04d}"
                    start_char, end_char = split_start, split_end
                    start_line, start_column = self._position_for_offset(
                        line_starts,
                        start_char,
                        end=False,
                        source_code=source_code,
                    )
                    end_line, end_column = self._position_for_offset(
                        line_starts,
                        end_char,
                        end=True,
                        source_code=source_code,
                    )
                    chunks.append(
                        CodeChunk(
                            chunk_id=chunk_id,
                            file_name=normalized_file_name,
                            language=normalized_language,
                            start_line=start_line,
                            end_line=end_line,
                            start_char=start_char,
                            end_char=end_char,
                            start_column=start_column,
                            end_column=end_column,
                            source_text=chunk_text,
                            related_symbols=list(logical_range.symbols),
                        )
                    )

        if not chunks:
            raise CodeProcessingError("Source code could not be chunked.")

        symbol_names = sorted(
            {
                symbol
                for chunk in chunks
                for symbol in chunk.related_symbols
            }
        )
        metadata = [
            CodeChunkMetadata(
                chunk_id=chunk.chunk_id,
                file_name=chunk.file_name,
                language=chunk.language,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                start_column=chunk.start_column,
                end_column=chunk.end_column,
                related_symbols=chunk.related_symbols,
            )
            for chunk in chunks
        ]
        profile = SourceCodeProfile(
            file_name=normalized_file_name,
            language=normalized_language,
            total_lines=len(lines),
            total_characters=len(source_code),
            symbol_count=len(symbol_names),
            symbol_names=symbol_names,
            chunk_count=len(chunks),
            chunks=metadata,
        )
        return profile, chunks

    def identify_language(
        self,
        language: str | None,
        file_name: str,
        source_code: str,
    ) -> str:
        if language:
            normalized = language.strip().lower()
            aliases = {
                "py": "python",
                "js": "javascript",
                "jsx": "javascript",
                "ts": "typescript",
                "tsx": "typescript",
            }
            normalized = aliases.get(normalized, normalized)
            if normalized not in SUPPORTED_LANGUAGES:
                raise CodeProcessingError(
                    f"Unsupported source language: {language.strip()}"
                )
            return normalized

        suffix = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
        suffix_language = {
            "py": "python",
            "js": "javascript",
            "jsx": "javascript",
            "ts": "typescript",
            "tsx": "typescript",
            "java": "java",
        }
        if suffix in suffix_language:
            return suffix_language[suffix]

        if source_code.startswith("#!") and "python" in source_code.splitlines()[0].lower():
            return "python"

        try:
            ast.parse(source_code)
            return "python"
        except SyntaxError:
            pass

        if re.search(r"\b(public\s+)?(class|interface)\s+\w+", source_code):
            if re.search(r"\b(import\s+[\w.]+;|package\s+[\w.]+;)", source_code):
                return "java"

        if re.search(r"\b(interface|enum|type)\s+\w+", source_code):
            return "typescript"
        if re.search(r"\b(import\s+.+from\s+[\"']|require\s*\(|function\s+\w+\s*\()", source_code):
            return "javascript"

        raise CodeProcessingError(
            "Could not identify a supported source language. "
            "Set language explicitly to python, javascript, typescript, or java."
        )

    def _logical_ranges(
        self,
        lines: list[str],
        language: str,
    ) -> list[_Range]:
        if language == "python":
            ranges = self._python_ast_ranges("\n".join(lines), len(lines))
        else:
            ranges = self._fallback_ranges(lines, language)

        ranges = self._fill_line_gaps(ranges, len(lines))
        return ranges

    def _python_ast_ranges(self, source_text: str, total_lines: int) -> list[_Range]:
        try:
            tree = ast.parse(source_text)
        except SyntaxError:
            raise CodeProcessingError(
                "Python source could not be parsed by the Python AST."
            )

        nodes: list[ast.AST] = []
        for node in getattr(tree, "body", []):
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
            ):
                nodes.append(node)

        ranges: list[_Range] = []
        for node in nodes:
            start = getattr(node, "lineno", 1)
            end = getattr(node, "end_lineno", start)
            name = getattr(node, "name", "")
            ranges.append(_Range(start=start, end=end, symbols=(name,) if name else ()))
        if not ranges:
            ranges.append(_Range(start=1, end=total_lines))
        return ranges

    def _fallback_ranges(
        self,
        lines: list[str],
        language: str,
    ) -> list[_Range]:
        patterns = [
            re.compile(r"^\s*(export\s+)?(default\s+)?(async\s+)?function\s+([A-Za-z_$][\w$]*)"),
            re.compile(r"^\s*(export\s+)?(default\s+)?(class|interface|enum|abstract\s+class)\s+([A-Za-z_$][\w$]*)"),
            re.compile(r"^\s*(public\s+|private\s+|protected\s+)?(abstract\s+|final\s+)?(class|interface|enum|record)\s+([A-Za-z_$][\w$]*)"),
            re.compile(r"^\s*(public|private|protected|static|\s)+[\w<>\[\].]+\s+([A-Za-z_$][\w$]*)\s*\("),
        ]
        ranges: list[_Range] = []
        starts: list[tuple[int, str]] = []

        for index, line in enumerate(lines, start=1):
            for pattern in patterns:
                match = pattern.search(line)
                if not match:
                    continue
                groups = [group for group in match.groups() if group]
                symbol = groups[-1] if groups else ""
                if symbol:
                    starts.append((index, symbol))
                break

        if not starts:
            return [_Range(start=1, end=len(lines))]

        starts.sort(key=lambda item: item[0])
        unique_starts: list[tuple[int, str]] = []
        seen_starts: set[int] = set()
        for start, symbol in starts:
            if start not in seen_starts:
                seen_starts.add(start)
                unique_starts.append((start, symbol))

        for position, (start, symbol) in enumerate(unique_starts):
            end = (
                unique_starts[position + 1][0] - 1
                if position + 1 < len(unique_starts)
                else len(lines)
            )
            ranges.append(_Range(start=start, end=end, symbols=(symbol,)))
        return ranges

    @staticmethod
    def _fill_line_gaps(ranges: list[_Range], total_lines: int) -> list[_Range]:
        normalized: list[_Range] = []
        cursor = 1
        ordered = sorted(ranges, key=lambda item: item.start)

        for item in ordered:
            if item.start > cursor:
                normalized.append(_Range(start=cursor, end=item.start - 1))
            if item.end >= cursor:
                normalized.append(
                    _Range(
                        start=max(cursor, item.start),
                        end=item.end,
                        symbols=item.symbols,
                    )
                )
                cursor = item.end + 1

        if cursor <= total_lines:
            normalized.append(_Range(start=cursor, end=total_lines))

        return [item for item in normalized if item.start <= item.end]

    def _line_windows(self, start: int, end: int) -> list[tuple[int, int]]:
        windows: list[tuple[int, int]] = []
        window_start = start
        while window_start <= end:
            window_end = min(window_start + self.chunk_size_lines - 1, end)
            windows.append((window_start, window_end))
            if window_end == end:
                break
            window_start = window_end - self.overlap_lines + 1
        return windows

    def _split_window_by_chars(
        self,
        source_code: str,
        line_starts: list[int],
        start_line: int,
        end_line: int,
    ) -> list[tuple[int, int, str]]:
        """Split an exact source window without normalizing line endings."""
        window_start = line_starts[start_line - 1]
        if end_line <= len(line_starts):
            window_end = (
                line_starts[end_line]
                if end_line < len(line_starts)
                else len(source_code)
            )
        else:
            window_end = len(source_code)

        if window_start >= window_end:
            return [(window_start, window_end, source_code[window_start:window_end])]

        parts: list[tuple[int, int, str]] = []
        offset = window_start
        while offset < window_end:
            char_end = min(offset + self.usable_chunk_chars, window_end)
            parts.append((offset, char_end, source_code[offset:char_end]))
            offset = char_end

        return parts

    @staticmethod
    def _position_for_offset(
        line_starts: list[int],
        offset: int,
        end: bool = False,
        source_code: str | None = None,
    ) -> tuple[int, int]:
        if not line_starts:
            return 1, 1
        if not end:
            if offset <= 0:
                return 1, 1
            if (
                source_code is not None
                and offset == len(source_code)
                and source_code.endswith(("\n", "\r"))
            ):
                line_number = len(source_code.splitlines()) + 1
                return line_number, 1
            line_index = bisect_right(line_starts, offset) - 1
            line_index = max(0, min(line_index, len(line_starts) - 1))
            line_start = line_starts[line_index]
            return line_index + 1, max(1, offset - line_start + 1)

        if offset <= 0:
            return 1, 1

        if (
            source_code is not None
            and offset == len(source_code)
            and source_code.endswith(("\n", "\r"))
        ):
            line_number = len(source_code.splitlines()) + 1
            return line_number, 1

        if offset in line_starts:
            line_index = bisect_right(line_starts, offset) - 1
            line_index = max(0, min(line_index, len(line_starts) - 1))
            line_start = line_starts[line_index]
            return line_index + 1, 1

        line_index = bisect_right(line_starts, offset) - 1
        line_index = max(0, min(line_index, len(line_starts) - 1))
        line_start = line_starts[line_index]
        return line_index + 1, max(1, offset - line_start + 1)
