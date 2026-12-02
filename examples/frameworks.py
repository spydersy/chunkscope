"""The same document split by several frameworks, one report each.

    pip install langchain-text-splitters llama-index-core chonkie
    python examples/frameworks.py

Frameworks that are not installed are skipped.
"""

from pathlib import Path

import chunkscope

HERE = Path(__file__).parent
text = (HERE.parent / "tests" / "fixtures" / "guide.md").read_text(encoding="utf-8")
out = HERE / "output"

try:
    from langchain_core.documents import Document
    from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

    doc = Document(page_content=text, metadata={"source": "guide.md"})
    splitter = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=50, add_start_index=True)
    chunkscope.report(splitter.split_documents([doc]), sources=[doc], output=out / "langchain.html", title="LangChain recursive")

    headers = MarkdownHeaderTextSplitter([("#", "h1"), ("##", "h2")]).split_text(text)
    chunkscope.report(headers, source=text, output=out / "langchain-markdown.html", title="LangChain Markdown headers")
    print("LangChain: done")
except ImportError:
    print("LangChain not installed, skipped")

try:
    from llama_index.core import Document as LlamaDocument
    from llama_index.core.node_parser import SentenceSplitter

    llama_doc = LlamaDocument(text=text, id_="guide.md")
    nodes = SentenceSplitter(chunk_size=80, chunk_overlap=10).get_nodes_from_documents([llama_doc])
    chunkscope.report(nodes, sources=[llama_doc], output=out / "llamaindex.html", title="LlamaIndex sentence splitter")
    print("LlamaIndex: done")
except ImportError:
    print("LlamaIndex not installed, skipped")

try:
    from chonkie import RecursiveChunker

    chunks = RecursiveChunker(tokenizer="character", chunk_size=300)(text)
    chunkscope.report(chunks, source=text, output=out / "chonkie.html", title="Chonkie recursive")
    print("Chonkie: done")
except ImportError:
    print("Chonkie not installed, skipped")
