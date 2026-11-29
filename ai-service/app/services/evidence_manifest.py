from dataclasses import dataclass
from typing import Iterable

from app.schemas.generation import CodeChunk


class EvidenceIntegrityError(ValueError):
    pass


@dataclass(frozen=True)
class ManifestEntry:
    chunk_id: str
    file_name: str
    language: str
    start_line: int
    end_line: int
    start_char: int
    end_char: int
    source_char_count: int
    symbol_names: tuple[str, ...]

    def to_reference(self) -> dict[str, object]:
        return {
            "chunk_id": self.chunk_id,
            "file_name": self.file_name,
            "language": self.language,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "start_char": self.start_char,
            "end_char": self.end_char,
            "source_char_count": self.source_char_count,
            "symbols": list(self.symbol_names),
        }


class EvidenceManifest:
    def __init__(self, chunks: Iterable[CodeChunk]) -> None:
        entries: dict[str, ManifestEntry] = {}
        for chunk in chunks:
            if chunk.chunk_id in entries:
                raise EvidenceIntegrityError(
                    "The source chunk manifest contains duplicate chunk IDs."
                )
            entries[chunk.chunk_id] = ManifestEntry(
                chunk_id=chunk.chunk_id,
                file_name=chunk.file_name,
                language=chunk.language,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                source_char_count=max(0, chunk.end_char - chunk.start_char),
                symbol_names=tuple(sorted(set(chunk.related_symbols))),
            )
        self._entries = dict(entries)
        self._immutable_ids = tuple(
            entry.chunk_id
            for entry in sorted(
                entries.values(),
                key=lambda item: (item.start_char, item.end_char, item.chunk_id),
            )
        )

    @property
    def chunk_ids(self) -> tuple[str, ...]:
        return self._immutable_ids

    def validate_group(self, chunk_ids: Iterable[str]) -> tuple[str, ...]:
        unique: list[str] = []
        seen: set[str] = set()
        for chunk_id in chunk_ids:
            if chunk_id not in self._entries:
                raise EvidenceIntegrityError(
                    "An aggregation group contains an unknown chunk ID."
                )
            if chunk_id in seen:
                raise EvidenceIntegrityError(
                    "An aggregation group contains duplicate chunk IDs."
                )
            seen.add(chunk_id)
            unique.append(chunk_id)
        return tuple(unique)

    def validate_parent(
        self,
        parent_ids: Iterable[str],
        child_groups: Iterable[Iterable[str]],
    ) -> tuple[str, ...]:
        parent = set(self.validate_group(parent_ids))
        child_union: set[str] = set()
        for child in child_groups:
            for chunk_id in self.validate_group(child):
                if chunk_id not in parent:
                    raise EvidenceIntegrityError(
                        "A child aggregation contains a chunk outside its parent."
                    )
                child_union.add(chunk_id)
        if child_union != parent:
            raise EvidenceIntegrityError(
                "Child aggregation mappings do not cover their parent."
            )
        return tuple(
            chunk_id
            for chunk_id in self._immutable_ids
            if chunk_id in parent
        )

    def references(self, chunk_ids: Iterable[str]) -> list[dict[str, object]]:
        return [
            self._entries[chunk_id].to_reference()
            for chunk_id in self.validate_group(chunk_ids)
        ]

    def covered_from_mappings(
        self,
        mappings: Iterable[Iterable[str]],
    ) -> tuple[str, ...]:
        covered: set[str] = set()
        for mapping in mappings:
            covered.update(self.validate_group(mapping))
        return tuple(
            chunk_id
            for chunk_id in self._immutable_ids
            if chunk_id in covered
        )

    def missing_ids(self, covered_ids: Iterable[str]) -> tuple[str, ...]:
        covered = set(self.validate_group(covered_ids))
        return tuple(
            chunk_id
            for chunk_id in self._immutable_ids
            if chunk_id not in covered
        )
