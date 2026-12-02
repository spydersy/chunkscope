"""Build a ``Report``: group chunks by document, align, size, check, measure coverage."""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .adapters import is_scored_pair, to_chunk, to_sources
from .align import Aligner
from .checks import check_chunk, duplicate_issues
from .models import Chunk, ChunkResult, DocumentResult, Issue, Report, SourceDocument
from .tokenizers import as_counter

UNASSIGNED = "(chunks without a matching source)"
COLOR_MODES = ("chunk", "size", "issues", "score")
THEMES = ("auto", "light", "dark")
MAX_COLOR_KEYS = 4
_SKIP_COLOR_KEYS = {"start_index", "split_idx_start", "_split_overlap", "token_count", "id", "embedding", "orig_elements"}


def analyze(
    chunks: Iterable[Any],
    source: Any = None,
    *,
    sources: Any = None,
    framework: str | None = None,
    token_counter: Any = None,
    size_unit: str | None = None,
    max_tokens: int | None = None,
    min_tokens: int | None = None,
    title: str = "Chunking report",
    scores: Any = None,
    query: str | None = None,
    color_by: str | None = None,
    color_metadata: str | Sequence[str] | None = None,
    theme: str = "auto",
) -> Report:
    """Analyze chunks and return a ``Report`` (render it with ``render_html``).

    Args:
        chunks: chunks from any chunker: strings, dicts, or LangChain, LlamaIndex,
            Haystack, Chonkie, Docling or Unstructured objects. A list of lists is
            read as one list of chunks per document, paired with ``sources`` by position.
        source: the text of a single document that every chunk comes from.
        sources: several documents: ``{id: text}``, or a list of strings, dicts or
            framework documents. Chunks are matched to them by their document id.
        framework: skip auto-detection (``"langchain"``, ``"llamaindex"``, ...).
        token_counter: ``callable(str) -> int`` or a tokenizer object. Default: characters.
        size_unit: label for sizes; defaults to ``"tokens"`` with a counter, else ``"chars"``.
        max_tokens / min_tokens: size limits; chunks outside them are flagged.
        title: report title.
        scores: retrieval scores, to see what a query retrieves: a list aligned with
            the chunks, or a mapping from chunk position (int) or chunk id (str) to score.
            Scored inputs also work directly: ``(chunk, score)`` tuples, LlamaIndex
            ``NodeWithScore``, Haystack documents with ``score``, dicts with ``"score"``.
        query: the query the scores belong to, shown in the report.
        color_by: initial colouring: ``chunk``, ``size``, ``issues``, ``score`` or
            ``meta:<key>``. Every colouring can be switched in the report.
        color_metadata: metadata key(s) offered as colourings (default: picked automatically).
        theme: ``auto`` (follow the system), ``light`` or ``dark``.
    """
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {', '.join(THEMES)}")
    if source is not None and sources is not None:
        raise ValueError("Pass either source (one document) or sources (several), not both")
    if isinstance(chunks, (str, Mapping)):
        raise TypeError("chunks must be a list of chunks, not a single string or dict")

    groups, frameworks = _read_chunks(chunks, framework)
    if scores is not None:
        _apply_scores(groups, scores)
    source_docs = to_sources([source] if source is not None and not isinstance(source, str) else source) if source is not None else None
    if source_docs is None and sources is not None:
        source_docs = to_sources(sources)

    pairs = _pair(groups, source_docs, single=source is not None)

    counter = as_counter(token_counter)
    unit = size_unit or ("tokens" if token_counter is not None else "chars")
    documents = [_document(doc_id, title_, text, doc_chunks, counter, unit, max_tokens, min_tokens) for doc_id, title_, text, doc_chunks in pairs]
    report = Report(
        title=title,
        documents=documents,
        size_unit=unit,
        max_size=max_tokens,
        min_size=min_tokens,
        frameworks=frameworks,
        query=query,
        theme=theme,
    )
    _rank(report)
    report.color_metadata = _color_keys(report, color_metadata)
    report.color_by = _initial_color(report, color_by)
    return report


