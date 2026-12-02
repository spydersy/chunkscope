"""Data model shared by every module.

``Chunk`` is the generic contract: whatever chunker or framework produced the
chunks, adapters turn them into ``Chunk`` objects before anything else happens.
Only ``text`` is required; every other field improves what the report can show.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

AlignStatus = Literal["exact", "normalized", "partial", "unmatched", "no_source"]
Severity = Literal["error", "warning", "info"]


@dataclass
class Chunk:
    """One chunk, independent of the framework that produced it.

    ``start``/``end`` are character offsets into the source text (``end`` is
    exclusive). When they are missing, chunkscope locates the chunk itself.
    ``doc_id`` says which source document the chunk came from.
    """

    text: str
    start: int | None = None
    end: int | None = None
    id: str | None = None
    parent_id: str | None = None
    doc_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float | None = None  # retrieval score, if the chunk came from a search


@dataclass
class SourceDocument:
    """The text a chunker received, before splitting."""

    id: str
    text: str
    title: str | None = None


@dataclass
class Issue:
    """A problem or observation found by the checks."""

    code: str
    severity: Severity
    message: str
    chunk: int | None = None  # index of the chunk inside its document, if any


@dataclass
class ChunkResult:
    """A chunk after alignment, sizing and checks."""

    index: int
    chunk: Chunk
    size: int
    chars: int
    status: AlignStatus
    start: int | None = None
    end: int | None = None
    match_ratio: float = 0.0
    offsets_provided: bool = False
    issues: list[Issue] = field(default_factory=list)
    score: float | None = None
    rank: int | None = None  # 1 = best retrieval score in the report

    @property
    def located(self) -> bool:
        return self.start is not None and self.end is not None


@dataclass
class DocumentResult:
    id: str
    title: str
    text: str | None
    chunks: list[ChunkResult]
    issues: list[Issue] = field(default_factory=list)  # document-level issues only
    gaps: list[tuple[int, int]] = field(default_factory=list)
    overlaps: list[tuple[int, int]] = field(default_factory=list)
    coverage: float | None = None  # share of non-whitespace source chars inside a chunk
    run: str | None = None  # which chunking run (see chunkscope.compare)

    @property
    def all_issues(self) -> list[Issue]:
        found = list(self.issues)
        for chunk in self.chunks:
            found.extend(chunk.issues)
        return found


@dataclass
class Report:
    title: str
    documents: list[DocumentResult]
    size_unit: str
    max_size: int | None = None
    min_size: int | None = None
    frameworks: list[str] = field(default_factory=list)
    query: str | None = None
    color_by: str = "chunk"  # default colouring in the report: chunk, size, issues, score, meta:<key>
    color_metadata: list[str] = field(default_factory=list)  # metadata keys offered as colourings
    theme: str = "auto"  # auto, light or dark
    runs: list[str] = field(default_factory=list)

    @property
    def chunks(self) -> list[ChunkResult]:
        return [chunk for doc in self.documents for chunk in doc.chunks]

    @property
    def issues(self) -> list[Issue]:
        return [issue for doc in self.documents for issue in doc.all_issues]

    def summary(self) -> dict[str, Any]:
        """Headline numbers, handy for tests, CI gates and logging."""
        sizes = sorted(chunk.size for chunk in self.chunks)
        counts = {"error": 0, "warning": 0, "info": 0}
        for issue in self.issues:
            counts[issue.severity] += 1
        coverages = [doc.coverage for doc in self.documents if doc.coverage is not None]
        return {
            "documents": len(self.documents),
            "chunks": len(sizes),
            "size_unit": self.size_unit,
            "min_size": sizes[0] if sizes else 0,
            "median_size": _median(sizes),
            "max_size": sizes[-1] if sizes else 0,
            "over_limit": sum(s > self.max_size for s in sizes) if self.max_size else 0,
            "errors": counts["error"],
            "warnings": counts["warning"],
            "infos": counts["info"],
            "coverage": min(coverages) if coverages else None,
        }

    def _repr_html_(self) -> str:  # Jupyter display
        from .render import render_notebook

        return render_notebook(self)


def _median(sorted_values: list[int]) -> float:
    if not sorted_values:
        return 0
    middle = len(sorted_values) // 2
    if len(sorted_values) % 2:
        return sorted_values[middle]
    return (sorted_values[middle - 1] + sorted_values[middle]) / 2
