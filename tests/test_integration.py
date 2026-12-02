"""Run real splitters on public text. Skipped when a framework is not installed.

Install them with: uv pip install --group integration (or pip install the names
listed in pyproject.toml). These tests catch field renames between versions.
"""

import pytest

import chunkscope

pytestmark = pytest.mark.integration


def assert_all_placed(result, expect_offsets=True):
    doc = result.documents[0]
    assert doc.text is not None
    assert doc.chunks, "the splitter produced no chunks"
    for chunk in doc.chunks:
        assert chunk.status in ("exact", "normalized"), (chunk.index, chunk.status)
        if expect_offsets:
            assert chunk.offsets_provided
            assert not any(i.code == "offset_mismatch" for i in chunk.issues)


def test_langchain_recursive_splitter(guide):
    splitters = pytest.importorskip("langchain_text_splitters")
    from langchain_core.documents import Document

    source = Document(page_content=guide, metadata={"source": "guide.md"})
    splitter = splitters.RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=60, add_start_index=True)
    chunks = splitter.split_documents([source])
    result = chunkscope.analyze(chunks, sources=[source])
    assert result.frameworks == ["langchain"]
    assert result.documents[0].id == "guide.md"
    assert_all_placed(result)


def test_langchain_markdown_header_splitter_without_offsets(guide):
    splitters = pytest.importorskip("langchain_text_splitters")
    splitter = splitters.MarkdownHeaderTextSplitter([("#", "h1"), ("##", "h2")])
    chunks = splitter.split_text(guide)
    result = chunkscope.analyze(chunks, source=guide)
    assert_all_placed(result, expect_offsets=False)
    assert result.documents[0].gaps  # headings are moved to metadata, so they are uncovered


def test_llamaindex_sentence_splitter(guide):
    pytest.importorskip("llama_index.core")
    from llama_index.core import Document
    from llama_index.core.node_parser import SentenceSplitter

    document = Document(text=guide, id_="guide")
    nodes = SentenceSplitter(chunk_size=80, chunk_overlap=10).get_nodes_from_documents([document])
    result = chunkscope.analyze(nodes, sources=[document])
    assert result.frameworks == ["llamaindex"]
    assert_all_placed(result)


def test_haystack_document_splitter(guide):
    pytest.importorskip("haystack")
    from haystack import Document
    from haystack.components.preprocessors import DocumentSplitter

    document = Document(content=guide, id="guide")
    splitter = DocumentSplitter(split_by="word", split_length=60, split_overlap=10)
    if hasattr(splitter, "warm_up"):
        splitter.warm_up()
    chunks = splitter.run(documents=[document])["documents"]
    result = chunkscope.analyze(chunks, sources=[document])
    assert result.frameworks == ["haystack"]
    assert_all_placed(result)


def test_chonkie_recursive_chunker(guide):
    chonkie = pytest.importorskip("chonkie")
    chunks = chonkie.RecursiveChunker(tokenizer="character", chunk_size=300)(guide)
    result = chunkscope.analyze(chunks, source=guide)
    assert result.frameworks == ["chonkie"]
    assert_all_placed(result)
    assert result.documents[0].coverage == 1.0


def test_chonkie_batch_pairs_by_position(guide):
    chonkie = pytest.importorskip("chonkie")
    other = "A second, shorter document. " * 30
    batches = chonkie.TokenChunker(tokenizer="character", chunk_size=200, chunk_overlap=20).chunk_batch([guide, other])
    result = chunkscope.analyze(batches, sources=[guide, other])
    assert [doc.coverage for doc in result.documents] == [1.0, 1.0]


def test_tiktoken_counter():
    pytest.importorskip("tiktoken")
    from chunkscope.tokenizers import tiktoken_counter

    count = tiktoken_counter("cl100k_base")
    assert 0 < count("Hello world, this is a test.") < 12