def compare(
    runs: Mapping[str, Iterable[Any]],
    source: Any = None,
    *,
    sources: Any = None,
    title: str = "Chunking comparison",
    **options: Any,
) -> Report:
    """Analyze several chunkings of the same documents in one report.

    ``runs`` maps a label to the chunks of one run, for example
    ``{"500 / 50": chunks_a, "1000 / 100": chunks_b}``. Other arguments are the
    same as ``analyze``, except ``scores``, which maps run labels to that run's
    scores. Each document gets a Compare tab with the chunk map of every run,
    on the same scale.
    """
    if not isinstance(runs, Mapping) or not runs:
        raise ValueError("runs must be a non-empty mapping {label: chunks}")
    if sources is not None and not isinstance(sources, (str, Mapping, Sequence)):
        sources = list(sources)  # a generator would be used up by the first run
    run_scores = options.pop("scores", None)
    if run_scores is not None and (not isinstance(run_scores, Mapping) or not set(map(str, run_scores)) <= set(map(str, runs))):
        raise ValueError("compare: scores must map run labels to that run's scores, e.g. {'500 / 50': [...]}")
    run_scores = {str(label): value for label, value in (run_scores or {}).items()}
    results = [
        (str(label), analyze(chunks, source, sources=sources, title=title, scores=run_scores.get(str(label)), **options))
        for label, chunks in runs.items()
    ]
    first = results[0][1]
    documents = []
    frameworks: dict[str, None] = {}
    keys: dict[str, None] = {}
    for label, result in results:
        for doc in result.documents:
            doc.run = label
            documents.append(doc)
        frameworks.update(dict.fromkeys(result.frameworks))
        keys.update(dict.fromkeys(result.color_metadata))
    merged = Report(
        title=title,
        documents=documents,
        size_unit=first.size_unit,
        max_size=first.max_size,
        min_size=first.min_size,
        frameworks=list(frameworks),
        query=first.query,
        theme=first.theme,
        runs=[label for label, _ in results],
        color_metadata=list(keys)[:MAX_COLOR_KEYS],
    )
    merged.color_by = _initial_color(merged, options.get("color_by"))
    return merged


# ── Scores and colourings ─────────────────────────────────────────────────────


def _apply_scores(groups: list[list[Chunk]] | list[Chunk], scores: Any) -> None:
    flat: list[Chunk] = [c for group in groups for c in group] if groups and isinstance(groups[0], list) else list(groups)  # type: ignore[union-attr]
    if isinstance(scores, Mapping):
        by_id = {chunk.id: chunk for chunk in flat if chunk.id is not None}
        for key, value in scores.items():
            if isinstance(key, int) and not isinstance(key, bool):
                if not 0 <= key < len(flat):
                    raise ValueError(f"scores: chunk position {key} is out of range (0-{len(flat) - 1})")
                target = flat[key]
            elif str(key) in by_id:
                target = by_id[str(key)]
            else:
                raise ValueError(f"scores: no chunk has the id {key!r}")
            target.score = None if value is None else float(value)
        return
    values = list(scores)
    if len(values) != len(flat):
        raise ValueError(f"scores has {len(values)} values but there are {len(flat)} chunks; use a mapping for a subset")
    for chunk, value in zip(flat, values):
        chunk.score = None if value is None else float(value)


def _rank(report: Report) -> None:
    scored = [chunk for chunk in report.chunks if chunk.score is not None]
    for rank, chunk in enumerate(sorted(scored, key=lambda c: c.score, reverse=True), start=1):  # type: ignore[arg-type, return-value]
        chunk.rank = rank


def meta_value(value: Any) -> str | None:
    """A metadata value as a category label, or None if it cannot be one."""
    if isinstance(value, bool) or isinstance(value, (str, int, float)):
        text = str(value)
        return text if text else None
    if isinstance(value, (list, tuple)) and value and all(isinstance(v, (str, int, float)) for v in value):
        return " > ".join(str(v) for v in value)
    return None


