import pytest

import chunkscope
from chunkscope.analyze import UNASSIGNED, segments

from conftest import fixed_size


def test_full_coverage_and_overlaps(guide):
    result = chunkscope.analyze(fixed_size(guide, 300, overlap=50), source=guide)
    doc = result.documents[0]
    assert doc.coverage == 1.0
    assert doc.gaps == []
    assert len(doc.overlaps) == len(doc.chunks) - 1
    assert all(chunk.status == "exact" and chunk.offsets_provided for chunk in doc.chunks)


def test_segments_partition_the_source(guide):
    result = chunkscope.analyze(fixed_size(guide, 300, overlap=50), source=guide)
    runs = segments(result.documents[0])
    assert runs[0][0] == 0 and runs[-1][1] == len(guide)
    assert all(a[1] == b[0] for a, b in zip(runs, runs[1:]))
    assert any(len(active) == 2 for _, _, active in runs)


def test_size_defaults_to_characters_and_accepts_a_counter():
    assert chunkscope.analyze(["one two three"]).size_unit == "chars"
    result = chunkscope.analyze(["one two three"], token_counter=lambda t: len(t.split()))
    assert (result.size_unit, result.chunks[0].size) == ("tokens", 3)


def test_counter_must_return_int():
    with pytest.raises(TypeError, match="int"):
        chunkscope.analyze(["x"], token_counter=lambda t: "3")


def test_tokenizer_object_with_encode():
    class Encoding:
        def encode(self, text):
            return text.split()

        def decode(self, ids):
            return " ".join(ids)

    assert chunkscope.analyze(["a b c d"], token_counter=Encoding()).chunks[0].size == 4


def test_without_source_chunks_are_listed_not_placed():
    result = chunkscope.analyze(["a", "b"])
    doc = result.documents[0]
    assert [c.status for c in doc.chunks] == ["no_source", "no_source"]
    assert doc.coverage is None
    assert {i.code for i in doc.issues} == {"no_source"}


def test_chunks_are_grouped_by_document_id():
    chunks = [{"text": "A1", "doc_id": "a.md"}, {"text": "B1", "doc_id": "docs/b.md"}, {"text": "A2", "doc_id": "a.md"}]
    result = chunkscope.analyze(chunks, sources={"a.md": "A1 A2", "b.md": "B1"})
    assert [(d.id, len(d.chunks)) for d in result.documents] == [("a.md", 2), ("b.md", 1)]  # b matched by file name
    assert all(c.status == "exact" for c in result.chunks)


def test_unmatched_document_ids_are_kept_aside():
    result = chunkscope.analyze([{"text": "Z", "doc_id": "z.md"}], sources={"a.md": "A", "b.md": "B"})
    assert result.documents[-1].id == UNASSIGNED
    assert {i.code for i in result.documents[0].issues} == {"no_chunks", "gaps"}


def test_nested_lists_pair_with_sources_by_position():
    result = chunkscope.analyze([["A1", "A2"], ["B1"]], sources=["A1 A2", "B1"])
    assert [len(d.chunks) for d in result.documents] == [2, 1]
    with pytest.raises(ValueError, match="paired by position"):
        chunkscope.analyze([["A"], ["B"]], sources=["A"])


def test_source_and_sources_are_exclusive():
    with pytest.raises(ValueError):
        chunkscope.analyze(["a"], source="a", sources={"x": "a"})


def test_single_string_is_rejected():
    with pytest.raises(TypeError):
        chunkscope.analyze("not a list")


def test_summary(guide):
    result = chunkscope.analyze(fixed_size(guide, 400), source=guide, max_tokens=300)
    summary = result.summary()
    assert summary["chunks"] == len(result.chunks)
    assert summary["over_limit"] == sum(c.size > 300 for c in result.chunks)
    assert summary["coverage"] == 1.0
