from dataclasses import dataclass, field
from typing import Any

import pytest

from chunkscope.adapters import detect, to_chunk, to_sources


# Fakes with the same attribute names as the real framework objects.
@dataclass
class LangChainDoc:
    page_content: str
    metadata: dict = field(default_factory=dict)
    id: Any = None


@dataclass
class LlamaNode:
    text: str
    start_char_idx: Any = None
    end_char_idx: Any = None
    node_id: str = "n1"
    ref_doc_id: Any = None
    metadata: dict = field(default_factory=dict)
    relationships: dict = field(default_factory=dict)

    def get_content(self) -> str:
        return self.text


@dataclass
class HaystackDoc:
    content: str
    meta: dict = field(default_factory=dict)
    id: str = "h1"


@dataclass
class ChonkieChunk:
    text: str
    start_index: int
    end_index: int
    token_count: int = 0
    metadata: dict = field(default_factory=dict)


@dataclass
class DoclingMeta:
    headings: list
    doc_items: list = field(default_factory=list)
    origin: Any = None


@dataclass
class DoclingChunk:
    text: str
    meta: DoclingMeta


class UnstructuredMeta:
    def __init__(self, **values):
        self.values = values

    def to_dict(self):
        return dict(self.values)


@dataclass
class UnstructuredElement:
    text: str
    metadata: UnstructuredMeta
    category: str = "CompositeElement"


def test_detects_each_framework():
    assert detect("x") == "text"
    assert detect({"text": "x"}) == "dict"
    assert detect(LangChainDoc("x")) == "langchain"
    assert detect(LlamaNode("x")) == "llamaindex"
    assert detect(HaystackDoc("x")) == "haystack"
    assert detect(ChonkieChunk("x", 0, 1)) == "chonkie"
    assert detect(DoclingChunk("x", DoclingMeta(["H"]))) == "docling"
    assert detect(UnstructuredElement("x", UnstructuredMeta(filename="a.pdf"))) == "unstructured"


def test_unknown_type_explains_what_is_supported():
    with pytest.raises(TypeError, match="supported framework"):
        detect(42)


def test_langchain_start_index_and_document_key():
    chunk, name = to_chunk(LangChainDoc("hello", {"source": "a.pdf", "page": 2, "start_index": 10}))
    assert name == "langchain"
    assert (chunk.start, chunk.end) == (10, 15)
    assert chunk.doc_id == "a.pdf#page=2"


def test_langchain_without_start_index_has_no_offsets():
    chunk, _ = to_chunk(LangChainDoc("hello", {"source": "a.md"}))
    assert chunk.start is None and chunk.doc_id == "a.md"


def test_llamaindex_offsets_reference_and_parent():
    class Rel:
        node_id = "parent-1"

    node = LlamaNode("hello", 3, 8, ref_doc_id="doc-1", relationships={"NodeRelationship.PARENT": Rel()})
    chunk, _ = to_chunk(node)
    assert (chunk.start, chunk.end, chunk.doc_id, chunk.parent_id) == (3, 8, "doc-1", "parent-1")


def test_haystack_split_idx_start():
    chunk, _ = to_chunk(HaystackDoc("hello", {"split_idx_start": 4, "source_id": "s"}))
    assert (chunk.start, chunk.end, chunk.doc_id) == (4, 9, "s")


def test_chonkie_offsets_and_token_count():
    chunk, _ = to_chunk(ChonkieChunk("hello", 1, 6, token_count=2))
    assert (chunk.start, chunk.end) == (1, 6)
    assert chunk.metadata["token_count"] == 2


def test_docling_headings_pages_and_filename():
    @dataclass
    class Prov:
        page_no: int

    @dataclass
    class Item:
        prov: list

    @dataclass
    class Origin:
        filename: str

    chunk, _ = to_chunk(DoclingChunk("x", DoclingMeta(["Intro"], [Item([Prov(3), Prov(2)])], Origin("r.pdf"))))
    assert chunk.metadata == {"headings": ["Intro"], "pages": [2, 3], "filename": "r.pdf"}
    assert chunk.doc_id == "r.pdf"


def test_unstructured_metadata_and_filename():
    chunk, _ = to_chunk(UnstructuredElement("x", UnstructuredMeta(filename="r.pdf", page_number=1, orig_elements="...")))
    assert chunk.doc_id == "r.pdf"
    assert chunk.metadata == {"filename": "r.pdf", "page_number": 1, "category": "CompositeElement"}


def test_dict_aliases_and_extra_fields_become_metadata():
    chunk, _ = to_chunk({"content": "x", "start_index": 2, "end_index": 3, "doc_id": "d", "section": "Intro"})
    assert (chunk.text, chunk.start, chunk.end, chunk.doc_id) == ("x", 2, 3, "d")
    assert chunk.metadata == {"section": "Intro"}


def test_dict_without_text_is_rejected():
    with pytest.raises(ValueError, match="no text"):
        to_chunk({"start": 1})


def test_explicit_framework_overrides_detection():
    chunk, name = to_chunk({"text": "x"}, framework="dict")
    assert name == "dict"
    with pytest.raises(ValueError, match="Unknown framework"):
        to_chunk("x", framework="nope")


def test_sources_from_mapping_strings_and_framework_documents():
    assert [d.id for d in to_sources({"a.md": "A"})] == ["a.md"]
    assert [d.id for d in to_sources(["A", "B"])] == ["document 1", "document 2"]
    docs = to_sources([LangChainDoc("A", {"source": "a.md"}), HaystackDoc("B", id="h-9")])
    assert [(d.id, d.text) for d in docs] == [("a.md", "A"), ("h-9", "B")]


def test_chunk_objects_are_accepted_directly_with_their_score():
    from chunkscope import Chunk

    chunk, name = to_chunk(Chunk("Intro", start=0, end=5, doc_id="a.md", metadata={"page": 1}, score=0.5))
    assert name == "generic"
    assert (chunk.start, chunk.end, chunk.doc_id, chunk.metadata, chunk.score) == (0, 5, "a.md", {"page": 1}, 0.5)