def _color_keys(report: Report, requested: str | Sequence[str] | None) -> list[str]:
    if requested is not None:
        return [requested] if isinstance(requested, str) else list(requested)
    chunks = report.chunks
    if not chunks:
        return []
    candidates = []
    keys: dict[str, None] = {}
    for chunk in chunks:
        keys.update(dict.fromkeys(chunk.chunk.metadata))
    for key in keys:
        if key in _SKIP_COLOR_KEYS or key.startswith("_"):
            continue
        values = [meta_value(chunk.chunk.metadata.get(key)) for chunk in chunks]
        present = [v for v in values if v is not None]
        if len(present) < len(chunks) / 2:
            continue
        distinct = len(set(present))
        varies = any(len({meta_value(c.chunk.metadata.get(key)) for c in doc.chunks} - {None}) > 1 for doc in report.documents)
        if distinct < 2 or not varies or distinct == len(chunks) > 8:  # constant, or a unique id per chunk
            continue
        candidates.append((distinct, key))
    return [key for _, key in sorted(candidates)[:MAX_COLOR_KEYS]]


def _initial_color(report: Report, requested: str | None) -> str:
    if requested is None:
        return "score" if any(chunk.score is not None for chunk in report.chunks) else "chunk"
    if requested in COLOR_MODES:
        return requested
    if requested.startswith("meta:"):
        key = requested[5:]
        if key not in report.color_metadata:
            report.color_metadata = [key, *report.color_metadata][:MAX_COLOR_KEYS]
        return requested
    raise ValueError(f"color_by must be one of {', '.join(COLOR_MODES)} or meta:<key>")


# ── Grouping ──────────────────────────────────────────────────────────────────


def _is_group(obj: Any) -> bool:
    return isinstance(obj, (list, tuple)) and not is_scored_pair(obj)


def _read_chunks(chunks: Iterable[Any], framework: str | None) -> tuple[list[list[Chunk]] | list[Chunk], list[str]]:
    items = list(chunks)
    used: dict[str, None] = {}

    def convert(obj: Any) -> Chunk:
        chunk, name = to_chunk(obj, framework)
        used[name] = None
        return chunk

    if items and all(_is_group(item) for item in items):
        return [[convert(obj) for obj in group] for group in items], list(used)
    return [convert(obj) for obj in items], list(used)


def _pair(
    groups: list[list[Chunk]] | list[Chunk],
    sources: list[SourceDocument] | None,
    single: bool,
) -> list[tuple[str, str, str | None, list[Chunk]]]:
    """Return ``(id, title, text, chunks)`` per document."""
    nested = bool(groups) and isinstance(groups[0], list)

    if nested:
        nested_groups: list[list[Chunk]] = groups  # type: ignore[assignment]
        if sources is None:
            return [(f"document {i + 1}", f"document {i + 1}", None, group) for i, group in enumerate(nested_groups)]
        if len(sources) != len(nested_groups):
            raise ValueError(f"Got {len(nested_groups)} lists of chunks but {len(sources)} source documents; they are paired by position")
        return [(doc.id, doc.title or doc.id, doc.text, group) for doc, group in zip(sources, nested_groups)]

    flat: list[Chunk] = groups  # type: ignore[assignment]
    if sources is None:
        order: dict[str, list[Chunk]] = {}
        for chunk in flat:
            order.setdefault(chunk.doc_id or "document", []).append(chunk)
        return [(key, key, None, members) for key, members in order.items()] or [("document", "document", None, [])]

    if single or len(sources) == 1 and all(chunk.doc_id is None for chunk in flat):
        doc = sources[0]
        return [(doc.id, doc.title or doc.id, doc.text, flat)]

    by_id = {doc.id: doc for doc in sources}
    by_name: dict[str, SourceDocument | None] = {}
    for doc in sources:
        name = os.path.basename(doc.id)
        by_name[name] = None if name in by_name else doc  # ambiguous names match nothing

    assigned: dict[str, list[Chunk]] = {doc.id: [] for doc in sources}
    unassigned: list[Chunk] = []
    for chunk in flat:
        key = chunk.doc_id
        doc = None
        if key is not None:
            doc = by_id.get(key) or by_name.get(os.path.basename(key))
        if doc is None:
            unassigned.append(chunk)
        else:
            assigned[doc.id].append(chunk)

    pairs = [(doc.id, doc.title or doc.id, doc.text, assigned[doc.id]) for doc in sources]
    if unassigned:
        pairs.append((UNASSIGNED, UNASSIGNED, None, unassigned))
    return pairs


