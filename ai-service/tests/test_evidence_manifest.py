import pytest

from app.schemas.generation import CodeChunk
from app.services.evidence_manifest import (
    EvidenceIntegrityError,
    EvidenceManifest,
)


def make_chunk(chunk_id: str, start: int = 0, end: int = 10) -> CodeChunk:
    return CodeChunk(
        chunk_id=chunk_id,
        file_name="example.py",
        language="python",
        start_line=1,
        end_line=2,
        start_char=start,
        end_char=end,
        start_column=1,
        end_column=max(0, end),
        source_text="x" * max(0, end - start),
        related_symbols=["Example"],
    )


def test_manifest_is_application_owned_and_immutable() -> None:
    chunks = [make_chunk("chunk-0001"), make_chunk("chunk-0002", 8, 20)]

    manifest = EvidenceManifest(chunks)

    assert manifest.chunk_ids == ("chunk-0001", "chunk-0002")
    assert manifest.references(manifest.chunk_ids)[0]["chunk_id"] == "chunk-0001"


def test_duplicate_chunk_ids_are_rejected() -> None:
    chunks = [make_chunk("chunk-0001"), make_chunk("chunk-0001", 10, 20)]

    with pytest.raises(EvidenceIntegrityError, match="duplicate chunk IDs"):
        EvidenceManifest(chunks)


def test_unknown_and_duplicate_group_ids_are_rejected() -> None:
    manifest = EvidenceManifest([make_chunk("chunk-0001")])

    with pytest.raises(EvidenceIntegrityError, match="unknown chunk ID"):
        manifest.validate_group(["chunk-unknown"])
    with pytest.raises(EvidenceIntegrityError, match="duplicate chunk IDs"):
        manifest.validate_group(["chunk-0001", "chunk-0001"])


def test_parent_union_must_equal_child_union() -> None:
    manifest = EvidenceManifest(
        [
            make_chunk("chunk-0001"),
            make_chunk("chunk-0002", 10, 20),
            make_chunk("chunk-0003", 20, 30),
        ]
    )

    with pytest.raises(EvidenceIntegrityError, match="do not cover"):
        manifest.validate_parent(
            ["chunk-0001", "chunk-0002", "chunk-0003"],
            [["chunk-0001"], ["chunk-0002"]],
        )
