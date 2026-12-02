"""chunkscope: see how your RAG chunking splits your documents.

    import chunkscope
    chunkscope.report(chunks, source=text)          # writes chunkscope-report.html

Works with plain strings and dicts, and with LangChain, LlamaIndex, Haystack,
Chonkie, Docling and Unstructured chunks. Everything runs locally; the report
is a single offline HTML file.
"""

__version__ = "0.2.1"

from .analyze import analyze, compare  # noqa: E402
from .api import report, save  # noqa: E402
from .models import Chunk, ChunkResult, DocumentResult, Issue, Report, SourceDocument  # noqa: E402
from .render import render_html  # noqa: E402

__all__ = [
    "Chunk",
    "ChunkResult",
    "DocumentResult",
    "Issue",
    "Report",
    "SourceDocument",
    "__version__",
    "analyze",
    "compare",
    "render_html",
    "report",
    "save",
]