# ── One document ──────────────────────────────────────────────────────────────


def _document(
    doc_id: str,
    title: str,
    text: str | None,
    chunks: list[Chunk],
    counter: Any,
    unit: str,
    max_size: int | None,
    min_size: int | None,
) -> DocumentResult:
    aligner = Aligner(text) if text is not None else None
    results: list[ChunkResult] = []
    for index, chunk in enumerate(chunks):
        size = counter(chunk.text)
        if aligner is None:
            result = ChunkResult(index, chunk, size, len(chunk.text), "no_source", offsets_provided=chunk.start is not None, score=chunk.score)
        else:
            found = aligner.align(chunk)
            result = ChunkResult(
                index,
                chunk,
                size,
                len(chunk.text),
                found.status,
                found.start,
                found.end,
                found.ratio,
                found.offsets_provided,
                score=chunk.score,
            )
        result.issues = check_chunk(result, text, unit, max_size, min_size)
        results.append(result)

    for issue in duplicate_issues(results):
        results[issue.chunk].issues.append(issue)  # type: ignore[index]

    doc = DocumentResult(id=doc_id, title=title, text=text, chunks=results)
    if text is None:
        reason = "they could not be matched to a source document" if doc_id == UNASSIGNED else "no source text was given"
        doc.issues.append(Issue("no_source", "info", f"These chunks are listed but not placed: {reason}. Pass source= or sources= to see them in context."))
        return doc
    if not results:
        doc.issues.append(Issue("no_chunks", "warning", "This document produced no chunks: none of its text will be retrievable."))

    _coverage(doc)
    return doc


def segments(doc: DocumentResult) -> list[tuple[int, int, tuple[int, ...]]]:
    """Split the source into runs covered by the same set of chunks: ``(start, end, chunk indexes)``."""
    if doc.text is None:
        return []
    length = len(doc.text)
    events: dict[int, list[tuple[int, int]]] = {}
    for chunk in doc.chunks:
        if chunk.located and chunk.end > chunk.start:  # type: ignore[operator]
            events.setdefault(chunk.start, []).append((1, chunk.index))  # type: ignore[arg-type]
            events.setdefault(chunk.end, []).append((-1, chunk.index))  # type: ignore[arg-type]
    boundaries = sorted({0, length, *events})
    active: dict[int, int] = {}
    runs = []
    for left, right in zip(boundaries, boundaries[1:]):
        for delta, index in events.get(left, []):
            active[index] = active.get(index, 0) + delta
            if active[index] == 0:
                del active[index]
        if right > left:
            runs.append((left, right, tuple(sorted(active))))
    return runs


def _coverage(doc: DocumentResult) -> None:
    text = doc.text or ""
    total = len(text) - sum(1 for char in text if char.isspace())
    uncovered = 0
    gaps: list[tuple[int, int]] = []
    overlaps: list[tuple[int, int]] = []
    for start, end, active in segments(doc):
        if not active:
            solid = sum(1 for char in text[start:end] if not char.isspace())
            if solid:
                uncovered += solid
                _extend(gaps, start, end)
        elif len(active) > 1:
            _extend(overlaps, start, end)
    doc.gaps, doc.overlaps = gaps, overlaps
    doc.coverage = 1.0 if total == 0 else (total - uncovered) / total
    if gaps:
        doc.issues.append(
            Issue(
                "gaps",
                "warning",
                f"{uncovered} non-whitespace characters in {len(gaps)} place(s) are not in any chunk, so they cannot be retrieved. "
                "This is expected only if your chunker deliberately drops text (headings kept as metadata, boilerplate).",
            )
        )


def _extend(runs: list[tuple[int, int]], start: int, end: int) -> None:
    if runs and runs[-1][1] == start:
        runs[-1] = (runs[-1][0], end)
    else:
        runs.append((start, end))
